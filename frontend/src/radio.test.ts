import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Driver, Listener } from './full/driver'
import { navigate } from './route'

const fake = vi.hoisted(() => ({ opened: [] as string[], listener: null as unknown }))
vi.mock('./full/youtube', () => ({
  youtube: async (_: HTMLElement, listener: unknown) => {
    fake.listener = listener
    return { open: (id: string) => void fake.opened.push(id), play() {}, pause() {}, destroy() {} } satisfies Driver
  },
}))
const { default: App } = await import('./App.vue')
const { useFull } = await import('./useFull')
const { useRadio } = await import('./useRadio')
const { useProfiles } = await import('./useProfiles')

interface Sent {
  judged: { title: string; verdict: string }[]
  played: { title: string }[]
  avoid: { title: string }[]
  known: { title: string }[]
  discovery: string
  fresh: boolean
}
const player = () => fake.listener as Listener
const video = (n: number) => `video${String(n).padStart(6, '0')}`
const seed = { id: 9, title: 'Départ', artist: 'Source', video: 'video000009' }
let wrapper: ReturnType<typeof mount>
let asked: Sent[]
let batch: number // chaque réponse apporte des titres neufs
let status: number
let held: Promise<void> | null // réponse retenue
let from: number | null // premier titre de la prochaine réponse

beforeEach(async () => {
  asked = []
  batch = status = 0
  held = from = null
  fake.opened.length = 0
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const reply = (code: number, body: object) => ({ ok: code < 400, status: code, json: async () => body })
    if (url.startsWith('/api/full/')) return reply(200, { youtube: [], spotify: null, deezer: 5 })
    if (url === '/api/playlist') {
      if (!String(init?.body).includes('Artiste')) return reply(404, { detail: 'Aucun titre reconnu.' })
      const tracks = [1, 2, 3].map((id) => ({ id, title: `Liste ${id}`, artist: 'L', cover: '', duration: 180, has_preview: true, video: null, asked: '' }))
      return reply(200, { name: 'Ma liste', tracks, missing: ['ligne étrange'], left: 0 })
    }
    if (url !== '/api/radio') return reply(200, url === '/api/me' ? { available: false, user: null } : {})
    asked.push(JSON.parse(String(init?.body)))
    if (status) return reply(status, { detail: 'YouTube Music ne répond pas.' })
    batch++
    const first = from ?? batch * 100
    await held
    return reply(200, {
      tracks: Array.from({ length: 6 }, (_, n) => {
        const id = first + n
        return { id, title: `Titre ${id}`, artist: `Artiste ${id}`, cover: '', duration: 200, has_preview: true, video: video(id), near: 'Départ', discovery: n === 3 }
      }),
    })
  })
  navigate({ name: 'radio' })
  wrapper = mount(App, { attachTo: document.body })
  useFull().accepted.value = ['youtube']
  await flushPromises()
})
afterEach(() => {
  useFull().withdraw()
  useRadio().stop()
  useProfiles().clear()
  useProfiles().chosen.value = 'quotidien'
  wrapper.unmount()
})
const begin = async () => {
  await useRadio().begin([seed])
  await flushPromises()
  player().playing(true)
  await flushPromises()
  expect(playing()).toBe(9) // le titre de départ d'abord
  player().ended()
  await flushPromises()
  player().playing(true)
  await flushPromises()
  fake.opened.length = 0
}
const button = (text: string) => wrapper.findAll('.onair button, .full button').find((b) => b.text().includes(text))!
const playing = () => useFull().state.track?.id

