import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import App from './App.vue'
import { asCsv, asText } from './exports'
import example from './example.json'
import { navigate } from './route'
import { FakeAudio, FakeEventSource } from './testing'
import type { Match, Track } from './types'
import { useLibrary } from './useLibrary'
import { usePlayer } from './usePlayer'

const source = example.source as Track
const match = (id: number, over: Partial<Match> = {}) =>
  ({ ...(example.match as unknown as Match), id, title: `Titre ${id}`, artist: `Artiste ${id}`, ...over }) as Match
const suggestion = { id: 7, title: 'Teardrop', artist: 'Massive Attack', album: 'Mezzanine', cover: '', duration: 330 }

const respond = (status: number, body: object) => ({ ok: status < 400, status, json: async () => body })
let wrapper: ReturnType<typeof mount>

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  navigate({ name: 'home' })
  wrapper = mount(App, { attachTo: document.body, global: { stubs: { transitionGroup: false } } })
})
afterEach(() => {
  usePlayer().setChain(false)
  usePlayer().close()
  useLibrary().selection.value = []
  useLibrary().recents.value = []
  wrapper.unmount()
  vi.useRealTimers()
  vi.stubGlobal("fetch", undefined)
})

async function type(text: string, reply: object) {
  const fetcher = vi.fn().mockResolvedValue(reply)
  vi.stubGlobal('fetch', fetcher)
  await wrapper.find('.search-input').trigger('focus')
  ;(wrapper.find('.search-input').element as HTMLInputElement).focus()
  await wrapper.find('.search-input').setValue(text)
  vi.advanceTimersByTime(250)
  await flushPromises()
  return fetcher
}

async function openResults(tracks = [match(1), match(2), match(3)], finished = true) {
  navigate({ name: 'home' })
  await flushPromises()
  navigate({ name: 'results', ids: [source.id] })
  await flushPromises()
  const stream = FakeEventSource.last
  stream.send({ type: 'source', track: source })
  stream.send({ type: 'results', tracks })
  if (finished) {
    stream.send({ type: 'done', cached: false, stats: { candidates: 300, compared: tracks.length }, warnings: [] })
  }
  await flushPromises()
  return stream
}
const press = (key: string) =>
  (document.activeElement ?? document.body).dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }))
const titles = () => wrapper.findAll('.row .summary strong').map((e) => e.text())

test('chercher, choisir au clavier, lancer la comparaison', async () => {
  const fetcher = await type('teardrop', respond(200, { tracks: [suggestion, { ...suggestion, id: 8 }] }))
  expect(fetcher).toHaveBeenCalledTimes(1)
  expect(wrapper.findAll('[role=option]')).toHaveLength(2)
  await wrapper.find('.search-input').trigger('keydown', { key: 'ArrowDown' })
  await wrapper.find('.search-input').trigger('keydown', { key: 'Enter' })
  await flushPromises()
  expect(location.search).toBe('?titre=8')
  expect(FakeEventSource.last.url).toContain('track_id=8')
})

test('Entrée attend les suggestions de la saisie en cours', async () => {
  await type('adele', respond(200, { tracks: [{ ...suggestion, id: 111 }] }))
  const input = wrapper.find('.search-input')
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond(200, { tracks: [{ ...suggestion, id: 222 }] })))
  await input.setValue('daft punk one more time')
  await input.trigger('keydown', { key: 'Enter' })
  await flushPromises()
  expect(location.search).toBe('')
  vi.advanceTimersByTime(250)
  await flushPromises()
  expect(location.search).toBe('?titre=222')
})

test('quitter la recherche annule la validation en attente', async () => {
  await openResults()
  const input = wrapper.find('.search-input')
  ;(input.element as HTMLInputElement).focus()
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond(200, { tracks: [{ ...suggestion, id: 333 }] })))
  await input.setValue('stromae')
  await input.trigger('keydown', { key: 'Enter' })
  await input.trigger('blur')
  navigate({ name: 'selection' })
  vi.advanceTimersByTime(250)
  await flushPromises()
  expect(location.search).toBe('?page=selection')
})

