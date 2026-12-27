import type { Driver, Listener } from './driver'

/** Ce que la page du lecteur sait faire (youtube-page.ts). */
export type Order = { type: 'open'; id: string; at: number } | { type: 'play' } | { type: 'pause' }
type News = { from: 'youtube' } & (
  | { type: 'ready' }
  | { type: 'alive' }
  | { type: 'playing'; on: boolean }
  | { type: 'progress'; time: number; duration: number }
  | { type: 'ended' }
  | { type: 'failed'; refused: boolean }
)

/** Lecteur officiel de YouTube dans une autre fenêtre du site, à travers une page à lui. */
export async function youtubeFrame(host: HTMLElement, listener: Listener): Promise<Driver> {
  const view = host.ownerDocument.defaultView!
  const frame = host.ownerDocument.createElement('iframe')
  frame.title = 'Lecteur YouTube'
  frame.allow = 'autoplay; encrypted-media; picture-in-picture'
  frame.src = new URL('/lecteur-youtube.html', location.origin).href
  let ready = false
  const waiting: Order[] = []
  const send = (order: Order) => {
    if (ready) frame.contentWindow?.postMessage(order, location.origin)
    else waiting.push(order)
  }
  function receive({ source, origin, data }: MessageEvent<News>) {
    if (source !== frame.contentWindow || origin !== location.origin || data?.from !== 'youtube') return
    if (data.type === 'ready') {
      ready = true
      waiting.splice(0).forEach(send)
    } else if (data.type === 'alive') listener.alive()
    else if (data.type === 'playing') listener.playing(data.on)
    else if (data.type === 'progress') listener.progress(data.time, data.duration)
    else if (data.type === 'ended') listener.ended()
    else listener.failed(data.refused)
  }
  view.addEventListener('message', receive)
  host.append(frame)
  return {
    open: (id, at) => send({ type: 'open', id, at }),
    play: () => send({ type: 'play' }),
    pause: () => send({ type: 'pause' }),
    destroy() {
      view.removeEventListener('message', receive)
      host.replaceChildren()
    },
  }
}
