import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Driver, Listener } from './full/driver'
import { navigate } from './route'

/** Mode infini avec Spotify : la moitié des titres proposés n'y sont pas. */
const fake = vi.hoisted(() => ({ opened: [] as string[], listener: null as unknown }))
const create = (name: string) => async (_: HTMLElement, listener: unknown) => {
  fake.listener = listener
  return { open: (id: string) => void fake.opened.push(`${name}:${id}`), play() {}, pause() {}, destroy() {} } satisfies Driver
}
vi.mock('./full/youtube', () => ({ youtube: create('youtube') }))
vi.mock('./full/spotify', () => ({ spotify: create('spotify') }))
const { default: App } = await import('./App.vue')
const { useFull } = await import('./useFull')
const { useRadio } = await import('./useRadio')
const { useProfiles } = await import('./useProfiles')

const full = useFull()
const on = (id: number) => (has(id) ? String(id).padStart(22, '0') : null)
let has: (id: number) => boolean
let asked: { count: number; avoid: { title: string }[] }[]
let base = 0 // les identifiants connus le restent d'un test à l'autre
let batch: number
let wrapper: ReturnType<typeof mount>
const seed = () => ({ id: base + 9, title: 'Départ', artist: 'Source', video: 'video000009' })

beforeEach(async () => {
  base += 10_000
  asked = []
  batch = 0
  has = (id) => id % 2 === 1
  fake.opened.length = 0
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const reply = (body: object) => ({ ok: true, status: 200, json: async () => body })
    if (url.startsWith('/api/services')) {
      const ids = [...new URLSearchParams(url.split('?')[1]).values()].map(Number)
      return reply(Object.fromEntries(ids.map((id) => [id, { spotify: on(id), deezer: id, identified: true }])))
    }
    if (url.startsWith('/api/full/')) return reply({ youtube: ['video000009'], spotify: on(Number(url.split('/').at(-1))), deezer: 1, complete: true, identified: true })
    if (url !== '/api/radio') return reply(url === '/api/me' ? { available: false, user: null } : {})
    const sent = JSON.parse(String(init?.body))
    asked.push(sent)
    const first = base + ++batch * 100
    const tracks = Array.from({ length: sent.count }, (_, n) => ({
      id: first + n, title: `Titre ${first + n}`, artist: `Artiste ${first + n}`, cover: '', duration: 200, has_preview: true, video: 'video000001', near: 'Départ', discovery: false,
    }))
    return reply({ tracks })
  })
  navigate({ name: 'radio' })
  wrapper = mount(App, { attachTo: document.body })
  full.accepted.value = ['youtube', 'spotify']
  await flushPromises()
})
afterEach(() => {
  full.withdraw()
  useRadio().stop()
  useProfiles().clear()
  wrapper.unmount()
})
const pick = (text: string) => wrapper.findAll('.radio .presets button').find((b) => b.text() === text)!

test('choix visible avant de lancer, YouTube par défaut, retenu dans le navigateur', async () => {
  expect(pick('YouTube').attributes('aria-pressed')).toBe('true')
  await pick('Spotify').trigger('click')
  expect(pick('Spotify').attributes('aria-pressed')).toBe('true')
  expect(wrapper.find('.radio').text()).toContain('Les titres introuvables sur Spotify sont passés')
  expect(localStorage.getItem('music-finder:ecoute-service') ?? '').toContain('spotify')
})

test('mode infini avec Spotify : seuls ses titres sont prévus, et joués par lui', async () => {
  await pick('Spotify').trigger('click')
  await useRadio().begin([seed()])
  await flushPromises()
  expect(asked[0].count).toBe(12)
  expect(useRadio().coming.value.map((t) => t.id - base)).toEqual([101, 103, 105, 107, 109, 111])
  ;(fake.listener as Listener).playing(true)
  full.step(1)
  await flushPromises()
  expect(fake.opened).toEqual([`spotify:${on(base + 9)}`, `spotify:${on(base + 101)}`])
})

test('aucun titre proche sur Spotify : on redemande sans les absents, puis on le dit', async () => {
  has = (id) => id === base + 9
  await pick('Spotify').trigger('click')
  await useRadio().begin([seed()])
  await flushPromises()
  expect(asked).toHaveLength(3)
  expect(asked[1].avoid.map((t) => t.title)).toContain(`Titre ${base + 100}`)
  expect(wrapper.find('.radio .notice').text()).toContain('Aucun des titres proches n’a été trouvé sur Spotify')
})

test('passer à Spotify en cours d’écoute : même titre, et la suite est revue', async () => {
  await useRadio().begin([seed()])
  await flushPromises()
  expect(fake.opened).toEqual(['youtube:video000009'])
  await pick('Spotify').trigger('click')
  await flushPromises()
  expect(fake.opened.at(-1)).toBe(`spotify:${on(base + 9)}`)
  expect(useRadio().coming.value).toHaveLength(6)
  expect(useRadio().coming.value.every((t) => has(t.id))).toBe(true)
})

