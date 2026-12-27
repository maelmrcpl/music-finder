import { computed, onScopeDispose, reactive, ref, shallowRef, watch } from 'vue'
import { streamSimilar } from './api'
import { DEFAULT_WEIGHTS, FORMER_DEFAULTS, rank, sameWeights, type Popularity } from './scoring'
import { load as read, save } from './storage'
import type { Match, Stats, Track, Weights } from './types'

export interface Settings {
  weights: Weights
  perArtist: number
  hideSource: boolean
  popularity: Popularity
  nearTempo: boolean
  nearKey: boolean
}

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null

function savedSettings(): Settings {
  const data = read('reglages', isObject, {})
  const weights = { ...DEFAULT_WEIGHTS }
  if (isObject(data.weights)) {
    for (const key of Object.keys(weights) as (keyof Weights)[]) {
      const value = data.weights[key]
      if (typeof value === 'number' && value >= 0 && value <= 100) weights[key] = value
    }
  }
  if (FORMER_DEFAULTS.some((old) => sameWeights(old, weights))) {
    Object.assign(weights, DEFAULT_WEIGHTS)
  }
  return {
    weights,
    perArtist: [0, 1, 2, 3].includes(data.perArtist as number) ? (data.perArtist as number) : 2,
    hideSource: data.hideSource === true,
    popularity: (['all', 'no-hits', 'gems'] as const).find((p) => p === data.popularity) ?? 'all',
    nearTempo: data.nearTempo === true,
    nearKey: data.nearKey === true,
  }
}

/** Lignes affichées et détail ouvert de chaque recherche, retrouvés en revenant en arrière. */
export const views = new Map<string, { shown: number; open: number | null; depth: number }>()

export function useFinder(slowed: () => string = () => 'pareil') {
  const settings = reactive(savedSettings())
  const sources = shallowRef<Track[]>([])
  const source = computed(() => sources.value[0] ?? null)
  const matches = shallowRef(new Map<number, Match>())
  const status = ref<'idle' | 'loading' | 'refining' | 'done' | 'failed'>('idle')
  const progress = ref({ message: '', done: 0, total: 0 })
  const failure = ref<{ message: string; retry: boolean } | null>(null)
  const warnings = ref<string[]>([])
  const stats = ref<Stats | null>(null)
  const unmeasured = ref(false) // premiers titres, sans mesure : leur score ne voudrait rien dire
  const listening = ref(true) // le serveur écoute les extraits : la texture se compare
  const weights = computed<Weights>(() => (listening.value ? settings.weights : { ...settings.weights, texture: 0 }))
  /** Réglage équilibré du moteur en place : sans les radios, le son y compte davantage. */
  const balanced = ref<Weights>(DEFAULT_WEIGHTS)
  const deepening = ref(false)
  const depth = ref(1)
  const trouble = ref('') // échec de la dernière recherche approfondie
  const added = shallowRef<Set<number> | null>(null) // titres trouvés par la dernière recherche approfondie
  let stop: (() => void) | null = null
  let pending = new Map<number, Match>()

  watch(settings, () => save('reglages', settings), { deep: true })

  const ranked = computed(() =>
    rank(matches.value.values(), weights.value, {
      perArtist: settings.perArtist,
      excludeArtists: settings.hideSource ? sources.value.map((s) => s.artist) : [],
      popularity: settings.popularity,
      nearTempo: settings.nearTempo ? (source.value?.bpm ?? null) : null,
      nearKey: settings.nearKey,
    }),
  )
  const filters = computed(
    () => [settings.hideSource, settings.popularity !== 'all', settings.nearTempo, settings.nearKey].filter(Boolean).length,
  )
  const clearFilters = () =>
    Object.assign(settings, { hideSource: false, popularity: 'all', nearTempo: false, nearKey: false })

  function reset() {
    stop?.()
    stop = null
    sources.value = []
    matches.value = new Map()
    pending = new Map()
    status.value = 'idle'
    unmeasured.value = deepening.value = false
    added.value = null
    trouble.value = ''
    failure.value = null
    warnings.value = []
    stats.value = null
  }

  function load(ids: number[], refresh = false, wanted = 1) {
    reset()
    depth.value = wanted
    status.value = 'loading'
    progress.value = { message: 'Analyse du titre de départ', done: 0, total: 0 }
    stop = streamSimilar(ids, { refresh, depth: wanted, slowed: slowed() }, (event) => {
      switch (event.type) {
        case 'progress':
          progress.value = event
          break
        case 'source':
          sources.value = event.tracks ?? [event.track]
          listening.value = event.listening !== false
          if (event.weights) {
            // Un réglage que l'on n'a pas choisi suit celui du serveur.
            if (sameWeights(settings.weights, balanced.value)) Object.assign(settings.weights, event.weights)
            balanced.value = event.weights
          }
          break
        case 'results':
          pending = new Map(event.tracks.map((t) => [t.id, t]))
          // Une liste reçue pendant l'écoute est la liste finale : elle attend « done », comme le reste.
          if (progress.value.total) break
          matches.value = new Map(pending)
          unmeasured.value = !!event.unmeasured
          status.value = 'refining'
          break
        case 'update':
          // Gardées de côté : la liste se reclasse une seule fois, quand tout est écouté.
          for (const track of event.tracks) pending.set(track.id, track)
          break
        case 'done':
          matches.value = pending
          unmeasured.value = false
          stats.value = event.stats
          warnings.value = event.warnings
          status.value = 'done'
          break
        case 'failure':
          matches.value = pending
          failure.value = event
          status.value = 'failed'
      }
    })
  }

  /** Écoute plus de candidats. La liste en place reste affichée jusqu'à l'arrivée de la suivante. */
  function deepen(ids: number[]) {
    if (deepening.value || status.value !== 'done') return
    deepening.value = true
    trouble.value = ''
    progress.value = { message: 'Comparaison de titres plus éloignés', done: 0, total: 0 }
    let list = new Map<number, Match>()
    stop = streamSimilar(ids, { depth: depth.value + 1, slowed: slowed() }, (event) => {
      if (event.type === 'progress' && event.total) progress.value = event
      if (event.type === 'results') list = new Map(event.tracks.map((t) => [t.id, t]))
      if (event.type === 'update') for (const track of event.tracks) list.set(track.id, track)
      if (event.type === 'done') {
        // Les titres déjà vus restent, même si la nouvelle présélection les a remplacés.
        added.value = new Set([...list.keys()].filter((id) => !matches.value.has(id)))
        matches.value = new Map([...matches.value, ...list])
        stats.value = { ...event.stats, compared: matches.value.size }
        warnings.value = event.warnings
        depth.value++
      }
      if (event.type === 'failure') trouble.value = `${event.message} Ta liste n’a pas changé.`
      if (event.type === 'done' || event.type === 'failure') deepening.value = false
    })
  }

  onScopeDispose(() => stop?.())
  return { sources, unmeasured, added, trouble, deepening, deepen, depth, settings, weights, listening, balanced, source, ranked, filters, clearFilters, status, progress, failure, warnings, stats, load }
}
