import { loadScript, within, type Driver, type Listener } from './driver'

interface YouTubePlayer {
  loadVideoById(video: { videoId: string; startSeconds?: number }): void
  playVideo(): void
  pauseVideo(): void
  getCurrentTime(): number
  getDuration(): number
  destroy(): void
}
interface YouTubeApi {
  Player: new (element: HTMLElement, options: object) => YouTubePlayer
}
declare global {
  interface Window {
    YT?: YouTubeApi & { loaded?: number }
    onYouTubeIframeAPIReady?: () => void
  }
}

const UNSTARTED = -1
const ENDED = 0
const PLAYING = 1
const PAUSED = 2
const REFUSED = [100, 101, 150] // supprimée ou intégration refusée ; les autres erreurs peuvent être passagères

let api: Promise<YouTubeApi> | null = null
const load = () =>
  (api ??= within(
    new Promise<YouTubeApi>((resolve, reject) => {
      if (window.YT?.Player) return resolve(window.YT)
      window.onYouTubeIframeAPIReady = () => resolve(window.YT!)
      loadScript('https://www.youtube.com/iframe_api').catch(reject)
    }),
    10,
  ).catch((error) => {
    api = null // un nouvel essai reste possible
    throw error
  }))

/** Lecteur officiel de YouTube. Un seul est créé, puis réutilisé d'un titre à l'autre. */
export async function youtube(host: HTMLElement, listener: Listener): Promise<Driver> {
  const { Player } = await load()
  let player: YouTubePlayer | null = null
  let ready = false
  let settled = false // la vidéo donnée au lecteur a répondu
  let stray = false // vidéo remplacée avant d'avoir répondu : son erreur peut encore arriver
  let loaded = '' // vidéo donnée au lecteur
  let held = false // pause demandée avant que le lecteur soit prêt
  let wanted = { id: '', at: 0 }
  let ticking: ReturnType<typeof setInterval> | undefined
  const tick = () => player && ready && listener.progress(player.getCurrentTime(), player.getDuration())
  const start = () => {
    stray = !settled && loaded !== wanted.id
    settled = false
    loaded = wanted.id
    player?.loadVideoById({ videoId: wanted.id, startSeconds: wanted.at })
  }
  // Créé avec sa première vidéo : un lecteur vide se déclare en erreur.
  const create = (first: string) => {
    loaded = first
    return new Player(host.appendChild(document.createElement('div')), {
      host: 'https://www.youtube-nocookie.com',
      videoId: first,
      width: '100%',
      height: '100%',
      playerVars: { autoplay: 1, playsinline: 1, rel: 0, origin: location.origin, hl: 'fr', start: Math.floor(wanted.at) },
      events: {
        onReady: () => {
          ready = true
          listener.alive()
          if (held) player?.pauseVideo()
          else if (wanted.id !== first) start()
        },
        onStateChange: ({ data }: { data: number }) => {
          clearInterval(ticking)
          if (data !== UNSTARTED) settled = true
          listener.alive()
          if (data === PLAYING) {
            ticking = setInterval(tick, 500)
            listener.playing(true)
          }
          if (data === PAUSED) listener.playing(false)
          if (data === ENDED) listener.ended()
        },
        onError: ({ data }: { data: number }) => {
          // Impossible de savoir de quelle vidéo vient l'erreur : on redemande la bonne, qui répondra pour elle-même.
          if (stray || loaded !== wanted.id) {
            settled = true
            if (ready) start()
            return
          }
          settled = true
          listener.failed(REFUSED.includes(data))
        },
        onAutoplayBlocked: () => listener.alive(),
      },
    })
  }
  return {
    open(id, at) {
      wanted = { id, at }
      held = false
      if (ready) start()
      else player ??= create(id)
    },
    play() {
      held = false
      if (!ready) return
      if (loaded === wanted.id) player?.playVideo()
      else start() // choisi pendant une pause demandée trop tôt
    },
    pause() {
      held = true
      if (ready) player?.pauseVideo()
    },
    destroy() {
      clearInterval(ticking)
      player?.destroy()
      host.replaceChildren()
    },
  }
}