test('connexion perdue en cours d’écoute : les résultats restent', async () => {
  const stream = await openResults([match(1), match(2)], false)
  stream.onerror?.()
  await flushPromises()
  expect(titles()).toHaveLength(2)
  expect(wrapper.find('[role=alert]').text()).toContain('incomplets')
})

test('aucune suggestion et serveur en erreur sont expliqués', async () => {
  await type('zzzz', respond(200, { tracks: [] }))
  expect(wrapper.find('.menu').text()).toContain('Aucun titre trouvé')
  await type('panne', respond(502, { detail: 'Deezer ne répond pas pour le moment.' }))
  expect(wrapper.find('.menu').text()).toContain('Deezer ne répond pas')
})

test('résultats provisoires pendant l’écoute, puis un seul reclassement', async () => {
  const stream = await openResults([match(1), match(2), match(3)], false)
  expect(titles()).toHaveLength(3)
  expect(document.title).toContain(source.title)
  const better = match(3)
  better.criteria = { ...better.criteria, texture: { score: 1, confidence: 1, text: 'Texture sonore quasi identique' } }
  stream.send({ type: 'progress', stage: 'audio', message: 'Écoute des extraits', done: 0, total: 3 })
  stream.send({ type: 'update', tracks: [better] })
  stream.send({ type: 'results', tracks: [better, match(1), match(2)] }) // liste finale du serveur
  await flushPromises()
  expect(titles()[0]).toBe('Titre 1') // classement stable pendant l'écoute
  expect(wrapper.find('.verdict').text()).toBe('Provisoire')
  stream.send({ type: 'done', cached: false, stats: { candidates: 300, compared: 3 }, warnings: [] })
  await flushPromises()
  expect(titles()[0]).toBe('Titre 3')
  expect(wrapper.find('.verdict').text()).not.toBe('Provisoire')
})

test('une panne propose de réessayer', async () => {
  navigate({ name: 'results', ids: [5] })
  await flushPromises()
  FakeEventSource.last.send({ type: 'failure', retry: true, message: 'Deezer ne répond pas.' })
  await flushPromises()
  expect(wrapper.find('[role=alert]').text()).toContain('Deezer ne répond pas.')
  await wrapper.find('.actions .button').trigger('click')
  expect(FakeEventSource.all).toHaveLength(2)
  FakeEventSource.last.send({ type: 'failure', retry: false, message: 'Ce titre n’existe pas.' })
  await flushPromises()
  expect(wrapper.findAll('.actions .button').map((b) => b.text())).toEqual(['Chercher un autre titre'])
  await wrapper.find('.actions .button').trigger('click')
  await flushPromises()
  expect(wrapper.find('.home').exists()).toBe(true)
})

test('la connexion perdue est signalée et le flux précédent fermé', async () => {
  navigate({ name: 'results', ids: [5] })
  await flushPromises()
  const first = FakeEventSource.last
  navigate({ name: 'results', ids: [6] })
  await flushPromises()
  expect(first.closed).toBe(true)
  FakeEventSource.last.onerror?.()
  await flushPromises()
  expect(wrapper.find('[role=alert]').text()).toContain('connexion au serveur')
})

test('un filtre sans résultat se retire en un clic', async () => {
  await openResults([match(1, { popularity: 0.95 })])
  await wrapper.find('.options select').setValue('gems')
  expect(wrapper.find('.results .message').text()).toContain('Aucun résultat ne passe tes filtres')
  await wrapper.find('.results .message .button').trigger('click')
  expect(titles()).toHaveLength(1)
})

test('sélection : ajout au clavier, mémoire, annulation, export', async () => {
  await openResults()
  press('j')
  press('s')
  await flushPromises()
  const { selection } = useLibrary()
  const first = titles()[0]
  expect(selection.value.map((t) => t.title)).toEqual([first])
  expect(JSON.parse(localStorage.getItem('music-finder:selection')!)).toHaveLength(1)
  press('s')
  await flushPromises()
  expect(selection.value).toHaveLength(0)
  await wrapper.find('.toast button').trigger('click')
  expect(selection.value).toHaveLength(1)
  navigate({ name: 'selection' })
  await flushPromises()
  expect(wrapper.find('.row.saved').text()).toContain(first)
})

