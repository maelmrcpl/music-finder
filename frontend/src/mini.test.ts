import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Driver, Listener } from './full/driver'
import { navigate } from './route'

const fake = vi.hoisted(() => {
  const calls: string[] = []
  const listeners: Record<string, unknown> = {}
  const create = (name: string) => async (_: HTMLElement, listener: unknown) => {
    listeners[name] = listener
    return {
      open: (id: string, at: number) => calls.push(`${name}:open:${id}:${at}`),
      play: () => calls.push(`${name}:play`),
      pause: () => calls.push(`${name}:pause`),
      destroy: () => calls.push(`${name}:destroy`),
    } satisfies Driver
  }
  return { calls, listeners, page: create('page'), mini: create('mini') }
})
vi.mock('./full/youtube', () => ({ youtube: fake.page }))
vi.mock('./full/youtube-frame', () => ({ youtubeFrame: fake.mini }))

/** Petite fenêtre du navigateur : un autre document, et ses événements. */
class Pane extends EventTarget {
  document = document.implementation.createHTMLDocument('')
  close = () => this.dispatchEvent(new Event('pagehide'))
  innerWidth = 380
  innerHeight = 400
  resizeBy = (x: number, y: number) => void ((this.innerWidth += x), (this.innerHeight += y))
  focus() {}
}
let pane: Pane
let wished: object
Object.assign(window, { documentPictureInPicture: { requestWindow: async (size: object) => (wished = size, pane = new Pane()) } })

const { default: App } = await import('./App.vue')
const { useFull } = await import('./useFull')
const { useMini } = await import('./useMini')
const full = useFull()
const track = (id: number) => ({ id, title: `Titre ${id}`, artist: 'A', cover: '', has_preview: false, loudness: null, waveform: null })
const says = (name: string) => fake.listeners[name] as Listener
let wrapper: ReturnType<typeof mount>

beforeEach(async () => {
  fake.calls.length = 0
  vi.stubGlobal('fetch', async (url: string) => ({
    ok: true, status: 200,
    json: async () => (url.startsWith('/api/full/') ? { youtube: [`video${url.at(-1)}`], spotify: null, deezer: null } : { available: false, user: null }),
  }))
  navigate({ name: 'selection' })
  wrapper = mount(App, { attachTo: document.body })
  full.accepted.value = ['youtube']
  void full.listen(track(1), [track(1), track(2)])
  await flushPromises()
  says('page').playing(true)
  says('page').progress(42, 200)
  await wrapper.find('[aria-label="Petite fenêtre au premier plan"]').trigger('click')
  await flushPromises()
})
afterEach(async () => {
  full.withdraw()
  await flushPromises()
  wrapper.unmount()
  useMini().small.value = false
  localStorage.clear()
  vi.restoreAllMocks()
})

test('la vidéo passe dans la petite fenêtre, là où elle en était', async () => {
  expect(fake.calls).toEqual(['page:open:video1:0', 'page:destroy', 'mini:open:video1:42'])
  expect(pane.document.body.textContent).toContain('Titre 1')
  expect(wrapper.find('.full .cover-stage').text()).toContain('La vidéo joue dans la petite fenêtre')
  says('mini').playing(true)
  const passer = pane.document.querySelector<HTMLButtonElement>('[aria-label="Passer"]')!
  passer.click()
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('mini:open:video2:0')
})

test('fermée, la vidéo revient dans la page', async () => {
  says('mini').playing(true)
  says('mini').progress(60, 200)
  pane.close()
  await flushPromises()
  expect(fake.calls.slice(-2)).toEqual(['mini:destroy', 'page:open:video1:60'])
  expect(full.state.folded).toBe(false)
})

test('fermée alors que la page est cachée : rien ne joue sans être vu', async () => {
  says('mini').playing(true)
  says('mini').progress(60, 200)
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
  pane.close()
  await flushPromises()
  expect(full.state.folded).toBe(true)
  expect(fake.calls.filter((c) => c.startsWith('page:open')).length).toBe(1)
  full.unfold()
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('page:open:video1:60')
})

test('fermée en pause : la musique ne se relance pas', async () => {
  says('mini').playing(true)
  says('mini').playing(false)
  pane.close()
  await flushPromises()
  expect(full.state.folded).toBe(true)
  expect(fake.calls.at(-1)).toBe('mini:destroy')
})

test('lecteur fermé : la petite fenêtre se ferme avec lui', async () => {
  const closed = vi.spyOn(pane, 'close')
  full.close()
  await flushPromises()
  expect(closed).toHaveBeenCalled()
  expect(wrapper.find('.full').exists()).toBe(false)
})

test('réduite : les boutons seuls, la vidéo revient dans la page, et le choix est retenu', async () => {
  says('mini').playing(true)
  says('mini').progress(60, 200)
  pane.document.querySelector<HTMLButtonElement>('[aria-label="Boutons seulement"]')!.click()
  await flushPromises()
  expect([pane.innerWidth, pane.innerHeight]).toEqual([264, 76])
  expect(fake.calls.at(-1)).toBe('page:open:video1:60')
  expect(pane.document.querySelector('.stage')).toBeNull()
  says('page').playing(true)
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
  pane.close()
  await flushPromises()
  expect(full.state.folded).toBe(false)
  await wrapper.find('[aria-label="Petite fenêtre au premier plan"]').trigger('click')
  await flushPromises()
  expect(wished).toEqual({ width: 264, height: 76 })
  expect(fake.calls.at(-1)).toBe('page:open:video1:60')
  pane.document.querySelector<HTMLButtonElement>('[aria-label="Agrandir avec la vidéo"]')!.click()
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('mini:open:video1:60')
})