test('part d’un titre, et l’avis change la suite sans couper le titre en cours', async () => {
  await begin()
  expect(asked[0].judged).toMatchObject([{ title: 'Départ', verdict: 'depart' }])
  expect(playing()).toBe(100)
  await button('J’adore').trigger('click')
  await flushPromises()
  expect(playing()).toBe(100)
  expect(fake.opened).toEqual([]) // jamais rouvert
  expect(asked.at(-1)!.judged.at(-1)).toMatchObject({ title: 'Titre 100', verdict: 'adore' })
  expect(asked.at(-1)!.played.map((t) => t.title)).toContain('Titre 100')
  expect(useFull().state.queue.map((t) => t.id)).toEqual([9, 100, 200, 201, 202, 203, 204, 205])
  expect(button('J’adore').attributes('aria-pressed')).toBe('true')
})

test('les titres de départ passent d’abord, dans l’ordre, sans compter comme avis', async () => {
  const two = { id: 10, title: 'Deuxième', artist: 'Source', video: video(10) }
  await useRadio().begin([seed, two])
  await flushPromises()
  expect(useFull().state.queue.map((t) => t.id)).toEqual([9, 10, 100, 101, 102, 103, 104, 105])
  expect(wrapper.find('.onair').text()).toContain('Titre de départ')
  player().playing(true)
  await button('J’adore').trigger('click') // la suite est recalculée : le second départ reste devant
  await flushPromises()
  expect(useFull().state.queue.slice(0, 3).map((t) => t.id)).toEqual([9, 10, 200])
  player().ended()
  await flushPromises()
  expect(playing()).toBe(10)
  player().playing(true)
  await button('Passer').trigger('click')
  await flushPromises()
  expect(playing()).toBe(200)
  expect(useRadio().station.value.opinions.map((o) => [o.track.id, o.verdict])).toEqual([[9, 'adore']])
  // Ajouté en cours de route : c'est le prochain. Reprendre ne rejoue pas les premiers.
  useRadio().addSeeds([{ id: 11, title: 'Troisième', artist: 'Source', video: video(11) }])
  expect(useFull().next.value?.id).toBe(11)
  await flushPromises()
  expect(useFull().next.value?.id).toBe(11)
  useFull().step(1)
  await flushPromises()
  useRadio().stop()
  await useRadio().start()
  await flushPromises()
  expect([9, 10, 11]).not.toContain(playing())
})

test('aller aux nouveautés : les titres de départ sont laissés, sans avis', async () => {
  await useRadio().begin([seed, { id: 10, title: 'Deuxième', artist: 'Source', video: video(10) }])
  await flushPromises()
  player().playing(true)
  await button('Aller aux nouveautés').trigger('click')
  await flushPromises()
  expect(playing()).toBe(100)
  expect(useRadio().coming.value.map((t) => t.id)).not.toContain(10)
  expect(useRadio().station.value.opinions).toEqual([])
  useRadio().stop()
  await useRadio().start()
  await flushPromises()
  expect(playing()).toBeGreaterThanOrEqual(100)
})

test('aller aux nouveautés avant que la suite arrive : elle part dès qu’elle est là', async () => {
  let release = () => {}
  held = new Promise((done) => (release = done))
  void useRadio().begin([seed])
  await flushPromises()
  player().playing(true)
  await button('Aller aux nouveautés').trigger('click')
  await flushPromises()
  release()
  held = null
  await flushPromises()
  expect(playing()).toBe(100)
  expect(asked.length).toBe(1)
})

test('réglage : les titres de départ guident la suite sans être joués', async () => {
  useRadio().set({ straight: true })
  await useRadio().begin([seed])
  await flushPromises()
  expect(playing()).toBe(100)
  expect(asked[0].judged).toMatchObject([{ title: 'Départ', verdict: 'depart' }])
})

test('titre de départ sans vidéo entière : la suite prend le relais', async () => {
  await useRadio().begin([{ id: 19, title: 'Introuvable', artist: 'Source' }])
  await flushPromises()
  expect(playing()).toBe(100)
})

