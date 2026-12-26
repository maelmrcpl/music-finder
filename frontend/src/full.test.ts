import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Driver, Listener } from './full/driver'
import example from './example.json'
import { navigate } from './route'
import { FakeAudio, FakeEventSource } from './testing'
import type { Match, Track } from './types'

/** Faux lecteurs officiels : on observe les ordres reçus et on joue leurs réponses. */
const fake = vi.hoisted(() => {
  const calls: string[] = []
  const listeners: Record<string, unknown> = {}
  const create = (name: string) =>
    vi.fn(async (_: HTMLElement, listener: unknown) => {
      listeners[name] = listener
      calls.push(`${name}:create`)
      return {
        open: (id: string, at: number) => calls.push(`${name}:open:${id}:${at}`),
        play: () => calls.push(`${name}:play`),
        pause: () => calls.push(`${name}:pause`),
        destroy: () => calls.push(`${name}:destroy`),
      } satisfies Driver
    })
  return { calls, listeners, youtube: create('youtube'), spotify: create('spotify'), deezer: create('deezer') }
})
vi.mock('./full/youtube', () => ({ youtube: fake.youtube }))
vi.mock('./full/spotify', () => ({ spotify: fake.spotify }))
vi.mock('./full/deezer', () => ({ deezer: fake.deezer }))

const { default: App } = await import('./App.vue')
const { useFull } = await import('./useFull')
const { usePlayer } = await import('./usePlayer')

const source = example.source as Track
const match = (id: number) =>
  ({ ...(example.match as unknown as Match), id, title: `Titre ${id}`, artist: `Artiste ${id}` }) as Match
const player = (name: string) => fake.listeners[name] as Listener
const opened = () => fake.calls.filter((c) => c.includes(':open:'))

let wrapper: ReturnType<typeof mount>
let sources: Record<number, object>
let video: { status: number; body: object }

beforeEach(async () => {
  fake.calls.length = 0
  sources = {}
  video = { status: 200, body: { id: 'videoperso1', title: 'T', channel: 'C' } }
  vi.stubGlobal('fetch', async (url: string) => {
    const reply = (status: number, body: object) => ({ ok: status < 400, status, json: async () => body })
    if (url.startsWith('/api/full/')) {
      const id = Number(url.split('/').at(-1))
      return sources[id] ? reply(200, sources[id]) : reply(502, { detail: 'Deezer ne répond pas.' })
    }
    if (url.startsWith('/api/videos')) {
      const ids = [...new URLSearchParams(url.split('?')[1]).values()]
      return reply(200, Object.fromEntries(ids.map((i) => [i, (sources[Number(i)] as { youtube?: string[] })?.youtube ?? []])))
    }
    if (url.startsWith('/api/video')) return reply(video.status, video.body)
    return reply(200, url === '/api/me' ? { available: false, user: null } : {})
  })
  navigate({ name: 'home' })
  wrapper = mount(App, { attachTo: document.body, global: { stubs: { transitionGroup: false } } })
  navigate({ name: 'results', ids: [source.id] })
  await flushPromises()
  const stream = FakeEventSource.last
  stream.send({ type: 'source', track: source, tracks: [source] })
  stream.send({ type: 'results', tracks: [match(1), match(2), match(3)] })
  stream.send({ type: 'done', cached: false, stats: { candidates: 9, compared: 3 }, warnings: [] })
  await flushPromises()
})
afterEach(() => {
  useFull().withdraw()
  useFull().onlyWhole.value = false
  useFull().history.value = []
  usePlayer().close()
  wrapper.unmount()
})

let next = 0
/** Des identifiants neufs à chaque test : les sources d'un titre ne sont demandées qu'une fois. */
function tracks(...found: object[]) {
  return found.map((entry) => {
    const id = 1000 + next++
    sources[id] = { youtube: [], spotify: null, deezer: id, ...entry }
    return match(id)
  })
}
const accept = async () => {
  await wrapper.find('.ask .button').trigger('click')
  await flushPromises()
}

