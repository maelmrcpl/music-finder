import { flushPromises } from '@vue/test-utils'
import { beforeEach, expect, test, vi } from 'vitest'
import type { Listener } from './full/driver'
import type { Playable } from './types'

/** Vie des lecteurs officiels quand les réponses arrivent en retard, dans le désordre, ou jamais. */
const fake = vi.hoisted(() => {
  const calls: string[] = []
  const listeners: Record<string, unknown> = {}
  const gates: Record<string, Promise<void>> = {}
  const create = (name: string) =>
    vi.fn(async (box: HTMLElement, listener: unknown) => {
      calls.push(`${name}:create`)
      listeners[name] = listener
      if (gates[name]) await gates[name]
      box.append(document.createElement('iframe'))
      return {
        open: (id: string, at: number) => void calls.push(`${name}:open:${id}:${at}`),
        play: () => void calls.push(`${name}:play`),
        pause: () => void calls.push(`${name}:pause`),
        destroy: () => {
          calls.push(`${name}:destroy`)
          box.replaceChildren()
        },
      }
    })
  return { calls, listeners, gates, youtube: create('youtube'), spotify: create('spotify'), deezer: create('deezer') }
})
vi.mock('./full/youtube', () => ({ youtube: fake.youtube }))
vi.mock('./full/spotify', () => ({ spotify: fake.spotify }))
vi.mock('./full/deezer', () => ({ deezer: fake.deezer }))
const { useFull } = await import('./useFull')
const { usePlayer } = await import('./usePlayer')

const full = useFull()
const heard = (name: string) => fake.listeners[name] as Listener
const track = (id: number): Playable => ({ id, title: `T${id}`, artist: 'A', cover: '', has_preview: true, waveform: null, loudness: null })
const SPOTIFY = 's'.repeat(22)
let sources: Record<number, object>
let delays: Record<number, Promise<void>>
let stage: HTMLElement
let id = 0
let groups: number[][] = []
let broken = false // correspondance Spotify en panne
const add = (youtube: string[], spotify: string | null = null) => {
  sources[++id] = { youtube, spotify, deezer: id }
  return track(id)
}
const gate = () => {
  let open!: () => void
  return { closed: new Promise<void>((resolve) => (open = resolve)), open: () => open() }
}

beforeEach(() => {
  vi.useRealTimers()
  full.withdraw()
  usePlayer().close()
  full.history.value = []
  full.onlyWhole.value = false
  fake.calls.length = 0
  for (const key in fake.gates) delete fake.gates[key]
  sources = {}
  delays = {}
  groups = []
  broken = false
  vi.stubGlobal('fetch', async (url: string) => {
    if (url.startsWith('/api/videos')) {
      const ids = [...new URLSearchParams(url.split('?')[1]).values()].map(Number)
      groups.push(ids)
      return { ok: true, status: 200, json: async () => Object.fromEntries(ids.map((i) => [i, (sources[i] as { youtube: string[] })?.youtube ?? []])) }
    }
    if (url.startsWith('/api/services')) {
      const ids = [...new URLSearchParams(url.split('?')[1]).values()].map(Number)
      const found = (i: number) => ({ spotify: broken ? null : ((sources[i] as { spotify: string | null })?.spotify ?? null), deezer: i, identified: !broken })
      return { ok: true, status: 200, json: async () => Object.fromEntries(ids.map((i) => [i, found(i)])) }
    }
    const wanted = Number(url.split('/').at(-1))
    await delays[wanted]
    const found = sources[wanted]
    return { ok: !!found, status: found ? 200 : 502, json: async () => found ?? { detail: 'panne' } }
  })
  full.accepted.value = ['youtube', 'spotify', 'deezer']
  stage = document.createElement('div')
  full.attach(stage)
})

test('titre choisi pendant la création du lecteur : c’est lui qui joue', async () => {
  const [a, b] = [add(['aaaaaaaaaaa']), add(['bbbbbbbbbbb'])]
  const door = gate()
  fake.gates.youtube = door.closed
  void full.listen(a, [a, b])
  await flushPromises()
  void full.listen(b, [a, b])
  await flushPromises()
  door.open()
  await flushPromises()
  expect(fake.calls.filter((c) => c.includes(':open:'))).toEqual(['youtube:open:bbbbbbbbbbb:0'])
})

test('service changé pendant la création : le lecteur choisi reste en place', async () => {
  const a = add(['aaaaaaaaaaa'])
  const door = gate()
  fake.gates.youtube = door.closed
  void full.listen(a)
  await flushPromises()
  full.choose('deezer')
  await flushPromises()
  expect(stage.querySelectorAll('iframe')).toHaveLength(1)
  door.open()
  await flushPromises()
  expect(fake.calls).toContain('youtube:destroy')
  expect(stage.querySelectorAll('iframe')).toHaveLength(1)
  expect(full.state.service).toBe('deezer')
})