test('titre de départ écarté : il ne guide plus la suite', async () => {
  await useRadio().begin([seed, { id: 10, title: 'Deuxième', artist: 'Source', video: video(10) }])
  await flushPromises()
  player().playing(true)
  await button('Pas pour moi').trigger('click')
  await flushPromises()
  expect(asked.at(-1)!.judged.map((o) => [o.title, o.verdict])).toEqual([['Deuxième', 'depart'], ['Départ', 'pas']])
  expect(playing()).toBe(10)
})

test('passer vite : un titre passé pendant la demande ne revient pas, et l’attente n’est pas rallongée', async () => {
  await begin()
  let release = () => {}
  held = new Promise((done) => (release = done))
  from = 104
  const passer = async () => {
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'n', code: 'KeyN', bubbles: true }))
    await flushPromises()
  }
  for (let i = 0; i < 5; i++) await passer() // 105 est le dernier : la suite, demandée à 103, n'est pas là
  expect(playing()).toBe(105)
  await passer()
  const sent = asked.length
  await passer()
  await passer()
  expect(asked.length, 'une demande en cours suffit').toBe(sent)
  held = null
  release()
  await flushPromises()
  expect(playing()).toBe(106)
  const { queue } = useFull().state
  expect(queue.slice(queue.findIndex((t) => t.id === 106)).map((t) => t.id)).toEqual([106, 107, 108, 109])
})

test('« Pas pour moi » passe au suivant, sans le compter comme passé, et s’annule', async () => {
  await begin()
  await button('Pas pour moi').trigger('click')
  await flushPromises()
  expect(playing()).toBe(101)
  expect(useRadio().station.value.opinions).toMatchObject([{ track: { id: 100 }, verdict: 'pas' }])
  await wrapper.find('.toast button').trigger('click')
  await flushPromises()
  expect(useRadio().station.value.opinions).toEqual([])
})

test('passer et finir comptent un peu, un avis donné reste', async () => {
  await begin()
  await button('Passer').trigger('click')
  await flushPromises()
  player().playing(true)
  await button('J’aime').trigger('click')
  await flushPromises()
  player().ended()
  await flushPromises()
  const { opinions } = useRadio().station.value
  expect(opinions.map((o) => [o.track.id, o.verdict])).toEqual([[100, 'passe'], [101, 'aime']])
  player().playing(true)
  player().ended()
  await flushPromises()
  expect(useRadio().station.value.opinions.at(-1)!.verdict).toBe('fini')
})

test('trop entendue : retirée quelques semaines, sans avis sur son style', async () => {
  await begin()
  await button('Trop entendue').trigger('click')
  await flushPromises()
  expect(playing()).toBe(101)
  expect(useRadio().station.value.opinions).toEqual([])
  expect(asked.at(-1)!.avoid).toMatchObject([{ title: 'Titre 100' }])
  expect(wrapper.text()).toContain('De retour le')
})

test('la suite est redemandée avant d’en manquer, et l’écoute repart après une panne', async () => {
  await begin()
  for (let n = 0; n < 3; n++) {
    player().playing(true)
    player().ended()
    await flushPromises()
  }
  expect(asked.length).toBe(2)
  expect(useRadio().coming.value.length).toBe(6)
  status = 502
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  for (let n = 0; n < 7; n++) {
    player().playing(true)
    player().ended()
    await flushPromises()
  }
  await vi.advanceTimersByTimeAsync(3000)
  await flushPromises()
  vi.useRealTimers()
  expect(wrapper.find('.notice').text()).toContain('YouTube Music ne répond pas')
  const stuck = playing()
  status = 0
  await wrapper.find('.notice button').trigger('click')
  await flushPromises()
  expect(playing()).not.toBe(stuck)
})

test('une panne passagère : la suite est redemandée sans rien dire', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  status = 502
  const started = useRadio().begin([seed])
  await flushPromises()
  expect(asked.length).toBe(1)
  status = 0
  await vi.advanceTimersByTimeAsync(3000)
  await started
  await flushPromises()
  vi.useRealTimers()
  expect(asked.length).toBe(2)
  expect(wrapper.find('.notice').exists()).toBe(false)
  expect(useRadio().coming.value.length).toBeGreaterThan(0)
})

