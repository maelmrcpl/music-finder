import { reactive, readonly } from 'vue'
import { previewUrl } from './api'
import type { Track } from './types'

type Playable = Pick<Track, 'id' | 'title' | 'artist' | 'cover'>

const state = reactive({
  track: null as Playable | null,
  playing: false,
  loading: false,
  time: 0,
  duration: 30,
  error: '',
})

const audio = new Audio()
audio.preload = 'none'
audio.addEventListener('timeupdate', () => (state.time = audio.currentTime))
audio.addEventListener('durationchange', () => {
  if (Number.isFinite(audio.duration)) state.duration = audio.duration
})
audio.addEventListener('playing', () => Object.assign(state, { playing: true, loading: false, error: '' }))
audio.addEventListener('waiting', () => (state.loading = true))
audio.addEventListener('pause', () => (state.playing = false))
audio.addEventListener('ended', () => Object.assign(state, { playing: false, time: 0 }))
audio.addEventListener('error', () => {
  if (state.track) Object.assign(state, { playing: false, loading: false, error: 'Extrait indisponible' })
})

function play(track: Playable, at = 0) {
  if (state.track?.id !== track.id || state.error) {
    Object.assign(state, { track, time: at, duration: 30, error: '', loading: true })
    audio.src = previewUrl(track.id)
    if (at > 0) audio.addEventListener('loadedmetadata', () => (audio.currentTime = at), { once: true })
  }
  audio.play().catch((reason: DOMException) => {
    // AbortError : un autre extrait a été lancé entre-temps.
    if (reason.name !== 'AbortError') Object.assign(state, { playing: false, loading: false })
  })
}

function toggle(track: Playable) {
  if (state.track?.id === track.id && (state.playing || state.loading)) audio.pause()
  else play(track)
  if (audio.paused) state.loading = false
}

function seek(time: number) {
  audio.currentTime = time
  state.time = time
}

function close() {
  audio.pause()
  audio.removeAttribute('src')
  Object.assign(state, { track: null, playing: false, loading: false, time: 0, error: '' })
}

export const usePlayer = () => ({ state: readonly(state), play, toggle, seek, close })
