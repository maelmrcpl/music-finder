import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Profiles } from './api'
import App from './App.vue'
import example from './example.json'
import { merge } from './merge'
import { keepPending } from './pendingExport'
import { navigate, route } from './route'
import { FakeEventSource } from './testing'
import type { Match, Track } from './types'
import { useAccount } from './useAccount'
import { useLibrary, type Saved } from './useLibrary'
import { emptyStation, useProfiles, type Profile } from './useProfiles'

const track = (id: number): Saved => ({
  id, title: `Titre ${id}`, artist: `Artiste ${id}`, cover: '', album: '', link: 'https://www.deezer.com/track/1',
  isrc: `ISRC${id}`, bpm: 120, key: null, camelot: null, has_preview: true, waveform: null, loudness: null,
})
const ids = (tracks: { id: number }[]) => tracks.map((t) => t.id)
const { selection, recents } = useLibrary()

/** Faux serveur : un compte, sa sélection, et les exports demandés. */
class Server {
  user: { id: string; name: string; email: string } | null = { id: 'u1', name: 'Alex', email: 'a@exemple.fr' }
  library = { version: 0, selection: [] as Saved[], recents: [] as Saved[] }
  profiles: Profiles = { version: 0, profiles: [], tired: [] }
  services: Record<string, { connected: boolean }> = { spotify: { connected: true }, youtube: { connected: false } }
  exported: unknown[] = []
  events: object[] = []
  down = false
  handle = async (url: string, init: RequestInit = {}) => {
    const reply = (status: number, body: unknown) => ({ ok: status < 400, status, json: async () => structuredClone(body) })
    if (this.down) throw new TypeError('réseau')
    const call = `${init.method ?? 'GET'} ${url}`
    if (call === 'GET /api/me') return reply(200, { available: true, user: this.user })
    if (call === 'GET /api/export') return reply(200, this.services)
    if (call.startsWith('POST /api/export/')) {
      this.exported.push(JSON.parse(String(init.body)))
      const chunks = this.events.map((e) => new TextEncoder().encode(`${JSON.stringify(e)}\n`))
      return { ok: true, status: 200, body: { getReader: () => ({ read: async () => ({ done: !chunks.length, value: chunks.shift() }) }) } }
    }
    if (call === 'POST /api/logout' || call === 'DELETE /api/me') {
      this.user = null
      return reply(200, { ok: true })
    }
    if (!this.user) return reply(401, { detail: 'Connecte-toi pour continuer.' })
    if (call === 'GET /api/profiles') return reply(200, this.profiles)
    if (call === 'GET /api/library') return reply(200, this.library)
    const sent = JSON.parse(String(init.body))
    if (call === 'PUT /api/profiles') {
      if (sent.version !== this.profiles.version) return reply(409, this.profiles)
      this.profiles = { ...sent, version: sent.version + 1 }
      return reply(200, { version: this.profiles.version })
    }
    if (sent.version !== this.library.version) return reply(409, this.library)
    this.library = { ...sent, version: sent.version + 1 }
    return reply(200, { version: this.library.version })
  }
}

let server: Server
let wrapper: ReturnType<typeof mount>
const assign = vi.fn()