test('exports : guillemets, virgules et formules neutralisées', () => {
  const track = { ...match(1), title: 'Un, "deux"', artist: '=HYPERLINK("x")', album: '+', bpm: 120.4 }
  expect(asText([track])).toBe('=HYPERLINK("x") - Un, "deux"')
  const [, row] = asCsv([track]).split('\r\n')
  expect(row).toContain(`"'=HYPERLINK(""x"")","Un, ""deux""",+,`)
  expect(row).toContain(',120,')
  expect(asCsv([{ ...track, artist: '=\n1+1' }])).toContain(`"'=\n1+1"`)
})

test('lecteur : comparaison au même instant, enchaînement et niveau égalisé', async () => {
  await openResults([match(1, { loudness: -6 }), match(2, { loudness: -20 })])
  const { state, setChain } = usePlayer()
  const audio = FakeAudio.last
  const order = titles().map((t) => Number(t.split(' ')[1]))
  press('p')
  await flushPromises()
  expect(state.track?.id).toBe(order[0])
  const loud = audio.volume
  audio.currentTime = 12
  audio.dispatchEvent(new Event('timeupdate'))
  press('c')
  await flushPromises()
  expect(state.track?.id).toBe(source.id)
  audio.dispatchEvent(new Event('loadedmetadata'))
  expect(audio.currentTime).toBe(12)
  setChain(true)
  audio.dispatchEvent(new Event('ended'))
  await flushPromises()
  expect(state.track?.id).toBe(order[1])
  expect(audio.volume).not.toBeCloseTo(loud)
  audio.dispatchEvent(new Event('ended'))
  await flushPromises()
  expect(state.playing).toBe(false)
})

test('lecteur : pas de position héritée, extrait court repris au début', async () => {
  await openResults()
  const { play } = usePlayer()
  const audio = FakeAudio.last
  play(match(1), { seconds: 20 })
  play(match(2))
  audio.currentTime = 0
  audio.dispatchEvent(new Event('loadedmetadata'))
  expect(audio.currentTime).toBe(0)
  audio.duration = 9.98
  play(match(3), { seconds: 12 })
  audio.dispatchEvent(new Event('loadedmetadata'))
  expect(audio.currentTime).toBe(0)
  play(match(1), { ratio: 0.5 })
  audio.dispatchEvent(new Event('loadedmetadata'))
  expect(audio.currentTime).toBeCloseTo(4.99)
  audio.duration = 30
  play(match(2), { seconds: 0.7 }) // comparaison dès la première seconde
  audio.dispatchEvent(new Event('loadedmetadata'))
  expect(audio.currentTime).toBeCloseTo(0.7)
})

test('raccourcis actifs après usage d’un curseur, inactifs dans la recherche', async () => {
  await openResults()
  const slider = wrapper.find('#weight-tempo').element as HTMLElement
  slider.focus()
  press('p')
  await flushPromises()
  expect(usePlayer().state.track).not.toBeNull()
  usePlayer().close()
  ;(wrapper.find('.search-input').element as HTMLElement).focus()
  press('p')
  expect(usePlayer().state.track).toBeNull()
})

test('la musique garde ses commandes sur les autres pages', async () => {
  await openResults()
  const { state, step, setChain } = usePlayer()
  const order = titles().map((t) => Number(t.split(' ')[1]))
  await wrapper.find('.row .cover-play').trigger('click')
  navigate({ name: 'about' })
  await flushPromises()
  press('p')
  await flushPromises()
  expect(state.playing).toBe(false)
  press('p')
  await flushPromises()
  expect(state.playing).toBe(true)
  expect(step(1)).toBe(true)
  expect(state.track?.id).toBe(order[1])
  setChain(true)
  FakeAudio.last.dispatchEvent(new Event('ended'))
  expect(state.track?.id).toBe(order[2])
})

