import type { Driver } from './driver'

/** Widget de Deezer. Il ne dit rien de ce qu'il joue : ni enchaînement, ni position. */
export async function deezer(host: HTMLElement): Promise<Driver> {
  const frame = document.createElement('iframe')
  frame.title = 'Lecteur Deezer'
  frame.allow = 'encrypted-media; clipboard-write; autoplay'
  frame.width = '100%'
  frame.height = '152'
  let current = ''
  const show = () => (frame.src = `https://widget.deezer.com/widget/auto/track/${current}?tracklist=false&autoplay=true`)
  host.append(frame)
  return {
    open(id) {
      current = id
      show()
    },
    play: () => !frame.src && show(),
    pause: () => frame.removeAttribute('src'), // seul moyen d'arrêter le son
    destroy: () => host.replaceChildren(),
  }
}