test('autre chose lancé : le mode infini s’arrête, puis reprend là où il en était', async () => {
  await begin()
  void useFull().listen({ id: 5, title: 'Ailleurs', artist: 'X', cover: '', has_preview: false, loudness: null, waveform: null })
  await flushPromises()
  expect(useRadio().state.on).toBe(false)
  expect(wrapper.find('.onair').exists()).toBe(false)
  await wrapper.findAll('button').find((b) => b.text() === 'Lancer')!.trigger('click')
  await flushPromises()
  expect(asked.at(-1)!.played.map((t) => t.title)).toEqual(['Départ', 'Titre 100'])
})

test('réglage de découverte, et ses titres signalés', async () => {
  await begin()
  expect(asked[0]).toMatchObject({ discovery: 'equilibre', fresh: false, known: [] })
  expect(wrapper.findAll('ol.songs .further').length).toBe(1)
  await wrapper.findAll('.options button').find((b) => b.text() === 'Découverte')!.trigger('click')
  await wrapper.find<HTMLInputElement>('.options input').setValue(true)
  await flushPromises()
  expect(asked.at(-1)).toMatchObject({ discovery: 'decouverte', fresh: true })
  expect(asked.at(-1)!.known.map((t) => t.title)).toContain('Titre 100')
  for (let n = 0; n < 12 && !useRadio().current.value?.discovery; n++) {
    useFull().step(1)
    await flushPromises()
  }
  expect(wrapper.find('.onair .further').exists()).toBe(true)
  useFull().step(1)
  expect(useRadio().station.value.opinions.at(-1)).toMatchObject({ verdict: 'passe', track: { discovery: true } })
})

test('réglage slowed envoyé avec la demande', async () => {
  await begin()
  expect(asked[0]).toMatchObject({ slowed: 'pareil' })
  await wrapper.findAll('.options button').find((b) => b.text() === 'Non')!.trigger('click')
  await flushPromises()
  expect(asked.at(-1)).toMatchObject({ slowed: 'non' })
  expect(JSON.parse(localStorage.getItem('music-finder:profils')!)[0].station.settings.slowed).toBe('non')
})

const tab = (name: string) => wrapper.findAll('.profiles button').find((b) => b.text() === name)!

test('chaque profil garde ses titres, ses avis et ses réglages', async () => {
  await begin()
  await button('J’adore').trigger('click')
  await tab('Muscu').trigger('click')
  await flushPromises()
  expect(useRadio().state.on).toBe(false) // rien à jouer dans ce profil
  expect(useRadio().station.value).toMatchObject({ seeds: [], opinions: [], settings: { intensity: 'fond' } })
  await useRadio().begin([{ id: 10, title: 'Fonte', artist: 'Salle' }])
  await flushPromises()
  expect(asked.at(-1)).toMatchObject({ intensity: 'fond', judged: [{ title: 'Fonte' }] })
  // Depuis le lecteur : l'écoute continue avec l'autre profil, et ses avis.
  await wrapper.find('.full .field select').setValue('quotidien')
  await flushPromises()
  expect(asked.at(-1)!.judged.map((o) => o.verdict)).toEqual(['depart', 'adore'])
  expect(useRadio().state.on).toBe(true)
})

test('sans profil : les avis guident l’écoute, et rien n’est enregistré', async () => {
  const before = JSON.stringify(useProfiles().all.value)
  const heard = localStorage.getItem('music-finder:entendus')
  await useRadio().listenFree([seed])
  await flushPromises()
  await button('J’adore').trigger('click')
  await flushPromises()
  expect(asked.at(-1)!.judged.map((o) => o.verdict)).toEqual(['depart', 'adore'])
  expect(tab('Sans profil').attributes('aria-pressed')).toBe('true')
  expect(JSON.stringify(useProfiles().all.value), 'aucun profil ne bouge').toBe(before)
  expect(localStorage.getItem('music-finder:entendus')).toBe(heard)
  expect(Object.values(useProfiles().shelf().profiles).map((p) => p.id)).not.toContain('libre')
  // Relancer repart des titres choisis, sans les avis d'avant.
  useRadio().stop()
  await useRadio().start()
  await flushPromises()
  expect(playing()).toBe(9)
  expect(asked.at(-1)!.judged.map((o) => o.verdict)).toEqual(['depart'])
})

