import { reactive, readonly, watch } from 'vue'
import { previewUrl } from './api'
import { load, save } from './storage'
import type { Playable } from './types'

const REFERENCE_DB = -16 // niveau auquel sont ramenés les extraits plus forts

const isPreferences = (v: unknown): v is { volume: number; chain: boolean } => {
  const p = v as { volume: number; chain: boolean } | null
  return !!p && typeof p.volume === 'number' && p.volume >= 0 && p.volume <= 1 && typeof p.chain === 'boolean'
}
const preferences = load('lecteur', isPreferences, { volume: 0.9, chain: false })

const state = reactive({
  track: null as Playable | null,
  playing: false,
  loading: false,
  time: 0,
  duration: 30,
  error: '',
  /** Dernier extrait joué qui fait partie de la liste : on y revient après le titre de départ. */
  queued: null as number | null,
  ...preferences,
})

let page: () => Playable[] = () => [] // liste affichée par la page ouverte
let held: Playable[] = [] // liste où l'écoute a commencé, gardée quand on change de page

function queue(): Playable[] {
  const listed = page()
  const id = state.queued ?? state.track?.id
  const here = listed.some((t) => t.id === id || t.id === state.track?.id)
  return !here && held.some((t) => t.id === id) ? held : listed
}
/** Point de départ : des secondes, ou une proportion de l'extrait (0 à 1). */
type Start = { seconds: number } | { ratio: number }
const inSeconds = (start: Start, length: number) => ('ratio' in start ? start.ratio * length : start.seconds)
let through = false // liste d'extraits lancée d'un bloc : elle s'enchaîne sans changer la préférence
let startAt: Start | null = null // appliqué quand la durée de l'extrait est connue
const audio = new Audio()
audio.preload = 'none'

/** Un extrait masterisé fort est baissé, pour que la comparaison porte sur le son et pas sur le volume. */
export const levelFor = (loudness: number | null | undefined) =>
  loudness == null ? 0.7 : Math.min(1, 10 ** ((REFERENCE_DB - loudness) / 20))

watch(
  () => [state.volume, state.track?.id, state.track?.loudness],
  () => (audio.volume = Math.min(1, state.volume * levelFor(state.track?.loudness))),
  { immediate: true },
)
watch(
  () => ({ volume: state.volume, chain: state.chain }),
  (value) => save('lecteur', value),
)

audio.addEventListener('timeupdate', () => (state.time = audio.currentTime))
audio.addEventListener('durationchange', () => {
  if (Number.isFinite(audio.duration)) state.duration = audio.duration
})
audio.addEventListener('loadedmetadata', () => {
  const length = Number.isFinite(audio.duration) ? audio.duration : 30
  const target = startAt ? inSeconds(startAt, length) : 0
  startAt = null
  // Certains extraits sont plus courts : au-delà de leur fin, on reprend au début.
  if (target > 0 && target < length - 1) seek(target)
})
audio.addEventListener('playing', () => Object.assign(state, { playing: true, loading: false, error: '' }))
audio.addEventListener('waiting', () => (state.loading = true))
audio.addEventListener('pause', () => (state.playing = false))
audio.addEventListener('ended', () => {
  Object.assign(state, { playing: false, time: 0 })
  if (state.chain || through) step(1)
})
audio.addEventListener('error', () => {
  if (!state.track || !audio.getAttribute('src')) return
  Object.assign(state, { playing: false, loading: false, error: 'Extrait indisponible' })
  if (state.chain || through) step(1)
})

function play(track: Playable, at?: Start) {
  const changed = state.track?.id !== track.id
  if (changed || state.error) {
    startAt = at ?? null
    Object.assign(state, { track, time: at ? inSeconds(at, 30) : 0, duration: 30, error: '', loading: true })
    if (page().some((t) => t.id === track.id) || held.some((t) => t.id === track.id)) state.queued = track.id
    audio.src = previewUrl(track.id)
    announce(track)
  } else if (at) {
    seek(inSeconds(at, state.duration))
  }
  audio.play().catch((reason: DOMException) => {
    // AbortError : un autre extrait a été lancé entre-temps. NotSupportedError passe par « error ».
    if (reason.name === 'NotAllowedError') Object.assign(state, { playing: false, loading: false })
  })
}

/** Joue une liste d'extraits à la suite. */
function playAll(tracks: Playable[]) {
  if (!tracks.length) return
  held = [...tracks]
  state.queued = null
  play(tracks[0])
  through = true
}

function toggle(track: Playable) {
  if (state.track?.id === track.id && (state.playing || state.loading)) {
    audio.pause()
    state.loading = false
  } else {
    play(track)
  }
}

/** Complète l'extrait chargé quand son analyse arrive après le début de l'écoute. */
function complete(track: Playable) {
  if (state.track?.id === track.id) state.track = track
}

/** Reprend ou met en pause l'extrait chargé. */
function resume() {
  if (state.track) toggle(state.track)
}

function seek(time: number) {
  audio.currentTime = time
  state.time = time
}

/** Extrait suivant ou précédent dans la liste affichée. Renvoie faux en bout de liste. */
function step(direction: 1 | -1): boolean {
  const tracks = queue().filter((t) => t.has_preview)
  // Pendant l'écoute du titre de départ, on reprend là où l'on en était dans la liste.
  const position = (id: number | null | undefined) => tracks.findIndex((t) => t.id === id)
  const index = position(state.track?.id) >= 0 ? position(state.track?.id) : position(state.queued)
  const next = tracks[index < 0 ? (direction > 0 ? 0 : -1) : index + direction]
  if (next) play(next)
  return !!next
}

function close() {
  startAt = null
  through = false
  audio.pause()
  audio.removeAttribute('src')
  audio.load()
  Object.assign(state, { track: null, playing: false, loading: false, time: 0, error: '' })
}

function announce(track: Playable) {
  if (!('mediaSession' in navigator)) return
  navigator.mediaSession.metadata = new MediaMetadata({
    title: track.title,
    artist: track.artist,
    artwork: track.cover ? [{ src: track.cover, sizes: '250x250', type: 'image/jpeg' }] : [],
  })
  navigator.mediaSession.setActionHandler('previoustrack', () => step(-1))
  navigator.mediaSession.setActionHandler('nexttrack', () => step(1))
}

export const usePlayer = () => ({
  state: readonly(state),
  play,
  playAll,
  toggle,
  resume,
  complete,
  seek,
  step,
  close,
  setVolume: (value: number) => (state.volume = value),
  setChain: (value: boolean) => (state.chain = value),
  setQueue: (tracks: () => Playable[]) => {
    held = state.track ? [...queue()] : []
    if (!state.track) state.queued = null
    page = tracks
  },
})
