import type { Driver } from './driver'
import type { Order } from './youtube-frame'
import { youtube } from './youtube'

/**
 * Page logée dans la petite fenêtre (lecteur-youtube.html). YouTube refuse de jouer sans adresse de site,
 * et la petite fenêtre n'en a pas : cette page lui en donne une.
 */
const say = (news: object) => window.parent.postMessage({ from: 'youtube', ...news }, location.origin)

let driver: Driver | null = null
const orders: Order[] = [] // reçus avant que le lecteur soit prêt
function obey(order: Order) {
  if (order.type === 'open') driver?.open(order.id, order.at)
  if (order.type === 'play') driver?.play()
  if (order.type === 'pause') driver?.pause()
}
// L'ordre vient du code de la page principale : `source` la désigne, et non la petite fenêtre qui nous loge.
window.addEventListener('message', ({ origin, data }: MessageEvent<Order | null>) => {
  if (origin !== location.origin || !data?.type) return
  if (driver) obey(data)
  else orders.push(data)
})
youtube(document.getElementById('lecteur')!, {
  alive: () => say({ type: 'alive' }),
  playing: (on) => say({ type: 'playing', on }),
  progress: (time, duration) => say({ type: 'progress', time, duration }),
  ended: () => say({ type: 'ended' }),
  failed: (refused) => say({ type: 'failed', refused }),
}).then(
  (made) => {
    driver = made
    orders.splice(0).forEach(obey)
  },
  () => say({ type: 'failed', refused: false }),
)
say({ type: 'ready' })