test('service muet : un autre prend le relais, et le dit', async () => {
  vi.useFakeTimers()
  const a = add(['aaaaaaaaaaa'], SPOTIFY)
  fake.gates.youtube = new Promise(() => undefined)
  void full.listen(a)
  await vi.advanceTimersByTimeAsync(16_000)
  expect(fake.calls).toContain(`spotify:open:${SPOTIFY}:0`)
  expect(full.state.message).toContain('voici Spotify') // déjà accepté : le message reste
  await vi.advanceTimersByTimeAsync(16_000) // Spotify ne dit rien non plus
  expect(full.state.service).toBe('deezer')
})

test('plié, ou extrait lancé, pendant la recherche : le titre entier attend', async () => {
  const [a, b] = [add(['aaaaaaaaaaa']), add(['bbbbbbbbbbb'])]
  const first = gate()
  delays[a.id] = first.closed
  void full.listen(a)
  await flushPromises()
  full.fold()
  first.open()
  await flushPromises()
  expect(full.state.folded).toBe(true)
  expect(fake.calls.some((c) => c.includes(':open:'))).toBe(false)
  full.unfold()
  await flushPromises()
  expect(fake.calls).toContain('youtube:open:aaaaaaaaaaa:0')

  const second = gate()
  delays[b.id] = second.closed
  void full.listen(b)
  await flushPromises()
  usePlayer().play(track(999))
  await flushPromises()
  second.open()
  await flushPromises()
  expect(full.state.folded).toBe(true)
  expect(usePlayer().state.playing).toBe(true)
})

test('un lecteur masqué qui se met à jouer est arrêté', async () => {
  const [a, lost] = [add(['aaaaaaaaaaa']), track(++id)]
  await full.listen(a, [a, lost])
  await flushPromises()
  await full.listen(lost, [a, lost]) // introuvable : message d'erreur à l'écran
  fake.calls.length = 0
  heard('youtube').playing(true)
  expect(fake.calls).toEqual(['youtube:pause'])
  expect(full.state.playing).toBe(false)
})

test('nouvelles tardives du titre quitté : ni position héritée, ni titre sauté', async () => {
  const [a, b, c] = [add([], SPOTIFY), add([], 't'.repeat(22)), add([], 'u'.repeat(22))]
  await full.listen(a, [a, b, c])
  await flushPromises()
  heard('spotify').playing(true)
  heard('spotify').progress(100, 200)
  full.step(1)
  heard('spotify').progress(100, 200)
  heard('spotify').ended()
  await flushPromises()
  heard('spotify').progress(101, 200) // après l'ouverture, avant le démarrage
  heard('spotify').ended()
  expect(full.state.track?.id).toBe(b.id)
  expect(full.history.value.map((e) => [e.track.id, e.time])).toEqual([[a.id, 100]]) // rien d'écouté de B
})

test('historique : ni aperçu, ni titre à peine lancé, et la reprise garde la liste', async () => {
  const [a, b, c] = [add(['aaaaaaaaaaa']), add([], SPOTIFY), add(['ccccccccccc'])]
  await full.listen(a, [a, b, c])
  await flushPromises()
  heard('youtube').playing(true)
  heard('youtube').progress(3, 200)
  full.fold()
  expect(full.history.value).toEqual([])
  full.unfold()
  heard('youtube').playing(true)
  heard('youtube').progress(42, 200)
  await full.listen(b, [a, b, c])
  await flushPromises()
  heard('spotify').playing(true)
  heard('spotify').progress(20, 29.7)
  full.close()
  expect(full.history.value.map((e) => [e.track.id, e.time])).toEqual([[a.id, 42]])
  await full.resume(full.history.value[0])
  expect(full.state.queue.map((t) => t.id)).toEqual([a.id, b.id, c.id])
  await flushPromises()
  expect(fake.calls).toContain('youtube:open:aaaaaaaaaaa:42')
})

test('vidéo refusée par YouTube : plus proposée la fois suivante', async () => {
  const a = add(['aaaaaaaaaaa'], SPOTIFY)
  await full.listen(a)
  await flushPromises()
  heard('youtube').failed(true)
  await flushPromises()
  fake.calls.length = 0
  await full.listen(a)
  await flushPromises()
  expect(fake.calls.filter((c) => c.includes(':open:'))).toEqual([`spotify:open:${SPOTIFY}:0`])
})