test('rien n’est chargé chez le service avant l’accord, demandé une seule fois', async () => {
  const [a, b] = tracks({ youtube: ['aaaaaaaaaaa'] }, { youtube: ['bbbbbbbbbbb'] })
  await useFull().listen(a, [a, b])
  await flushPromises()
  expect(fake.youtube).not.toHaveBeenCalled()
  expect(wrapper.find('.ask').text()).toContain('Écouter avec YouTube')
  await accept()
  expect(opened()).toEqual(['youtube:open:aaaaaaaaaaa:0'])
  player('youtube').playing(true)
  player('youtube').ended()
  await flushPromises()
  expect(opened().at(-1)).toBe('youtube:open:bbbbbbbbbbb:0')
  expect(fake.calls.filter((c) => c === 'youtube:create')).toHaveLength(1) // même lecteur, réutilisé
})

test('vidéo bloquée : la suivante, puis un autre service, avec une explication', async () => {
  const [a] = tracks({ youtube: ['aaaaaaaaaaa', 'bbbbbbbbbbb'], spotify: 's'.repeat(22) })
  await useFull().listen(a)
  await flushPromises()
  await accept()
  player('youtube').failed(true)
  await flushPromises()
  expect(opened().at(-1)).toBe('youtube:open:bbbbbbbbbbb:0')
  player('youtube').failed(true)
  await flushPromises()
  expect(wrapper.find('.ask').text()).toContain('YouTube ne peut pas lire ce titre ici')
  await accept()
  expect(opened().at(-1)).toBe(`spotify:open:${'s'.repeat(22)}:0`)
  expect(fake.calls).toContain('youtube:destroy')
})

test('un seul son à la fois : l’extrait replie le titre entier, et inversement', async () => {
  const [a] = tracks({ youtube: ['aaaaaaaaaaa'] })
  const full = useFull()
  await full.listen(a)
  await flushPromises()
  await accept()
  player('youtube').playing(true)
  usePlayer().play(match(1))
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('youtube:pause')
  expect(full.state.folded).toBe(true)
  player('youtube').playing(false)
  await wrapper.find('.full .round').trigger('click')
  await flushPromises()
  expect(usePlayer().state.track).toBeNull()
  expect(fake.calls.at(-1)).toBe('youtube:play')
})

test('l’écoute continue sur une autre page', async () => {
  const [a, b] = tracks({ youtube: ['aaaaaaaaaaa'] }, { youtube: ['bbbbbbbbbbb'] })
  await useFull().listen(a, [a, b])
  await flushPromises()
  await accept()
  navigate({ name: 'about' })
  await flushPromises()
  expect(fake.calls).not.toContain('youtube:destroy')
  await wrapper.find('[aria-label="Titre entier suivant"]').trigger('click')
  await flushPromises()
  expect(opened().at(-1)).toBe('youtube:open:bbbbbbbbbbb:0')
})

test('reprise : la position est retenue et proposée à l’accueil', async () => {
  const [a] = tracks({ youtube: ['aaaaaaaaaaa'] })
  await useFull().listen(a)
  await flushPromises()
  await accept()
  player('youtube').playing(true)
  player('youtube').progress(83, 240)
  useFull().close()
  navigate({ name: 'home' })
  await flushPromises()
  expect(wrapper.find('.resume').text()).toContain('Reprendre à 1:23')
  await wrapper.find('.resume li button').trigger('click')
  await flushPromises()
  expect(opened().at(-1)).toBe('youtube:open:aaaaaaaaaaa:83')
})

test('vidéos entières seulement : les titres sans vidéo sont passés, sauf choix direct', async () => {
  const [a, b, c] = tracks({ youtube: ['aaaaaaaaaaa'] }, { spotify: 's'.repeat(22) }, { youtube: ['ccccccccccc'] })
  const full = useFull()
  await full.listen(a, [a, b, c])
  await flushPromises()
  await accept()
  full.onlyWhole.value = true
  player('youtube').playing(true)
  player('youtube').ended()
  await flushPromises()
  expect(opened().at(-1)).toBe('youtube:open:ccccccccccc:0')
  await full.listen(b, [a, b, c])
  await flushPromises()
  expect(full.state.service).toBe('spotify')
})