test('retour en arrière : la liste retrouve son étendue', async () => {
  const many = Array.from({ length: 30 }, (_, i) => match(i + 1))
  await openResults(many)
  await wrapper.find('.more').trigger('click')
  expect(titles()).toHaveLength(30)
  Object.defineProperty(window, 'scrollY', { value: 900, configurable: true })
  navigate({ name: 'selection' })
  await flushPromises()
  history.pushState({}, '', `/?titre=${source.id}`)
  window.dispatchEvent(new PopStateEvent('popstate'))
  await flushPromises()
  const scrolls: number[] = []
  window.scrollTo = ((options: ScrollToOptions) => scrolls.push(options.top!)) as typeof window.scrollTo
  const stream = FakeEventSource.last
  stream.send({ type: 'source', track: source })
  stream.send({ type: 'results', tracks: many })
  await flushPromises()
  expect(titles()).toHaveLength(30)
  expect(scrolls).toEqual([900]) // dès l'affichage des lignes...
  stream.send({ type: 'done', cached: false, stats: { candidates: 99, compared: 30 }, warnings: [] })
  await flushPromises()
  expect(scrolls).toEqual([900]) // ... et plus jamais ensuite
  Object.defineProperty(window, 'scrollY', { value: 0, configurable: true })
})

test('recherches récentes à l’accueil, effaçables', async () => {
  await openResults()
  navigate({ name: 'home' })
  await flushPromises()
  expect(wrapper.find('.recents').text()).toContain(source.title)
  await wrapper.find('.recents .text-button').trigger('click')
  expect(wrapper.find('.recents').exists()).toBe(false)
})

test('le premier résultat s’ouvre seul, sauf si l’on a commencé à écouter', async () => {
  await openResults()
  expect(wrapper.findAll('.detail')).toHaveLength(1)
  const stream = await openResults([match(1), match(2)], false)
  await wrapper.find('.row .cover-play').trigger('click')
  stream.send({ type: 'done', cached: false, stats: { candidates: 9, compared: 2 }, warnings: [] })
  await flushPromises()
  expect(wrapper.find('.detail').exists()).toBe(false)
})

test('filtres actifs signalés et retirables même avec des résultats', async () => {
  await openResults([match(1, { popularity: 0.1 }), match(2, { popularity: 0.9 })])
  await wrapper.find('.options select').setValue('gems')
  expect(wrapper.find('.filtered').text()).toContain('1 titre passe tes filtres')
  expect(wrapper.find('.tuning .count').text()).toBe('1 filtre')
  await wrapper.find('.filtered button').trigger('click')
  expect(titles()).toHaveLength(2)
})

test('tous les critères à zéro : un message remplace la liste', async () => {
  await openResults()
  for (const c of ['tempo', 'harmony', 'mood', 'texture', 'culture']) await wrapper.find(`#weight-${c}`).setValue('0')
  expect(wrapper.find('.results .message').text()).toContain('Tous les critères sont à zéro')
  await wrapper.find('.results .message .button').trigger('click')
  expect(titles()).toHaveLength(3)
})

test('adresse inconnue : page dédiée', async () => {
  history.pushState({}, '', '/?titre=abc')
  window.dispatchEvent(new PopStateEvent('popstate'))
  await flushPromises()
  expect(wrapper.find('h1').text()).toBe('Page introuvable')
})

test('données locales abîmées : l’application démarre quand même', async () => {
  localStorage.setItem('music-finder:reglages', '{"weights":{"tempo":"x","mood":999},"perArtist":77}')
  await openResults()
  expect(titles()).toHaveLength(3)
  expect((wrapper.find('#weight-mood').element as HTMLInputElement).value).toBe('5')
})

