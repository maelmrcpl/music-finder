import { computed, onScopeDispose, reactive, ref, shallowRef, watch } from 'vue'
import { streamSimilar } from './api'
import { DEFAULT_WEIGHTS, rank, type Popularity } from './scoring'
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
export const views = new Map<number, { shown: number; open: number | null }>()

export function useFinder() {
  const settings = reactive(savedSettings())
  const source = ref<Track | null>(null)
  const matches = shallowRef(new Map<number, Match>())
  const status = ref<'idle' | 'loading' | 'refining' | 'done' | 'failed'>('idle')
  const progress = ref({ message: '', done: 0, total: 0 })
  const failure = ref<{ message: string; retry: boolean } | null>(null)
  const warnings = ref<string[]>([])
  const stats = ref<Stats | null>(null)
  let stop: (() => void) | null = null
  let pending = new Map<number, Match>()

  watch(settings, () => save('reglages', settings), { deep: true })

  const ranked = computed(() =>
    rank(matches.value.values(), settings.weights, {
      perArtist: settings.perArtist,
      excludeArtist: settings.hideSource ? (source.value?.artist ?? null) : null,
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
    source.value = null
    matches.value = new Map()
    pending = new Map()
    status.value = 'idle'
    failure.value = null
    warnings.value = []
    stats.value = null
  }

  function load(id: number, refresh = false) {
    reset()
    status.value = 'loading'
    progress.value = { message: 'Analyse du titre de départ', done: 0, total: 0 }
    stop = streamSimilar(id, refresh, (event) => {
      switch (event.type) {
        case 'progress':
          progress.value = event
          break
        case 'source':
          source.value = event.track
          break
        case 'results':
          pending = new Map(event.tracks.map((t) => [t.id, t]))
          // Une liste reçue pendant l'écoute est la liste finale : elle attend « done », comme le reste.
          if (progress.value.total) break
          matches.value = new Map(pending)
          status.value = 'refining'
          break
        case 'update':
          // Gardées de côté : la liste se reclasse une seule fois, quand tout est écouté.
          for (const track of event.tracks) pending.set(track.id, track)
          break
        case 'done':
          matches.value = pending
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

  onScopeDispose(() => stop?.())
  return { settings, source, ranked, filters, clearFilters, status, progress, failure, warnings, stats, load }
}
