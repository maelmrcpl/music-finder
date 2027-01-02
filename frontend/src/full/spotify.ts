import type { Driver, Listener } from './driver'

interface Playback {
  type: 'state'
  id: string
  paused: boolean
  position: number
  duration: number
}
type Message = { from: 'spotify' } & ({ type: 'ready' } | { type: 'loaded' } | { type: 'failed' } | Playback)

const END = 400 // ms : Spotify s'arrête parfois juste avant la fin annoncée

/**
 * Lecteur officiel de Spotify, logé dans sa propre page (public/lecteur-spotify.js).
 * Titre entier pour qui est connecté à Spotify dans ce navigateur, 30 secondes sinon.
 */
export async function spotify(host: HTMLElement, listener: Listener): Promise<Driver> {
  const frame = document.createElement('iframe')
  frame.title = 'Lecteur Spotify'
  frame.allow = 'autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture'
  frame.height = '152'
  frame.src = '/lecteur-spotify.html'
  let ready = false
  let wanted = { id: '', at: 0 }
  let previous = '' // titre quitté, dont les nouvelles peuvent encore arriver
  let started = false // évite de prendre l'arrêt initial pour une fin de titre
  const send = (message: object) => ready && frame.contentWindow?.postMessage(message, location.origin)
  const start = () => {
    started = false
    send({ type: 'open', ...wanted })
  }
  function receive({ source, origin, data }: MessageEvent<Message>) {
    if (source !== frame.contentWindow || origin !== location.origin || data?.from !== 'spotify') return
    if (data.type === 'failed') return listener.failed(false)
    if (data.type === 'loaded') return listener.alive() // affiché : au pire, on peut y cliquer soi-même
    if (data.type === 'ready') {
      ready = true
      return start()
    }
    // Spotify peut remplacer un titre par son équivalent local : on n'écarte que le titre précédent.
    if (data.id === previous) return listener.alive()
    const over = data.duration > 0 && data.position >= data.duration - END
    if (!data.paused && !over) started = true
    listener.progress(data.position / 1000, data.duration / 1000)
    // La fin est annoncée plusieurs fois, et sans pause : une seule compte, et rien ne joue plus.
    if (!over) return listener.playing(!data.paused)
    if (started) listener.ended()
    started = false
  }
  window.addEventListener('message', receive)
  host.append(frame)
  return {
    open(id, at) {
      if (wanted.id !== id) previous = wanted.id
      wanted = { id, at }
      start()
    },
    play: () => send({ type: 'play' }),
    pause: () => send({ type: 'pause' }),
    destroy() {
      window.removeEventListener('message', receive)
      host.replaceChildren()
    },
  }
}