test('plusieurs titres de départ : ajout, adresse et retrait', async () => {
  await openResults()
  await wrapper.findAll('.source-actions .text-button').at(-1)!.trigger('click')
  const input = wrapper.find('.add-source .search-input')
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond(200, { tracks: [suggestion] })))
  await input.setValue('teardrop')
  vi.advanceTimersByTime(250)
  await flushPromises()
  await input.trigger('keydown', { key: 'Enter' })
  await flushPromises()
  expect(location.search).toBe(`?titre=${source.id},7`)
  expect(FakeEventSource.last.url).toContain(`track_id=${source.id}&track_id=7`)
  const other = { ...source, id: 7, title: 'Teardrop' }
  FakeEventSource.last.send({ type: 'source', track: source, tracks: [source, other] })
  await flushPromises()
  expect(document.title).toContain('Last Nite + Teardrop')
  await wrapper.find('.others .icon').trigger('click')
  await flushPromises()
  expect(location.search).toBe(`?titre=${source.id}`)
})

test('chercher plus loin : la liste reste et s’allonge', async () => {
  await openResults([match(1), match(2)], false)
  FakeEventSource.last.send({ type: 'done', cached: false, stats: { candidates: 99, compared: 2, more: true }, warnings: [] })
  await flushPromises()
  await wrapper.find('.deeper .button').trigger('click')
  expect(FakeEventSource.last.url).toContain('depth=2')
  expect(titles()).toHaveLength(2)
  FakeEventSource.last.send({ type: 'results', tracks: [match(2), match(3), match(4)] })
  await flushPromises()
  expect(titles()).toHaveLength(2)
  FakeEventSource.last.send({ type: 'done', cached: false, stats: { candidates: 99, compared: 3, more: false }, warnings: [] })
  await flushPromises()
  expect(titles().sort()).toEqual(['Titre 1', 'Titre 2', 'Titre 3', 'Titre 4'])
  expect(wrapper.find('.deeper').exists()).toBe(false)
})

test('premiers titres sans mesure : pas de faux score', async () => {
  navigate({ name: 'results', ids: [source.id] })
  await flushPromises()
  FakeEventSource.last.send({ type: 'source', track: source })
  FakeEventSource.last.send({ type: 'results', tracks: [match(1)], unmeasured: true })
  await flushPromises()
  expect(wrapper.find('.row .number').text()).toBe('…')
  expect(wrapper.find('.verdict').text()).toBe('À mesurer')
  FakeEventSource.last.send({ type: 'results', tracks: [match(1)] })
  await flushPromises()
  expect(wrapper.find('.row .number').text()).toMatch(/^\d+$/)
})

test('article de l’artiste : texte complet, sans interpréter de balises', async () => {
  const article = {
    title: 'Groupe', lang: 'fr', url: 'https://fr.wikipedia.org/wiki/Groupe',
    sections: [
      { title: '', level: 1, paragraphs: ['Intro <img src=x onerror=alert(1)>'] },
      { title: 'Histoire', level: 2, paragraphs: ['Un.', 'Deux.'] },
      { title: 'Style', level: 2, paragraphs: ['Trois.'] },
    ],
  }
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond(200, article)))
  navigate({ name: 'artist', id: 5 })
  await flushPromises()
  expect(wrapper.findAll('.reading .text p')).toHaveLength(4)
  expect(wrapper.find('.reading .text img').exists()).toBe(false)
  expect(wrapper.findAll('.reading nav li')).toHaveLength(2)
  expect(wrapper.text()).toContain('CC BY-SA 4.0')
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond(404, { detail: 'Wikipédia n’a pas encore d’article sur cet artiste.' })))
  navigate({ name: 'artist', id: 6 })
  await flushPromises()
  expect(wrapper.find('[role=alert]').text()).toContain('pas encore d’article')
})