test('YouTube bloqué : la liste ne défile pas, et un nouvel essai est possible', async () => {
  const list = Array.from({ length: 10 }, () => add(['aaaaaaaaaaa'], SPOTIFY))
  full.onlyWhole.value = true
  fake.gates.youtube = Promise.reject(new Error('script bloqué'))
  fake.gates.youtube.catch(() => undefined)
  await full.listen(list[0], list, 0, 1)
  await flushPromises()
  expect(fake.calls.filter((c) => c === 'youtube:create')).toHaveLength(1)
  expect(full.state.track?.id).toBe(list[0].id)
  expect(full.state.phase).toBe('failed')
  expect(full.state.message).toContain('YouTube ne répond pas')
  delete fake.gates.youtube
  full.retry()
  await flushPromises()
  expect(fake.calls).toContain('youtube:open:aaaaaaaaaaa:0')
})

test('délai du titre quitté : sans effet sur le suivant', async () => {
  vi.useFakeTimers()
  const [a, b] = [add(['aaaaaaaaaaa']), add(['bbbbbbbbbbb'])]
  void full.listen(a) // seul : le suivant n'est pas préparé d'avance
  await vi.advanceTimersByTimeAsync(10)
  delays[b.id] = new Promise(() => undefined)
  void full.listen(b, [a, b])
  await vi.advanceTimersByTimeAsync(20_000)
  expect(full.state.phase).toBe('searching')
})

test('erreur passagère : la vidéo reste proposée la fois suivante', async () => {
  const a = add(['aaaaaaaaaaa'], SPOTIFY)
  await full.listen(a)
  await flushPromises()
  heard('youtube').failed(false)
  await flushPromises()
  expect(full.state.service).toBe('spotify')
  fake.calls.length = 0
  await full.listen(a)
  await flushPromises()
  expect(fake.calls).toContain('youtube:open:aaaaaaaaaaa:0')
})

test('longue liste sans vidéos : cherchée par groupes, en une poignée de demandes', async () => {
  const list = Array.from({ length: 30 }, (_, i) => add(i === 28 ? ['ccccccccccc'] : [], SPOTIFY))
  full.onlyWhole.value = true
  await full.listen(list[0], list, 0, 1)
  await flushPromises()
  await flushPromises()
  expect(groups.map((g) => g.length)).toEqual([12, 12, 5])
  expect(fake.calls).toContain('youtube:open:ccccccccccc:0')
})

test('Spotify choisi : l’écoute continue le suit, même en titres entiers seulement', async () => {
  const [a, b] = [add(['aaaaaaaaaaa'], SPOTIFY), add(['bbbbbbbbbbb'], 't'.repeat(22))]
  await full.listen(a, [a, b])
  await flushPromises()
  full.choose('spotify')
  await flushPromises()
  full.onlyWhole.value = true
  full.step(1)
  await flushPromises()
  expect(fake.calls.at(-1)).toBe(`spotify:open:${'t'.repeat(22)}:0`)
})

test('essayer un aperçu n’efface pas la position et ne saute pas le titre', async () => {
  const [a, b] = [add(['aaaaaaaaaaa'], SPOTIFY), add(['bbbbbbbbbbb'])]
  full.onlyWhole.value = true
  await full.listen(a, [a, b])
  await flushPromises()
  heard('youtube').playing(true)
  heard('youtube').progress(90, 200)
  full.choose('spotify')
  await flushPromises()
  heard('spotify').playing(true)
  heard('spotify').progress(16, 29.7)
  heard('spotify').ended()
  await flushPromises()
  expect(full.state.track?.id).toBe(a.id)
  full.close()
  expect(full.history.value.map((e) => [e.time, e.duration])).toEqual([[90, 200]])
})

test('vidéo collée par erreur : retour à celle d’origine', async () => {
  const a = add(['aaaaaaaaaaa'])
  await full.listen(a)
  await flushPromises()
  full.useVideo('mauvaise__1')
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('youtube:open:mauvaise__1:0')
  full.forgetVideo()
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('youtube:open:aaaaaaaaaaa:0')
})

test('réduit ou extrait lancé pendant la recherche du titre suivant : rien ne se rouvre', async () => {
  const [a, b, c] = [add(['aaaaaaaaaaa']), add([], SPOTIFY), add(['ccccccccccc'])]
  const door = gate()
  delays[b.id] = door.closed
  full.onlyWhole.value = true
  await full.listen(a, [a, b, c])
  await flushPromises()
  heard('youtube').playing(true)
  full.step(1)
  await flushPromises()
  usePlayer().play(track(999))
  await flushPromises()
  door.open()
  await flushPromises()
  await flushPromises()
  expect(full.state.track?.id).toBe(c.id)
  expect(full.state.folded).toBe(true)
  expect(usePlayer().state.playing).toBe(true)
  expect(fake.calls.some((call) => call.includes('ccccccccccc'))).toBe(false)
  full.unfold()
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('youtube:open:ccccccccccc:0')
})

