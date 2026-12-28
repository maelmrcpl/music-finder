import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

vi.mock('./full/youtube', () => ({ youtube: async () => ({ open() {}, play() {}, pause() {}, destroy() {} }) }))
const { default: App } = await import('./App.vue')
const { default: ShareButton } = await import('./components/ShareButton.vue')
const { invitation, navigate, takeInvitation } = await import('./route')
const { useLibrary } = await import('./useLibrary')
const { useProfiles } = await import('./useProfiles')

const ID = 'abcdefghijkl'
const track = (id: number) => ({ id, title: `Titre ${id}`, artist: 'A', cover: '', duration: 200, has_preview: true, video: null })
const settings = { discovery: 'decouverte', fresh: true, slowed: 'oui', intensity: 'fond' }
let sent: { url: string; body: Record<string, unknown> }[]
let found: { status: number; body: object }
let wrapper: ReturnType<typeof mount>

beforeEach(() => {
  sent = []
  found = { status: 200, body: { kind: 'radio', name: 'Muscu', tracks: [track(1), track(2)], settings } }
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (init?.body) sent.push({ url, body: JSON.parse(init.body as string) })
    const reply = (status: number, body: object) => ({ ok: status < 400, status, json: async () => body })
    if (url.startsWith('/api/share/')) return reply(found.status, found.body)
    if (url === '/api/share') return reply(200, { id: ID })
    if (url.startsWith('/api/full/')) return reply(200, { youtube: ['videoperso1'], spotify: null, deezer: null })
    return reply(200, url === '/api/me' ? { available: false, user: null } : { picks: [], tracks: [] })
  })
})
afterEach(() => {
  wrapper?.unmount()
  localStorage.removeItem('music-finder:parrain')
})
const button = (text: string) => wrapper.findAll('button').find((b) => b.text() === text)!

test('partager : seuls les titres, le nom et les réglages partent', async () => {
  const seeds = [{ ...track(1), video: 'videoperso1', verdict: 'adore', email: 'a@exemple.fr' }]
  wrapper = mount(ShareButton, { props: { kind: 'radio', name: 'Muscu', tracks: seeds, settings: settings as never } })
  await button('Partager').trigger('click')
  await flushPromises()
  expect(sent).toEqual([{ url: '/api/share', body: { kind: 'radio', name: 'Muscu', settings, tracks: [{ ...track(1), video: 'videoperso1' }] } }])
  expect(wrapper.find('input').element.value).toBe(`${location.origin}/?partage=${ID}`)
  await wrapper.setProps({ tracks: [track(3)] })
  expect(wrapper.find('input').exists(), 'liste changée : ce lien ne la montre pas').toBe(false)
})

test('ouvrir un partage : titres gardés dans sa sélection, sans doublon', async () => {
  const { selection } = useLibrary()
  selection.value = [{ ...track(1), album: '', link: '', isrc: null, bpm: null, key: null, camelot: null, waveform: null, loudness: null }]
  navigate({ name: 'shared', id: ID })
  wrapper = mount(App)
  await flushPromises()
  expect(wrapper.find('h1').text()).toBe('Muscu')
  await button('Ajouter à ma sélection').trigger('click')
  expect(selection.value.map((t) => t.id)).toEqual([1, 2])
})

test('ouvrir un mode infini partagé : un profil à part, avec ses réglages', async () => {
  const { profiles, profile } = useProfiles()
  const before = JSON.stringify(profiles.value)
  navigate({ name: 'shared', id: ID })
  wrapper = mount(App)
  await flushPromises()
  await button('Mode infini').trigger('click')
  await flushPromises()
  expect(profile.value.name).toBe('Muscu')
  expect(profile.value.station.settings).toEqual(settings)
  expect(profile.value.station.seeds.map((s) => s.id)).toEqual([1, 2])
  expect(JSON.stringify(profiles.value.slice(0, -1)), 'les autres profils ne bougent pas').toBe(before)
})

test('partage disparu : on le dit', async () => {
  found = { status: 404, body: { detail: 'Ce lien n’existe pas.' } }
  navigate({ name: 'shared', id: ID })
  wrapper = mount(App)
  await flushPromises()
  expect(wrapper.find('[role=alert]').text()).toContain('Ce lien n’existe pas.')
})

test('invitation gardée un mois, et retirée de l’adresse', () => {
  history.replaceState(null, '', '/?parrain=abcd1234&page=selection')
  takeInvitation()
  expect(location.search).toBe('?page=selection')
  expect(invitation()).toBe('abcd1234')
  vi.spyOn(Date, 'now').mockReturnValue(Date.now() + 31 * 86_400_000)
  expect(invitation()).toBe('')
  vi.restoreAllMocks()
  history.replaceState(null, '', '/?parrain=<script>')
  localStorage.removeItem('music-finder:parrain')
  takeInvitation()
  expect(invitation()).toBe('')
})