test('bonne vidéo indiquée par l’utilisateur, retenue pour la prochaine fois', async () => {
  const [a] = tracks({ spotify: 's'.repeat(22) })
  await useFull().listen(a)
  await flushPromises()
  await wrapper.find('.full .services .text-button').trigger('click')
  video = { status: 404, body: { detail: 'Cette vidéo n’existe plus.' } }
  await wrapper.find('.paste input').setValue('https://youtu.be/videoperso1')
  await wrapper.find('.paste').trigger('submit')
  await flushPromises()
  expect(wrapper.find('.paste .error').text()).toContain('n’existe plus')
  video = { status: 200, body: { id: 'videoperso1', title: 'T', channel: 'C' } }
  await wrapper.find('.paste').trigger('submit')
  await flushPromises()
  await accept()
  expect(opened().at(-1)).toBe('youtube:open:videoperso1:0')
  await useFull().listen(a)
  await flushPromises()
  expect(opened().at(-1)).toBe('youtube:open:videoperso1:0')
})

test('panne du serveur : message et nouvel essai', async () => {
  const lost = match(9999)
  await useFull().listen(lost)
  await flushPromises()
  expect(wrapper.find('.full [role=alert]').text()).toContain('Deezer ne répond pas.')
  sources[9999] = { youtube: ['zzzzzzzzzzz'], spotify: null, deezer: 9999 }
  await wrapper.find('.full [role=alert] .button').trigger('click')
  await flushPromises()
  expect(wrapper.find('.ask').exists()).toBe(true)
})

test('réponse en retard d’un titre abandonné : ignorée', async () => {
  const [a, b] = tracks({ youtube: ['aaaaaaaaaaa'] }, { youtube: ['bbbbbbbbbbb'] })
  const first = useFull().listen(a, [a, b])
  const second = useFull().listen(b, [a, b])
  await Promise.all([first, second])
  await flushPromises()
  await accept()
  expect(opened()).toEqual(['youtube:open:bbbbbbbbbbb:0'])
})

test('enchaînement : jamais coupé par une nouvelle demande d’accord', async () => {
  const [a, b, c] = tracks({ youtube: ['aaaaaaaaaaa'] }, { spotify: 's'.repeat(22) }, { youtube: ['ccccccccccc'] })
  await useFull().listen(a, [a, b, c])
  await flushPromises()
  await accept()
  player('youtube').playing(true)
  player('youtube').ended()
  await flushPromises()
  expect(opened().at(-1)).toBe('youtube:open:ccccccccccc:0')
})

test('liste sans aucune vidéo entière : les extraits prennent le relais', async () => {
  const [a, b] = tracks({ spotify: 's'.repeat(22) }, { spotify: 't'.repeat(22) })
  const full = useFull()
  full.onlyWhole.value = true
  await full.listen(a, [a, b], 0, 1)
  await flushPromises()
  expect(wrapper.find('.full [role=alert]').text()).toContain('Plus aucun titre')
  await wrapper.find('.full [role=alert] .button').trigger('click')
  await flushPromises()
  expect(full.state.track).toBeNull()
  expect(usePlayer().state.track?.id).toBe(a.id)
  expect(usePlayer().state.chain).toBe(false) // la préférence ne change pas
  navigate({ name: 'about' })
  await flushPromises()
  FakeAudio.last.dispatchEvent(new Event('ended'))
  expect(usePlayer().state.track?.id).toBe(b.id)
})

test('avant l’accord, on annonce qu’un titre sans vidéo peut se limiter à 30 secondes', async () => {
  const [a] = tracks({ spotify: 's'.repeat(22) })
  await useFull().listen(a)
  await flushPromises()
  expect(wrapper.find('.ask').text()).toContain('sinon 30 secondes')
})

test('« Créer une playlist » : la pause voulue est respectée au retour', async () => {
  const [a] = tracks({ youtube: ['aaaaaaaaaaa'] })
  HTMLDialogElement.prototype.showModal = () => undefined
  await useFull().listen(a)
  await flushPromises()
  await accept()
  player('youtube').playing(true)
  player('youtube').playing(false)
  await wrapper.find('[aria-label="Créer une playlist"]').trigger('click')
  await flushPromises()
  expect(useFull().state.folded).toBe(true)
  await wrapper.find('dialog').trigger('close')
  expect(useFull().state.folded).toBe(false)
  expect(fake.calls).not.toContain('youtube:play')
  player('youtube').playing(true)
  await wrapper.find('[aria-label="Créer une playlist"]').trigger('click')
  await flushPromises()
  await wrapper.find('dialog').trigger('close')
  expect(fake.calls.at(-1)).toBe('youtube:play')
})