test('erreurs passagères en série : on s’arrête au lieu de parcourir la liste', async () => {
  const list = Array.from({ length: 10 }, (_, i) => add([`video_____${i}`], SPOTIFY))
  full.onlyWhole.value = true
  await full.listen(list[0], list, 0, 1)
  for (let i = 0; i < 6; i++) {
    await flushPromises()
    heard('youtube').failed(false)
  }
  await flushPromises()
  expect(fake.calls.filter((c) => c.startsWith('youtube:open'))).toHaveLength(3)
  expect(full.state.message).toContain('YouTube ne répond pas')
  full.retry()
  await flushPromises()
  expect(fake.calls.filter((c) => c === 'youtube:create')).toHaveLength(2) // lecteur neuf
})

test('morceau de moins de 31 secondes sur YouTube : l’écoute continue', async () => {
  const [a, b] = [add(['aaaaaaaaaaa']), add(['bbbbbbbbbbb'])]
  full.onlyWhole.value = true
  await full.listen(a, [a, b])
  await flushPromises()
  heard('youtube').playing(true)
  heard('youtube').progress(24, 25)
  heard('youtube').ended()
  await flushPromises()
  expect(full.state.track?.id).toBe(b.id)
})

test('YouTube muet : l’écoute repart toute seule, avec un lecteur neuf, là où elle en était', async () => {
  vi.useFakeTimers()
  const list = [add(['aaaaaaaaaaa']), add(['bbbbbbbbbbb']), add(['ccccccccccc'])]
  full.onlyWhole.value = true
  void full.listen(list[0], list, 0, 1)
  await vi.advanceTimersByTimeAsync(10)
  heard('youtube').playing(true)
  heard('youtube').ended()
  await vi.advanceTimersByTimeAsync(3_000)
  heard('youtube').progress(199, 200) // planté, il répète la précédente
  await vi.advanceTimersByTimeAsync(3_100) // déjà chargé, il ne dit rien de la suivante
  expect(full.state.message).toContain('Nouvel essai automatique')
  await vi.advanceTimersByTimeAsync(1_100)
  expect(fake.calls.slice(-2)).toEqual(['youtube:create', 'youtube:open:bbbbbbbbbbb:0'])
  heard('youtube').playing(true)
  expect(full.state).toMatchObject({ phase: 'playing', playing: true, message: '' })
  // Le raté est oublié : la suivante part sans attendre.
  heard('youtube').ended()
  await vi.advanceTimersByTimeAsync(10)
  expect(fake.calls.at(-1)).toBe('youtube:open:ccccccccccc:0')
})

test('titre qui coince : après deux essais, le suivant', async () => {
  vi.useFakeTimers()
  const list = [add(['aaaaaaaaaaa']), add(['bbbbbbbbbbb'])]
  full.onlyWhole.value = true
  void full.listen(list[0], list, 0, 1)
  await vi.advanceTimersByTimeAsync(15_100 + 1_000 + 15_000 + 4_000 + 15_000)
  expect(full.state.track?.id).toBe(list[0].id)
  await vi.advanceTimersByTimeAsync(10_100)
  expect(full.state.track?.id).toBe(list[1].id)
})

test('nouvel essai abandonné si on ferme ou replie entre-temps, et jamais sans fin', async () => {
  vi.useFakeTimers()
  const a = add(['aaaaaaaaaaa'])
  full.onlyWhole.value = true
  void full.listen(a, [a], 0, 1)
  await vi.advanceTimersByTimeAsync(15_100)
  full.fold()
  const before = fake.calls.length
  await vi.advanceTimersByTimeAsync(60_000)
  expect(fake.calls.length).toBe(before)
  full.unfold()
  full.retry()
  await vi.advanceTimersByTimeAsync(3_600_000)
  expect(fake.calls.filter((c) => c === 'youtube:create').length).toBe(12)
  expect(full.state.message).toBe('YouTube ne répond pas pour le moment.')
  full.close()
  await vi.advanceTimersByTimeAsync(60_000)
  expect(full.state.phase).toBe('idle')
})

/* Spotify comme service de toute l'écoute */

test('Spotify choisi : un titre absent est passé, jamais remplacé par sa vidéo', async () => {
  const [a, b, c] = [add(['aaaaaaaaaaa'], SPOTIFY), add(['bbbbbbbbbbb']), add(['ccccccccccc'], 'u'.repeat(22))]
  full.prefer('spotify')
  await full.listen(a, [a, b, c])
  await flushPromises()
  heard('spotify').playing(true)
  heard('spotify').progress(199, 200)
  heard('spotify').ended()
  await flushPromises()
  expect(full.state.track?.id).toBe(c.id)
  expect(fake.calls.filter((call) => call.includes(':open:'))).toEqual([`spotify:open:${SPOTIFY}:0`, `spotify:open:${'u'.repeat(22)}:0`])
  expect(full.state.message).toBe(`« T${b.id} » est introuvable sur Spotify : passé.`)
})