async function openApp() {
  wrapper = mount(App, { attachTo: document.body })
  await flushPromises()
}
async function settle() {
  await flushPromises()
  vi.advanceTimersByTime(900)
  await flushPromises()
}
const click = async (label: string) => {
  const target = wrapper.findAll('button, a').find((b) => b.text().includes(label))
  if (!target) throw new Error(`« ${label} » absent de : ${wrapper.text()}`)
  await target.trigger('click')
  await flushPromises()
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  server = new Server()
  vi.stubGlobal('fetch', server.handle)
  vi.spyOn(location, 'assign').mockImplementation(assign)
  assign.mockClear()
  navigate({ name: 'selection' })
})
afterEach(async () => {
  wrapper?.unmount()
  useAccount().user.value = null
  selection.value = []
  recents.value = []
  useProfiles().clear()
  localStorage.removeItem('music-finder:synchro-profils')
  await flushPromises()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

test('réunir deux listes : ajouts gardés, retraits respectés des deux côtés', () => {
  const list = (...n: number[]) => n.map((id) => ({ id }))
  expect(ids(merge([], list(1, 2), list(2, 3)))).toEqual([2, 3, 1])
  expect(ids(merge([1, 2, 3], list(1, 3, 4), list(1, 2, 5)))).toEqual([1, 5, 4])
  expect(merge([1], list(), list(1))).toEqual([])
})

test('à la connexion, la sélection du navigateur rejoint celle du compte', async () => {
  selection.value = [track(1), track(2)]
  server.library = { version: 4, selection: [track(2), track(9)], recents: [] }
  await openApp()
  expect(ids(selection.value)).toEqual([2, 9, 1])
  expect(ids(server.library.selection)).toEqual([2, 9, 1])
  expect(wrapper.text()).toContain('enregistrée dans ton compte')
})

test('deux appareils modifient en même temps : rien n’est perdu', async () => {
  server.library = { version: 1, selection: [track(1), track(2)], recents: [] }
  await openApp()
  server.library = { version: 2, selection: [track(1), track(2), track(3)], recents: [] } // ajouté ailleurs
  useLibrary().toggleSaved(track(1)) // retiré ici
  useLibrary().toggleSaved(track(4)) // ajouté ici
  await settle()
  expect(ids(server.library.selection)).toEqual([2, 3, 4])
  expect(ids(selection.value)).toEqual([2, 3, 4])
})

test('serveur en panne : les changements partent au retour', async () => {
  await openApp()
  server.down = true
  useLibrary().toggleSaved(track(1))
  await settle()
  expect(useAccount().state.value).toBe('failed')
  server.down = false
  window.dispatchEvent(new Event('online'))
  await flushPromises()
  expect(ids(server.library.selection)).toEqual([1])
})

test('déconnexion : la sélection reste dans le compte et quitte l’appareil', async () => {
  selection.value = [track(1)]
  await openApp()
  navigate({ name: 'account' })
  await flushPromises()
  await click('Me déconnecter')
  expect(selection.value).toEqual([])
  expect(ids(server.library.selection)).toEqual([1])
  await settle()
  expect(ids(server.library.selection)).toEqual([1])
})

test('déconnexion refusée si les derniers changements ne sont pas enregistrés', async () => {
  await openApp()
  server.down = true
  useLibrary().toggleSaved(track(1))
  navigate({ name: 'account' })
  await flushPromises()
  await click('Me déconnecter')
  expect(ids(selection.value)).toEqual([1])
  expect(useAccount().user.value).not.toBeNull()
})

test('la sélection d’une autre personne ne se mélange pas', async () => {
  server.library = { version: 1, selection: [track(1)], recents: [] }
  await openApp()
  wrapper.unmount()
  server.user = { id: 'u2', name: 'Sam', email: 's@exemple.fr' }
  server.library = { version: 1, selection: [track(5)], recents: [] }
  await openApp()
  expect(ids(selection.value)).toEqual([5])
  expect(ids(server.library.selection)).toEqual([5])
})

test('session expirée : la sélection reste ici', async () => {
  await openApp()
  server.user = null
  useLibrary().toggleSaved(track(1))
  await settle()
  expect(useAccount().user.value).toBeNull()
  expect(ids(selection.value)).toEqual([1])
  expect(wrapper.text()).toContain('session a expiré')
})

test('supprimer son compte demande confirmation et garde la copie locale', async () => {
  selection.value = [track(1)]
  await openApp()
  navigate({ name: 'account' })
  await flushPromises()
  await click('Supprimer mon compte')
  expect(server.user).not.toBeNull()
  await click('Supprimer définitivement')
  expect(server.user).toBeNull()
  expect(ids(selection.value)).toEqual([1])
})

test('retour de Google : message affiché et adresse nettoyée', async () => {
  history.replaceState({}, '', '/?page=selection&connexion=google')
  await openApp()
  expect(location.search).toBe('?page=selection')
  expect(wrapper.find('.toast').text()).toContain('Connecté')
  wrapper.unmount()
  history.replaceState({}, '', '/?page=selection&probleme=refus')
  await openApp()
  expect(wrapper.find('.toast').text()).toContain('non donnée')
  expect(route.value.name).toBe('selection')
})

test('export direct : progression, lien et titres absents', async () => {
  selection.value = [track(1), track(2)]
  server.events = [
    { type: 'progress', stage: 'match', done: 1, total: 2 },
    { type: 'done', url: 'https://open.spotify.com/playlist/P', added: 1, missing: [2], note: '' },
  ]
  await openApp()
  await click('Créer une playlist')
  await wrapper.find('.named input').setValue('Soirée')
  await wrapper.find('form.outcome').trigger('submit')
  await flushPromises()
  expect(server.exported).toEqual([
    { name: 'Soirée', tracks: [1, 2].map((id) => ({ id, title: `Titre ${id}`, artist: `Artiste ${id}`, isrc: `ISRC${id}` })) },
  ])
  expect(wrapper.find('.export a.primary').attributes('href')).toBe('https://open.spotify.com/playlist/P')
  expect(wrapper.find('.missing').text()).toBe('Titre 2, Artiste 2')
})

test('service non autorisé : départ vers sa page, puis reprise automatique', async () => {
  selection.value = [track(1)]
  await openApp()
  await click('Créer une playlist')
  await click('YouTube')
  await wrapper.find('form.outcome').trigger('submit')
  expect(assign).toHaveBeenCalledWith('/api/connect/youtube?then=%2F%3Fpage%3Dselection')
  expect(server.exported).toEqual([])
  wrapper.unmount()

  server.services.youtube.connected = true
  server.events = [{ type: 'done', url: 'https://www.youtube.com/playlist?list=PL', added: 1, missing: [], note: '' }]
  history.replaceState({}, '', '/?page=selection&connexion=youtube')
  await openApp()
  await flushPromises()
  expect(server.exported).toHaveLength(1)
  expect(wrapper.text()).toContain('Playlist créée avec 1 titre')
  wrapper.unmount()
  await openApp() // recharger la page ne crée pas une seconde playlist
  expect(server.exported).toHaveLength(1)
})

test('autorisation refusée : aucun export ne part', async () => {
  selection.value = [track(1)]
  keepPending({ service: 'spotify', name: 'x', tracks: [track(1)] })
  history.replaceState({}, '', '/?page=selection&probleme=refus')
  await openApp()
  expect(server.exported).toEqual([])
})

test('autorisation expirée en route : proposée à nouveau, sans boucle', async () => {
  selection.value = [track(1)]
  server.events = [{ type: 'failure', message: 'L’autorisation a expiré.', reconnect: true }]
  await openApp()
  await click('Créer une playlist')
  await wrapper.find('form.outcome').trigger('submit')
  await flushPromises()
  expect(assign).not.toHaveBeenCalled()
  await click('Autoriser à nouveau')
  expect(assign).toHaveBeenCalledTimes(1)
})

test('coupure pendant l’export : signalée comme telle', async () => {
  selection.value = [track(1)]
  server.events = [{ type: 'progress', stage: 'add', done: 0, total: 1 }]
  await openApp()
  await click('Créer une playlist')
  await wrapper.find('form.outcome').trigger('submit')
  await flushPromises()
  expect(wrapper.find('.export .notice').text()).toContain('coupée')
})

test('Deezer et Apple Music passent par le service de transfert', async () => {
  selection.value = [track(1), track(2)]
  const writeText = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue(undefined)
  await openApp()
  await click('Créer une playlist')
  await click('Deezer')
  expect(wrapper.find('.steps').text()).toContain('Choisis Deezer comme destination')
  await click('Copier la liste (2 titres)')
  expect(writeText).toHaveBeenCalledWith('Artiste 1 - Titre 1\nArtiste 2 - Titre 2')
  expect(wrapper.text()).toContain('Liste copiée')
  await click('Apple Music')
  expect(wrapper.find('.steps').text()).toContain('Choisis Apple Music')
})

const source = example.source as Track
async function openResults(count: number) {
  await openApp()
  navigate({ name: 'results', ids: [source.id] })
  await flushPromises()
  const tracks = Array.from({ length: count }, (_, i) => ({
    ...(example.match as unknown as Match), id: i + 1, title: `Titre ${i + 1}`, artist: `Artiste ${i + 1}`, isrc: null,
  }))
  FakeEventSource.last.send({ type: 'source', track: source })
  FakeEventSource.last.send({ type: 'results', tracks })
  await flushPromises()
  expect(wrapper.find('.results .heading').text()).not.toContain('Créer une playlist') // classement provisoire
  FakeEventSource.last.send({ type: 'done', cached: false, stats: { candidates: 300, compared: count }, warnings: [] })
  await flushPromises()
}
const sentIds = () => (server.exported.at(-1) as { tracks: { id: number }[] }).tracks.map((t) => t.id)

test('playlist depuis les résultats : titre de départ en premier, 20 titres par défaut', async () => {
  server.events = [{ type: 'done', url: 'https://open.spotify.com/playlist/P', added: 20, missing: [], note: '' }]
  await openResults(40)
  await click('Créer une playlist')
  expect((wrapper.find('.named input').element as HTMLInputElement).value).toBe(`Proche de ${source.title}`)
  await wrapper.find('form.outcome').trigger('submit')
  await flushPromises()
  expect(sentIds()).toEqual([source.id, ...Array.from({ length: 19 }, (_, i) => i + 1)])
  await click('Spotify')
  await wrapper.find('.amount select').setValue(0)
  await wrapper.find('form.outcome').trigger('submit')
  await flushPromises()
  expect(sentIds()).toHaveLength(41)
})

test('playlist depuis les résultats : suit les filtres', async () => {
  await openResults(3)
  await wrapper.findAll('.check').find((c) => c.text().includes('Masquer'))!.find('input').setValue(true)
  server.events = [{ type: 'done', url: 'https://open.spotify.com/playlist/P', added: 3, missing: [], note: '' }]
  await click('Créer une playlist')
  expect(wrapper.find('.amount').exists()).toBe(false) // trop peu de titres pour avoir à choisir
  await wrapper.find('form.outcome').trigger('submit')
  await flushPromises()
  expect(sentIds()).toEqual([1, 2, 3])
})

test('autorisation demandée depuis les résultats : la même liste repart au retour', async () => {
  await openResults(40)
  await click('Créer une playlist')
  await click('YouTube')
  await wrapper.find('form.outcome').trigger('submit')
  expect(assign).toHaveBeenCalledWith(`/api/connect/youtube?then=${encodeURIComponent(`/?titre=${source.id}`)}`)
  wrapper.unmount()
  server.services.youtube.connected = true
  server.events = [{ type: 'done', url: 'https://www.youtube.com/playlist?list=PL', added: 20, missing: [], note: '' }]
  await openApp() // les résultats, eux, ne sont pas encore rechargés
  await flushPromises()
  expect(sentIds()).toHaveLength(20)
  expect(wrapper.text()).toContain('Playlist créée avec 20 titres')
})

test('sans comptes activés, aucun lien de connexion', async () => {
  vi.stubGlobal('fetch', async () => ({ ok: true, status: 200, json: async () => ({ available: false, user: null }) }))
  await openApp()
  expect(wrapper.find('nav').text()).not.toContain('Se connecter')
})

const profileOf = (id: string, title: string, changed: number, more: Partial<Profile> = {}): Profile => ({
  id, name: id, changed, station: { ...emptyStation(), seeds: [{ id: 1, title, artist: 'X', cover: '', has_preview: false, duration: 0 }] }, ...more,
})
const seedsOf = (id: string) => useProfiles().all.value.find((p) => p.id === id)?.station.seeds.map((t) => t.title)

test('profils : enregistrés dans le compte, la version la plus récente gagne', async () => {
  server.profiles = { version: 3, profiles: [profileOf('jeu', 'Du compte', 100), profileOf('autre', 'Créé ailleurs', 100)], tired: [] }
  await openApp()
  await settle()
  expect(seedsOf('jeu')).toEqual(['Du compte'])
  expect(seedsOf('autre')).toEqual(['Créé ailleurs'])
  useProfiles().all.value.find((p) => p.id === 'jeu')!.station.seeds.push({ id: 2, title: 'D’ici', artist: 'Y', cover: '', has_preview: false, duration: 0 })
  await settle()
  expect(server.profiles.profiles.find((p) => p.id === 'jeu')!.station.seeds.map((t) => t.title)).toEqual(['Du compte', 'D’ici'])
  // Un autre appareil supprime « autre » et change « muscu » pendant qu'on change « jeu ».
  server.profiles = {
    version: 9, tired: [],
    profiles: [...server.profiles.profiles.filter((p) => p.id !== 'autre'), profileOf('autre', '', Date.now() + 5, { deleted: true }), profileOf('muscu', 'Ailleurs', Date.now())],
  }
  useProfiles().rename('jeu', 'Gaming')
  await settle()
  expect(server.profiles.profiles.find((p) => p.id === 'jeu')!.name).toBe('Gaming')
  expect(seedsOf('muscu')).toEqual(['Ailleurs'])
  expect(useProfiles().profiles.value.map((p) => p.id)).not.toContain('autre')
})

test('profils : deux changements au même instant partent tous les deux vers le compte', async () => {
  const clock = vi.spyOn(Date, 'now').mockReturnValue(Date.now())
  await openApp()
  await settle()
  for (const name of ['Gaming', 'Parties']) {
    useProfiles().rename('jeu', name)
    await settle()
    expect(server.profiles.profiles.find((p) => p.id === 'jeu')!.name).toBe(name)
  }
  clock.mockRestore()
})

test('profils servis avant la connexion : gardés à côté de ceux du compte, puis effacés à la déconnexion', async () => {
  useProfiles().all.value.find((p) => p.id === 'jeu')!.station = profileOf('jeu', 'D’ici', 1).station
  server.profiles = { version: 1, profiles: [profileOf('jeu', 'Du compte', 100, { name: 'Jeu' })], tired: [] }
  await openApp()
  await settle()
  expect(seedsOf('jeu')).toEqual(['Du compte'])
  expect(useProfiles().profiles.value.find((p) => p.name === 'Jeu (cet appareil)')?.station.seeds[0].title).toBe('D’ici')
  expect(server.profiles.profiles.length).toBe(2)
  await useAccount().signOut()
  expect(useProfiles().profiles.value.every((p) => !p.station.seeds.length)).toBe(true)
  expect(server.profiles.profiles.length).toBe(2)
})
