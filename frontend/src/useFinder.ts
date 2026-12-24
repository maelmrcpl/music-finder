import { computed, reactive, ref, shallowRef, watch } from 'vue'
import { streamSimilar } from './api'
import { DEFAULT_WEIGHTS, rank } from './scoring'
import type { Match, Stats, Track, Weights } from './types'

const STORAGE = 'music-finder:reglages'

function saved(): { weights: Weights; perArtist: number; hideSource: boolean } {
  const base = { weights: { ...DEFAULT_WEIGHTS }, perArtist: 2, hideSource: false }
  try {
    const data = JSON.parse(localStorage.getItem(STORAGE) ?? '{}')
    for (const key of Object.keys(base.weights) as (keyof Weights)[]) {
      const value = data.weights?.[key]
      if (typeof value === 'number' && value >= 0 && value <= 100) base.weights[key] = value
    }
    if ([0, 1, 2, 3].includes(data.perArtist)) base.perArtist = data.perArtist
    base.hideSource = data.hideSource === true
  } catch {
    // Réglages illisibles : on garde les valeurs par défaut.
  }
  return base
}

export function useFinder() {
  const settings = reactive(saved())
  const trackId = ref<number | null>(null)
  const source = ref<Track | null>(null)
  const matches = shallowRef(new Map<number, Match>())
  const status = ref<'idle' | 'loading' | 'refining' | 'done' | 'failed'>('idle')
  const progress = ref({ message: '', done: 0, total: 0 })
  const failure = ref('')
  const warnings = ref<string[]>([])
  const stats = ref<Stats | null>(null)
  let stop: (() => void) | null = null

  watch(settings, () => localStorage.setItem(STORAGE, JSON.stringify(settings)), { deep: true })

  const ranked = computed(() =>
    rank(matches.value.values(), settings.weights, {
      perArtist: settings.perArtist,
      excludeArtist: settings.hideSource ? (source.value?.artist ?? null) : null,
    }),
  )

  function reset() {
    stop?.()
    stop = null
    trackId.value = null
    source.value = null
    matches.value = new Map()
    status.value = 'idle'
    failure.value = ''
    warnings.value = []
    stats.value = null
  }

  function load(id: number, refresh = false) {
    reset()
    trackId.value = id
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
          matches.value = new Map(event.tracks.map((t) => [t.id, t]))
          status.value = 'refining'
          break
        case 'update': {
          const next = new Map(matches.value)
          for (const track of event.tracks) next.set(track.id, track)
          matches.value = next
          break
        }
        case 'done':
          stats.value = event.stats
          warnings.value = event.warnings
          status.value = 'done'
          break
        case 'failure':
          failure.value = event.message
          status.value = 'failed'
      }
    })
  }

  return { settings, trackId, source, ranked, status, progress, failure, warnings, stats, load, reset }
}