test('extrait terminé : l’écoute s’arrête en le disant, puis continue comme on veut', async () => {
  const [a, b, c] = [add(['aaaaaaaaaaa'], SPOTIFY), add([], 't'.repeat(22)), add(['ccccccccccc'])]
  full.onlyWhole.value = true
  full.prefer('spotify')
  const excerpt = async () => {
    await flushPromises()
    heard('spotify').playing(true)
    heard('spotify').progress(29, 29.7)
    heard('spotify').ended()
    await flushPromises()
  }
  await full.listen(a, [a, b, c])
  await excerpt()
  expect(full.state).toMatchObject({ cut: true, track: { id: a.id } })
  full.chainExcerpts()
  await flushPromises()
  expect(full.state).toMatchObject({ cut: false, track: { id: b.id } })
  expect(full.onlyWhole.value).toBe(true) // le réglage reste : YouTube ne mêlera pas d'extraits
  await full.listen(b, [a, b, c]) // titre choisi : une nouvelle écoute redemande
  await excerpt()
  expect(full.state.cut).toBe(true)
  full.prefer('youtube') // B n'a pas de vidéo : la suite reprend au titre d'après
  await flushPromises()
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('youtube:open:ccccccccccc:0')
})

test('Deezer essayé sur un titre : Spotify reste le service de l’écoute', async () => {
  const a = add([], SPOTIFY)
  full.prefer('spotify')
  await full.listen(a)
  await flushPromises()
  full.choose('deezer')
  await flushPromises()
  expect(full.state.service).toBe('deezer')
  expect(full.main.value).toBe('spotify')
})

test('Spotify choisi, plus rien chez lui : on le dit, et YouTube reprend en un clic', async () => {
  const [a, b] = [add(['aaaaaaaaaaa'], SPOTIFY), add(['bbbbbbbbbbb'])]
  full.prefer('spotify')
  await full.listen(a, [a, b])
  await flushPromises()
  heard('spotify').playing(true)
  full.step(1)
  await flushPromises()
  expect(full.state).toMatchObject({ phase: 'failed', exhausted: true, message: 'Plus aucun titre de la liste n’a été trouvé sur Spotify.' })
  full.prefer('youtube')
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('youtube:open:bbbbbbbbbbb:0')
})

test('correspondance en panne : la liste ne défile pas, et l’écoute repart seule', async () => {
  vi.useFakeTimers()
  const [a, b] = [add(['aaaaaaaaaaa'], SPOTIFY), add(['bbbbbbbbbbb'], 'u'.repeat(22))]
  full.provide(a.id, 'aaaaaaaaaaa')
  full.provide(b.id, 'bbbbbbbbbbb')
  full.prefer('spotify')
  broken = true
  void full.listen(a, [a, b], 0, 1)
  await vi.advanceTimersByTimeAsync(10)
  expect(full.state.track?.id).toBe(a.id)
  expect(full.state.message).toContain('Nouvel essai automatique')
  broken = false
  await vi.advanceTimersByTimeAsync(1_100)
  expect(fake.calls.at(-1)).toBe(`spotify:open:${SPOTIFY}:0`)
})

test('titre du mode infini, connu par sa seule vidéo : Spotify et Deezer deviennent possibles', async () => {
  const a = add(['aaaaaaaaaaa'], SPOTIFY)
  full.provide(a.id, 'aaaaaaaaaaa')
  await full.listen(a)
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('youtube:open:aaaaaaaaaaa:0') // sans attendre le reste
  expect(full.available.value).toEqual(['youtube', 'spotify', 'deezer'])
})

test('titre choisi absent de Spotify : la vidéo, en le disant', async () => {
  const a = add(['aaaaaaaaaaa'])
  full.prefer('spotify')
  await full.listen(a)
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('youtube:open:aaaaaaaaaaa:0')
  expect(full.state.message).toBe('Titre introuvable sur Spotify : voici YouTube.')
})

test('aperçu de 30 secondes : reconnu, et YouTube repart du début', async () => {
  const a = add(['aaaaaaaaaaa'], SPOTIFY)
  full.prefer('spotify')
  await full.listen(a)
  await flushPromises()
  heard('spotify').playing(true)
  heard('spotify').progress(12, 29.7)
  expect(full.preview.value).toBe(true)
  full.choose('youtube')
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('youtube:open:aaaaaaaaaaa:0')
  expect(full.main.value).toBe('youtube')
})

