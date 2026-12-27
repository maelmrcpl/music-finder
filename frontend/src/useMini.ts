import { shallowRef, watch } from 'vue'
import { useFull } from './useFull'

/**
 * Petite fenêtre toujours au premier plan, avec la vidéo et les avis. Chrome et Edge sur ordinateur, Firefox depuis
 * la version 151. Ailleurs, le bouton n'apparaît pas et le lecteur reste dans la page.
 */
interface PictureInPicture {
  requestWindow(options: { width: number; height: number }): Promise<Window>
}
const maker = () => (window as { documentPictureInPicture?: PictureInPicture }).documentPictureInPicture
const KEYS = /^(?:Digit|Numpad)[1-4]$|^Key[NE]$/ // avis, passer, pause

const pane = shallowRef<Window | null>(null)
const full = useFull()

/** À appeler depuis un clic : le navigateur l'exige. */
async function open() {
  if (pane.value) return pane.value.focus()
  const made = await maker()?.requestWindow({ width: 380, height: 400 }).catch(() => undefined)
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
  made.addEventListener('pagehide', () => {
    if (pane.value !== made) return
    // La vidéo revient dans la page. Si on ne la voit pas, elle s'arrête : YouTube interdit de jouer caché.
    // En pause, elle y reste : revenir dans la page la relancerait.
    const paused = full.state.phase === 'playing' && !full.state.playing
    if (paused || document.visibilityState === 'hidden') full.fold()
    pane.value = null
  })
  pane.value = made
}
function close() {
  pane.value?.close()
}
// Plus rien à montrer, ou un service qui ne sait pas jouer là-bas : la petite fenêtre se ferme.
watch(
  () => !full.state.track || full.state.folded || (!!full.state.service && full.state.service !== 'youtube'),
  (over) => over && close(),
)

export const useMini = () => ({ pane, supported: !!maker(), open, close })
