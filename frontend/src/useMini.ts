import { ref, shallowRef, watch } from 'vue'
import { load, save } from './storage'
import { useFull } from './useFull'

/**
 * Petite fenêtre toujours au premier plan, avec la vidéo et les avis. Chrome et Edge sur ordinateur, Firefox depuis
 * la version 151. Ailleurs, le bouton n'apparaît pas et le lecteur reste dans la page.
 * Réduite, elle ne garde que les boutons : la vidéo reste alors dans la page.
 */
interface PictureInPicture {
  requestWindow(options: { width: number; height: number }): Promise<Window>
}
const maker = () => (window as { documentPictureInPicture?: PictureInPicture }).documentPictureInPicture
const KEYS = /^(?:Digit|Numpad)[1-4]$|^Key[NE]$/ // avis, passer, pause

const SMALL = { width: 264, height: 76 }
type Size = typeof SMALL
const isSize = (v: unknown): v is Size => {
  const s = v as Size | null
  return !!s && s.width >= 240 && s.height >= 60 && s.width < 4000 && s.height < 4000
}

const small = ref(load('mini-reduite', (v): v is boolean => typeof v === 'boolean', false))
const pane = shallowRef<Window | null>(null)
const size = () => (small.value ? SMALL : load('mini-taille', isSize, { width: 380, height: 400 }))
const full = useFull()

/** À appeler depuis un clic : le navigateur l'exige. */
async function open() {
  if (pane.value) return pane.value.focus()
  const made = await maker()?.requestWindow(size()).catch(() => undefined)
  if (!made) return
  for (const sheet of document.querySelectorAll('link[rel="stylesheet"], style')) made.document.head.append(sheet.cloneNode(true))
  made.document.documentElement.lang = 'fr'
  made.document.title = 'Music Finder'
  made.document.body.className = 'mini-window'
  // Les raccourcis de la page valent aussi ici.
  made.addEventListener('keydown', (event) => {
    if (!KEYS.test(event.code) || event.ctrlKey || event.metaKey || event.altKey) return
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: event.key, code: event.code, bubbles: true }))
  })
  let settle: ReturnType<typeof setTimeout> | undefined
  made.addEventListener('resize', () => {
    clearTimeout(settle)
    settle = setTimeout(() => {
      if (!small.value && pane.value === made) save('mini-taille', { width: made.innerWidth, height: made.innerHeight })
    }, 300)
  })
  made.addEventListener('pagehide', () => {
    if (pane.value !== made) return
    pane.value = null
    if (small.value) return // la vidéo n'a pas quitté la page
    // La vidéo revient dans la page. Si on ne la voit pas, elle s'arrête : YouTube interdit de jouer caché.
    // En pause, elle y reste : revenir dans la page la relancerait.
    const paused = full.state.phase === 'playing' && !full.state.playing
    if (paused || document.visibilityState === 'hidden') full.fold()
  })
  pane.value = made
}
/** Réduit ou agrandit. Depuis un clic dans la petite fenêtre : le navigateur l'exige pour changer sa taille. */
function shrink(on: boolean) {
  small.value = on
  save('mini-reduite', on)
  const { width, height } = size()
  pane.value?.resizeBy(width - pane.value.innerWidth, height - pane.value.innerHeight)
}
function close() {
  pane.value?.close()
}
// Plus rien à montrer, ou un service qui ne sait pas jouer là-bas : la petite fenêtre se ferme.
watch(
  () => !full.state.track || full.state.folded || (!!full.state.service && full.state.service !== 'youtube'),
  (over) => over && close(),
)

export const useMini = () => ({ pane, small, supported: !!maker(), open, shrink, close })