test('un extrait essayé au milieu d’un titre : YouTube reprend où il en était, l’historique aussi', async () => {
  const a = add(['aaaaaaaaaaa'], SPOTIFY)
  await full.listen(a)
  await flushPromises()
  heard('youtube').playing(true)
  heard('youtube').progress(90, 200)
  full.choose('spotify')
  await flushPromises()
  heard('spotify').playing(true)
  heard('spotify').progress(12, 29.7)
  full.choose('youtube')
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('youtube:open:aaaaaaaaaaa:90')
  full.close()
  expect(full.history.value.map((e) => [e.time, e.duration])).toEqual([[90, 200]])
})

test('reprise à 1 min 30 avec Spotify, qui n’a qu’un extrait : YouTube repart bien de 1 min 30', async () => {
  const a = add(['aaaaaaaaaaa'], SPOTIFY)
  full.history.value = [{ track: a, time: 90, duration: 200 }]
  full.prefer('spotify')
  await full.resume(full.history.value[0])
  await flushPromises()
  heard('spotify').playing(true)
  heard('spotify').progress(12, 29.7)
  full.choose('youtube')
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('youtube:open:aaaaaaaaaaa:90')
  expect(full.history.value.map((e) => [e.time, e.duration])).toEqual([[90, 200]])
})

test('titre disparu de Deezer, absent de Spotify : on passe au suivant sans attendre', async () => {
  const [a, lost, c] = [add([], SPOTIFY), track(++id), add([], 'u'.repeat(22))] // « lost » : erreur du serveur
  full.prefer('spotify')
  await full.listen(a, [a, lost, c])
  await flushPromises()
  heard('spotify').playing(true)
  full.step(1)
  await flushPromises()
  await flushPromises()
  expect(fake.calls.at(-1)).toBe(`spotify:open:${'u'.repeat(22)}:0`)
})

test('Spotify en panne pendant un extrait : YouTube repart d’où en était le vrai titre', async () => {
  const a = add(['aaaaaaaaaaa'], SPOTIFY)
  full.prefer('spotify')
  await full.listen(a, [a], 90, 1)
  await flushPromises()
  heard('spotify').playing(true)
  heard('spotify').progress(12, 29.7)
  heard('spotify').failed(false)
  await flushPromises()
  expect(full.state.phase).toBe('failed')
  full.prefer('youtube')
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('youtube:open:aaaaaaaaaaa:90')
})

test('« précédent » ne mène pas aux titres absents ; de retour à YouTube, plus d’annonce sur Spotify', async () => {
  const [a, b, c, d] = [add(['aaaaaaaaaaa']), add(['bbbbbbbbbbb']), add(['ccccccccccc'], SPOTIFY), add(['ddddddddddd'])]
  full.prefer('spotify')
  await full.listen(a, [a, b, c, d], 0, 1)
  await flushPromises()
  await flushPromises()
  expect(full.state).toMatchObject({ track: { id: c.id }, message: '2 titres introuvables sur Spotify : passés.' })
  expect(full.previous.value).toBeNull()
  full.step(1)
  await flushPromises()
  expect(full.state.exhausted).toBe(true)
  full.prefer('youtube')
  await flushPromises()
  full.step(-1)
  await flushPromises()
  expect(full.state).toMatchObject({ track: { id: c.id }, service: 'youtube', message: '' })
  expect(full.previous.value?.id).toBe(b.id)
})

test('Spotify choisi sur un titre qu’il n’a pas : le titre continue, et on dit quand il prendra la suite', async () => {
  const a = add(['aaaaaaaaaaa'])
  await full.listen(a, [a, add([], SPOTIFY)])
  await flushPromises()
  heard('youtube').playing(true)
  full.prefer('spotify')
  await flushPromises()
  expect(full.state).toMatchObject({ service: 'youtube', playing: true, message: 'Spotify prendra la suite au prochain titre.' })
  full.prefer('youtube')
  expect(full.state.message).toBe('')
})

test('Spotify puis Deezer choisis coup sur coup : la réponse tardive ne remet pas Spotify', async () => {
  const a = add(['aaaaaaaaaaa'], SPOTIFY)
  sources[a.id] = { ...sources[a.id], identified: false }
  await full.listen(a)
  await flushPromises()
  const door = gate()
  const real = fetch
  vi.stubGlobal('fetch', async (url: string) => (await door.closed, real(url)))
  full.prefer('spotify')
  full.choose('deezer')
  door.open()
  await flushPromises()
  expect(full.state.service).toBe('deezer')
})