test('service changé dans le lecteur : on dit pour quoi il vaut', async () => {
  await useRadio().begin([seed()])
  await flushPromises()
  const services = () => wrapper.findAll('.full .presets button')
  await services().find((b) => b.text() === 'Spotify')!.trigger('click')
  expect(wrapper.find('.toast').text()).toContain('Spotify pour toute l’écoute')
  await services().find((b) => b.text() === 'Deezer')!.trigger('click')
  expect(wrapper.find('.toast').text()).toContain('Deezer pour ce titre seulement')
  expect(pick('Spotify').attributes('aria-pressed')).toBe('true')
})

test('premier accord : Spotify se propose à côté de YouTube', async () => {
  full.accepted.value = []
  await useRadio().begin([seed()])
  await flushPromises()
  const plain = wrapper.findAll('.full button').find((b) => b.text() === 'Plutôt avec Spotify')!
  await plain.trigger('click')
  expect(wrapper.find('.full .ask').text()).toContain('en entier si tu y es connecté')
  expect(fake.opened).toEqual([]) // rien de chargé sans accord
})

test('lancé lecteur replié, sans titre de départ à jouer : le lecteur se rouvre et joue', async () => {
  await useRadio().begin([seed()])
  await flushPromises()
  full.fold()
  useRadio().set({ straight: true })
  await useRadio().start()
  await flushPromises()
  expect(full.state.folded).toBe(false)
  expect(fake.opened).toHaveLength(2)
  useRadio().set({ straight: false })
})

test('plus rien chez Spotify : « Continuer avec YouTube » joue le titre, et la suite ne le coupe pas', async () => {
  has = () => false
  await pick('Spotify').trigger('click')
  await useRadio().begin([seed()])
  await flushPromises()
  expect(full.state.exhausted).toBe(true)
  await wrapper.findAll('.full button').find((b) => b.text() === 'Continuer avec YouTube')!.trigger('click')
  await flushPromises()
  await flushPromises()
  expect(full.state.track?.id).toBe(base + 9)
  expect(fake.opened).toEqual(['youtube:video000009'])
  expect(useRadio().coming.value).toHaveLength(6)
})

test('suite prévue absente de Spotify : d’autres titres sont demandés, et l’écoute continue', async () => {
  await useRadio().begin([seed()])
  await flushPromises()
  ;(fake.listener as Listener).playing(true)
  // La suite déjà reçue n'y est pas, la prochaine y sera.
  has = (id) => id >= base + 200
  await pick('Spotify').trigger('click')
  await flushPromises()
  full.step(1)
  await flushPromises()
  await flushPromises()
  expect(fake.opened.at(-1)).toMatch(/^spotify:/)
  expect(full.state.phase).toBe('playing')
})

test('titre de départ introuvable : son lien collé est retenu, et il passe juste après', async () => {
  has = (id) => id >= base + 100
  await pick('Spotify').trigger('click')
  await useRadio().begin([seed()])
  await flushPromises()
  await flushPromises()
  expect(full.state.track?.id).toBe(base + 100)
  const seeds = wrapper.find('.songs.long')
  expect(seeds.text()).toContain('introuvable sur Spotify')
  await seeds.find('.relink button').trigger('click')
  await seeds.find('.relink input').setValue('https://open.spotify.com/album/abc')
  await seeds.find('.relink form').trigger('submit')
  expect(seeds.find('.error').text()).toContain('Colle l’adresse d’un titre')
  const own = 'z'.repeat(22)
  await seeds.find('.relink input').setValue(`https://open.spotify.com/intl-fr/track/${own}?si=1`)
  await seeds.find('.relink form').trigger('submit')
  await flushPromises()
  expect(seeds.text()).not.toContain('introuvable')
  expect(useRadio().coming.value[0].id).toBe(base + 9)
  expect(full.state.track?.id).toBe(base + 100) // le titre en cours n'est pas coupé
  full.step(1)
  await flushPromises()
  expect(fake.opened.at(-1)).toBe(`spotify:${own}`)
  expect(localStorage.getItem('music-finder:ecoute-spotify')).toContain(own)
})

test('lien Spotify collé dans le lecteur : le titre en cours repart avec lui, et on peut l’oublier', async () => {
  await useRadio().begin([seed()])
  await flushPromises()
  const button = (text: string) => wrapper.findAll('.full button').find((b) => b.text() === text)!
  await button('Mauvaise vidéo ?').trigger('click')
  await wrapper.find('.full .paste input').setValue(`spotify:track:${'y'.repeat(22)}`)
  await wrapper.find('.full .paste').trigger('submit')
  await flushPromises()
  expect(fake.opened.at(-1)).toBe(`spotify:${'y'.repeat(22)}`)
  await button('Mauvais titre ?').trigger('click')
  await button('Oublier mon lien Spotify').trigger('click')
  await flushPromises()
  expect(full.ownSpotify.has(base + 9)).toBe(false)
})