test('ajouter le titre écouté à un profil, sans toucher à l’écoute', async () => {
  await useRadio().listenFree([seed])
  await flushPromises()
  const requests = asked.length
  const seeds = (id: string) => useProfiles().all.value.find((p) => p.id === id)!.station.seeds.map((t) => t.id)
  const menu = wrapper.find('.full .adding select')
  await menu.setValue('muscu')
  expect(seeds('muscu')).toEqual([9])
  expect(useProfiles().unsaved.value).toBe(true)
  expect([playing(), asked.length]).toEqual([9, requests])
  expect(menu.find('option[value=muscu]').attributes('disabled')).toBeDefined()
  await wrapper.find('.toast button').trigger('click')
  expect(seeds('muscu')).toEqual([])
  await menu.setValue('nouveau')
  expect(useProfiles().profiles.value.at(-1)).toMatchObject({ name: 'Départ', station: { seeds: [{ id: 9 }] } })
})

test('ajouter au profil écouté : le titre y passe ensuite', async () => {
  await begin()
  useRadio().addTo('quotidien', [{ id: 50, title: 'En plus', artist: 'Z' }])
  await flushPromises()
  expect(useFull().next.value?.id).toBe(50)
  await wrapper.find('.toast button').trigger('click')
  await flushPromises()
  expect(useRadio().station.value.seeds.map((t) => t.id)).toEqual([9])
  expect(useFull().next.value?.id).not.toBe(50)
})

test('créer, renommer, supprimer un profil', async () => {
  await tab('Nouveau profil').trigger('click')
  await wrapper.find('.profiles input').setValue('Révisions')
  await wrapper.find('.profiles form').trigger('submit')
  expect(tab('Révisions').attributes('aria-pressed')).toBe('true')
  await wrapper.findAll('.profiles .tools button').at(-1)!.trigger('click')
  expect(tab('Révisions')).toBeUndefined()
  await wrapper.find('.toast button').trigger('click')
  expect(tab('Révisions').attributes('aria-pressed')).toBe('true')
})

test('partir d’une playlist : titres montrés, faux retirés, puis lancés', async () => {
  const form = wrapper.find('.import form')
  await form.find('textarea').setValue('n’importe quoi')
  await form.trigger('submit')
  await flushPromises()
  expect(wrapper.find('.import .error').text()).toBe('Aucun titre reconnu.')
  await form.find('textarea').setValue('Artiste - Liste 1')
  await form.trigger('submit')
  await flushPromises()
  expect(wrapper.find('.import').text()).toContain('3 titres reconnus dans « Ma liste »')
  expect(wrapper.find('.import').text()).toContain('ligne étrange')
  await wrapper.find('.import [aria-label="Retirer Liste 2"]').trigger('click')
  await wrapper.find('.import .primary').trigger('click')
  await flushPromises()
  expect(asked.at(-1)!.judged.map((o) => o.title)).toEqual(['Liste 1', 'Liste 3'])
  expect(useRadio().state.on).toBe(true)
})

test('avis au clavier, d’après la place des touches', async () => {
  await begin()
  document.body.dispatchEvent(new KeyboardEvent('keydown', { key: '&', code: 'Digit1', bubbles: true }))
  expect(useRadio().verdict.value).toBe('adore')
  document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'n', code: 'KeyN', bubbles: true }))
  await flushPromises()
  expect(playing()).not.toBe(100)
})