test('titre relancé du début : la position d’une écoute passée ne revient pas en changeant de service', async () => {
  const a = add(['aaaaaaaaaaa'], SPOTIFY)
  await full.listen(a)
  await flushPromises()
  heard('youtube').playing(true)
  heard('youtube').progress(90, 200)
  full.choose('spotify')
  await flushPromises()
  await full.listen(a)
  await flushPromises()
  full.choose('youtube')
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('youtube:open:aaaaaaaaaaa:0')
  expect(full.history.value.map((e) => [e.time, e.duration])).toEqual([[90, 200]]) // jamais une durée nulle
})

test('serveur injoignable pendant l’enchaînement avec Spotify : l’écoute repart seule', async () => {
  vi.useFakeTimers()
  const [a, b] = [add([], SPOTIFY), add([], 't'.repeat(22))]
  full.prefer('spotify')
  await full.identify([a.id])
  const real = fetch
  vi.stubGlobal('fetch', async () => Promise.reject(new TypeError('Failed to fetch')))
  await full.listen(a, [a, b]) // A est connu, B ne peut pas être préparé
  await vi.advanceTimersByTimeAsync(10)
  heard('spotify').playing(true)
  full.step(1)
  await vi.advanceTimersByTimeAsync(10)
  expect(full.state.message).toContain('Nouvel essai automatique')
  vi.stubGlobal('fetch', real)
  await vi.advanceTimersByTimeAsync(5_000)
  expect(fake.calls).toContain(`spotify:open:${'t'.repeat(22)}:0`)
})

test('Spotify affiché mais muet : on demande un clic ; s’il jouait déjà, on passe un titre, pas la liste', async () => {
  vi.useFakeTimers()
  const list = [add([], SPOTIFY), ...'tuvwx'.split('').map((letter) => add([], letter.repeat(22)))]
  full.prefer('spotify')
  void full.listen(list[0], list, 0, 1)
  await vi.advanceTimersByTimeAsync(14_000)
  expect(full.state).toMatchObject({ stalled: false, waking: true }) // rien à l'écran : pas de consigne impossible à suivre
  heard('spotify').alive()
  await vi.advanceTimersByTimeAsync(12_100)
  expect(full.state).toMatchObject({ stalled: true, waking: false, phase: 'playing' })
  heard('spotify').playing(true)
  expect(full.state.stalled).toBe(false)
  const silence = async () => {
    await vi.advanceTimersByTimeAsync(10)
    heard('spotify').alive()
    await vi.advanceTimersByTimeAsync(12_100)
  }
  full.step(1)
  await silence()
  expect(full.state).toMatchObject({ stalled: true, track: { id: list[1].id } }) // parti d'un clic : rien ne dit qu'il sait démarrer seul
  full.step(1)
  await vi.advanceTimersByTimeAsync(10)
  heard('spotify').playing(true) // tout seul, cette fois
  full.step(1)
  await silence()
  expect(full.state.track?.id).toBe(list[4].id)
  await silence()
  await vi.advanceTimersByTimeAsync(3_600_000)
  expect(full.state).toMatchObject({ stalled: true, track: { id: list[4].id } })
})

test('replié avant le démarrage : rouvert, le lecteur muet demande toujours un clic', async () => {
  vi.useFakeTimers()
  const a = add([], SPOTIFY)
  full.prefer('spotify')
  void full.listen(a)
  await vi.advanceTimersByTimeAsync(10)
  heard('spotify').alive()
  full.fold()
  await vi.advanceTimersByTimeAsync(20_000)
  heard('spotify').playing(false) // il confirme la pause
  await vi.advanceTimersByTimeAsync(20_000)
  full.unfold()
  await vi.advanceTimersByTimeAsync(12_100)
  expect(full.state.stalled).toBe(true)
})

test('correspondance partielle : un titre inconnu n’est ni passé ni dit absent', async () => {
  vi.useFakeTimers()
  const [a, b, c] = [add([], SPOTIFY), add(['bbbbbbbbbbb'], 't'.repeat(22)), add([], 'u'.repeat(22))]
  full.prefer('spotify')
  await full.identify([a.id, c.id])
  for (const t of [a, b, c]) full.provide(t.id, 'bbbbbbbbbbb')
  broken = true
  void full.listen(a, [a, b, c], 0, 1)
  await vi.advanceTimersByTimeAsync(10)
  heard('spotify').playing(true)
  full.step(1)
  await vi.advanceTimersByTimeAsync(60_000) // plusieurs essais : le titre attendu n'est pas abandonné
  expect(full.state.track?.id).toBe(b.id)
  expect(full.state.message).toContain('Impossible de retrouver les titres sur Spotify')
  expect(full.lacking(b.id)).toBe(false)
  broken = false
  await vi.advanceTimersByTimeAsync(60_000)
  expect(fake.calls).toContain(`spotify:open:${'t'.repeat(22)}:0`)
})