test('l’ancien réglage par défaut laisse la place au nouveau, un choix personnel reste', async () => {
  const read = () => Number((wrapper.find('#weight-texture').element as HTMLInputElement).value)
  localStorage.setItem('music-finder:reglages', '{"weights":{"tempo":20,"harmony":15,"mood":25,"texture":25,"culture":15}}')
  await openResults()
  expect(read()).toBe(10)
  localStorage.setItem('music-finder:reglages', '{"weights":{"tempo":10,"harmony":5,"mood":15,"texture":40,"culture":30}}')
  await openResults()
  expect(read()).toBe(10)
  localStorage.setItem('music-finder:reglages', '{"weights":{"tempo":20,"harmony":15,"mood":25,"texture":30,"culture":15}}')
  await openResults()
  expect(read()).toBe(30)
})

test('sans écoute des extraits : ni réglage ni ligne de texture', async () => {
  navigate({ name: 'results', ids: [source.id] })
  await flushPromises()
  const silentTexture = { ...match(1).criteria, texture: { score: 0, confidence: 0, text: 'Texture sonore non analysée' } }
  const link = 'https://www.youtube.com/watch?v=abcdefghijk'
  FakeEventSource.last.send({ type: 'source', track: { ...source, waveform: null }, listening: false })
  FakeEventSource.last.send({ type: 'results', tracks: [match(1, { criteria: silentTexture, waveform: null, analysed: false, link })] })
  FakeEventSource.last.send({ type: 'done', cached: false, stats: { candidates: 30, compared: 1, analysed: 0 }, warnings: [] })
  await flushPromises()
  expect(wrapper.find('#weight-texture').exists()).toBe(false)
  expect(wrapper.find('.presets').text()).not.toContain('Texture')
  expect(wrapper.find('.duel').exists()).toBe(false)
  expect(wrapper.find('.criteria').text()).not.toContain('Texture')
  expect(wrapper.find('.detail').text()).toContain('Absent de Deezer (ouvre YouTube)')
})

test('plusieurs titres de départ : lien avec chacun, détail face à un seul', async () => {
  const other = { ...source, id: 7, title: 'Teardrop' }
  const near = match(1).criteria
  const far = Object.fromEntries(
    Object.entries(near).map(([name, c]) => [name, { ...c, score: 0.1, confidence: 1, text: `Loin ${name}` }]),
  ) as Match['criteria']
  navigate({ name: 'results', ids: [source.id, 7] })
  await flushPromises()
  FakeEventSource.last.send({ type: 'source', track: source, tracks: [source, other] })
  FakeEventSource.last.send({ type: 'results', tracks: [match(1, { criteria: far, versus: [near, far] })] })
  FakeEventSource.last.send({ type: 'done', cached: false, stats: { candidates: 9, compared: 1 }, warnings: [] })
  await flushPromises()
  expect(wrapper.find('.heading h2').text()).toBe('Entre Last Nite et Teardrop')
  expect(wrapper.find('.reason').text()).toMatch(/Last Nite : (très )?proche/)
  expect(wrapper.find('.reason').text()).toContain('Teardrop : éloigné')
  expect(wrapper.find('.results').text()).toContain('peu en commun')
  expect(wrapper.find('.criteria').text()).not.toContain('Loin')
  await wrapper.findAll('.against button')[1].trigger('click')
  expect(wrapper.find('.criteria').text()).toContain('Loin tempo')
})

test('serveur sans radios : son réglage équilibré remplace celui par défaut, pas un choix personnel', async () => {
  const weights = { tempo: 10, harmony: 5, mood: 15, texture: 40, culture: 30 }
  const read = () => Number((wrapper.find('#weight-texture').element as HTMLInputElement).value)
  const open = async () => {
    navigate({ name: 'home' })
    await flushPromises()
    navigate({ name: 'results', ids: [source.id] })
    await flushPromises()
    FakeEventSource.last.send({ type: 'source', track: source, tracks: [source], listening: true, weights })
    await flushPromises()
  }
  await open()
  expect(read()).toBe(40)
  expect(wrapper.find('.presets [aria-pressed="true"]').text()).toBe('Par défaut')
  localStorage.setItem('music-finder:reglages', '{"weights":{"tempo":0,"harmony":0,"mood":50,"texture":10,"culture":40}}')
  await open()
  expect(read()).toBe(10)
})