test('trop de demandes pendant la recherche : l’écoute repart seule, après une minute', async () => {
  vi.useFakeTimers()
  const [a, b] = [add(['aaaaaaaaaaa']), add([], 't'.repeat(22))]
  full.prefer('spotify')
  await full.identify([a.id])
  const real = fetch
  vi.stubGlobal('fetch', async (url: string) =>
    url.startsWith('/api/services') ? { ok: false, status: 429, json: async () => ({ detail: 'Trop de demandes à la suite.' }) } : real(url))
  void full.listen(a, [a, b], 0, 1)
  await vi.advanceTimersByTimeAsync(10)
  expect(full.state.message).toBe('Trop de demandes à la suite. Nouvel essai automatique.')
  vi.stubGlobal('fetch', real)
  await vi.advanceTimersByTimeAsync(50_000)
  expect(full.state.phase).toBe('failed')
  await vi.advanceTimersByTimeAsync(11_000)
  expect(fake.calls.at(-1)).toBe(`spotify:open:${'t'.repeat(22)}:0`)
})

test('YouTube choisi pendant la recherche sur Spotify : la vidéo lancée n’est pas coupée', async () => {
  const [a, b] = [add(['aaaaaaaaaaa'], SPOTIFY), add(['bbbbbbbbbbb'])]
  full.prefer('spotify')
  await full.identify([a.id, b.id])
  await full.listen(a, [a, b, add([])])
  await flushPromises()
  const door = gate()
  const real = fetch
  vi.stubGlobal('fetch', async (url: string) => (url.startsWith('/api/services') && (await door.closed), real(url)))
  full.step(1)
  await flushPromises()
  expect(full.state.phase).toBe('searching')
  full.prefer('youtube')
  await flushPromises()
  door.open()
  await flushPromises()
  expect(fake.calls.at(-1)).toBe('youtube:open:bbbbbbbbbbb:0')
  expect(full.state).toMatchObject({ phase: 'playing', track: { id: b.id }, exhausted: false })
})

test('Spotify en panne puis YouTube choisi : les nouveaux essais repartent de zéro', async () => {
  vi.useFakeTimers()
  const a = add(['aaaaaaaaaaa'], SPOTIFY)
  full.onlyWhole.value = true
  full.prefer('spotify')
  fake.gates.spotify = new Promise(() => undefined)
  void full.listen(a, [a], 0, 1)
  await vi.advanceTimersByTimeAsync(3_600_000)
  expect(full.state.message).toBe('Spotify ne répond pas pour le moment.')
  fake.gates.youtube = new Promise(() => undefined)
  full.prefer('youtube')
  await vi.advanceTimersByTimeAsync(15_100)
  expect(full.state.message).toContain('YouTube ne répond pas pour le moment. Nouvel essai automatique.')
})

test('qui écoute avec YouTube n’attend rien de la correspondance Spotify', async () => {
  const urls: string[] = []
  const real = fetch
  vi.stubGlobal('fetch', async (url: string) => (urls.push(url), real(url)))
  const [a, b] = [add(['aaaaaaaaaaa'], SPOTIFY), add(['bbbbbbbbbbb'], SPOTIFY)]
  for (const t of [a, b]) sources[t.id] = { ...sources[t.id], identified: false } // ReccoBeats en panne
  await full.listen(a, [a, b])
  await flushPromises()
  full.step(1)
  await flushPromises()
  expect(urls).toEqual([`/api/full/${a.id}`, `/api/full/${b.id}`])
})

test('« Ouvrir Spotify » : la fenêtre reste liée au site, et le titre repart dans un lecteur neuf au retour', async () => {
  const a = add([], SPOTIFY)
  full.prefer('spotify')
  await full.listen(a, [a], 90)
  await flushPromises()
  heard('spotify').playing(true)
  heard('spotify').progress(12, 29.7)
  const open = vi.spyOn(window, 'open').mockReturnValue({ closed: false } as Window)
  full.openSpotify()
  expect(open.mock.calls[0]).toEqual(['https://open.spotify.com/', 'spotify']) // ni noopener ni noreferrer : Firefox l'exige
  fake.calls.length = 0
  window.dispatchEvent(new Event('focus'))
  await flushPromises()
  expect(fake.calls).toEqual(['spotify:destroy', 'spotify:create', `spotify:open:${SPOTIFY}:90`])
  heard('spotify').playing(true)
  heard('spotify').progress(91, 200)
  window.dispatchEvent(new Event('focus')) // plus tard : rien à refaire
  await flushPromises()
  expect(fake.calls).toHaveLength(3)
  expect(full.preview.value).toBe(false)
  open.mockRestore()
})
