import { computed, reactive, readonly, ref, watch } from 'vue'
import { ApiError, fetchRadio, type RadioTrack } from './api'
import { load, save } from './storage'
import type { Playable } from './types'
import { useFull } from './useFull'
import { useLibrary } from './useLibrary'
import { emptyStation, FREE, isListOfHeard, MAX_OPINIONS, MAX_PLAYED, MAX_SEEDS, useProfiles, type Heard, type Settings, type Song, type Verdict } from './useProfiles'
import { useToast } from './useToast'

/** Mode infini : une écoute sans fin, qui suit les avis. */

const SENT = 60 // avis envoyés : les plus récents
const AHEAD = 6 // titres demandés à la fois
const WIDER = 12 // avec Spotify, où il en manque : le plus que le serveur donne
const ROUNDS = 3 // demandes de suite quand aucun titre reçu n'est sur Spotify
const LOW = 2 // titres restants à partir desquels on en redemande
const MAX_HEARD = 600
const AGAIN = 3000 // avant de redemander : le serveur a gardé ce qu'il avait déjà trouvé
const FIRST = 10 // titres de départ joués avant la suite : une playlist entière la ferait trop attendre

const { profile, profiles, unsaved, chosen, station, tired, restore, rest, wake } = useProfiles()
/** Titres déjà passés, toutes écoutes confondues : « Surtout du nouveau » les fait reculer. */
const heard = ref<Heard[]>(load('entendus', isListOfHeard, []))
watch(heard, (value) => save('entendus', value))

const full = useFull()
const library = useLibrary()
const { show } = useToast()
const state = reactive({ on: false, loading: false, problem: '' })
/** Titres donnés par le mode infini : tout autre titre lancé y met fin. */
const given = new Map<number, Song>()
let run = 0
let starved = false // le dernier titre est fini, la suite n'est pas encore arrivée

const current = computed(() => (state.on && full.state.track ? (given.get(full.state.track.id) ?? null) : null))
const verdict = computed(() => station.value.opinions.find((o) => o.track.id === current.value?.id)?.verdict ?? null)
const coming = computed(() => {
  const at = full.state.queue.findIndex((t) => t.id === full.state.track?.id)
  return state.on && at >= 0 ? full.state.queue.slice(at + 1).map((t) => given.get(t.id) ?? song({ ...t, duration: 0 })) : []
})

export const song = ({ id, title, artist, cover, has_preview, duration, video, near, discovery }: Partial<Song> & Pick<Song, 'id' | 'title' | 'artist'>): Song => ({
  id, title, artist, cover: cover ?? '', has_preview: !!has_preview, duration: duration ?? 0, ...(video && { video }), ...(near && { near }), ...(discovery && { discovery }),
})
const playable = (track: Song): Playable => ({ ...track, waveform: null, loudness: null })
const key = (t: Heard) => `${named(t).title}|${named(t).artist}`
const named = ({ title, artist }: Heard) => ({ title: title.slice(0, 300), artist: artist.slice(0, 300) })

/** Titres de départ pas encore joués : l'écoute commence par eux. */
function opening(): Song[] {
  if (station.value.settings.straight) return []
  const gone = new Set([...station.value.played, ...tired.value.map((t) => t.track)].map(key))
  return station.value.seeds.slice(0, FIRST).filter((t) => !gone.has(key(t)))
}
const isSeed = (id: number) => station.value.seeds.some((t) => t.id === id)
function give(tracks: Song[]) {
  for (const track of tracks) {
    given.set(track.id, track)
    if (track.video) full.provide(track.id, track.video)
  }
}
/** Met à la suite du titre en cours ceux de départ qui restent, puis les autres. */
function line(rest: Song[]) {
  const first = opening()
  give(first)
  const ids = new Set(first.map((t) => t.id))
  full.replaceNext([...first, ...rest.filter((t) => !ids.has(t.id))].map(playable))
}

async function ask(): Promise<RadioTrack[]> {
  const { seeds, opinions, played, settings } = station.value
  const judged = (track: Song, verdict: Verdict | 'depart') => ({ ...named(track), verdict, duration: Math.round(track.duration), video: track.video ?? null, discovery: !!track.discovery })
  // Un titre de départ écarté en l'écoutant ne guide plus la suite, s'il en reste un autre.
  const refused = new Set(opinions.filter((o) => o.verdict === 'pas').map((o) => o.track.id))
  const kept = seeds.filter((t) => !refused.has(t.id))
  return fetchRadio({
    judged: [...(kept.length ? kept : seeds).map((t) => judged(t, 'depart')), ...opinions.slice(-SENT).map((o) => judged(o.track, o.verdict))],
    played: played.slice(-MAX_PLAYED).map(named),
    avoid: [...absent(), ...tired.value.map((t) => t.track)].slice(-MAX_PLAYED).map(named),
    known: settings.fresh ? [...library.selection.value, ...heard.value].slice(-MAX_HEARD).map(named) : [],
    ...settings,
    count: full.main.value === 'spotify' ? WIDER : AHEAD,
  })
}

/** Titres reçus que Spotify n'a pas, s'il est le service écouté : inutile de les redemander. */
const absent = () => (full.main.value === 'spotify' ? [...given.values()].filter((t) => full.lacking(t.id) && !isSeed(t.id)) : [])

/** Retire les titres que le service écouté n'a pas. Si la correspondance est en panne, on les garde tous. */
async function playableHere(tracks: Song[]): Promise<Song[]> {
  if (full.main.value !== 'spotify') return tracks
  await full.identify(tracks.map((t) => t.id)).catch(() => undefined)
  return tracks.filter((t) => !full.lacking(t.id)).slice(0, AHEAD)
}

/** Demande la suite. Une demande plus récente rend la précédente caduque. */
async function refresh(): Promise<Song[] | null> {
  const mine = ++run
  state.loading = true
  state.problem = ''
  try {
    let tracks: Song[] = []
    let received = 1
    for (let round = 0; round < ROUNDS && received && !tracks.length; round++) {
      const answer = await ask().catch(async (error) => {
        if (!(error instanceof ApiError) || error.status !== 502) throw error
        await new Promise((resolve) => setTimeout(resolve, AGAIN))
        return mine === run ? ask() : []
      })
      if (mine !== run) return null
      received = answer.length
      give(answer.map(song))
      tracks = await playableHere(answer.map(song))
      if (mine !== run) return null
    }
    if (!tracks.length) {
      state.problem = received
        ? 'Aucun des titres proches n’a été trouvé sur Spotify. Ajoute un titre de départ, ou écoute avec YouTube.'
        : 'Plus aucun titre proche. Ajoute un titre de départ, ou retire un avis.'
    }
    return tracks
  } catch (error) {
    if (mine === run) state.problem = error instanceof ApiError ? error.message : 'Le serveur ne répond pas.'
    return null
  } finally {
    if (mine === run) state.loading = false
  }
}

/** Remplace ce qui suit, sans couper le titre en cours. */
async function follow(again = true) {
  const tracks = await refresh()
  if (!tracks || !state.on) return
  // Des titres ont pu passer pendant la demande : la réponse ne le sait pas, ils ne reviennent pas.
  const gone = new Set(station.value.played.map(key))
  const fresh = tracks.filter((t) => !gone.has(key(t)))
  line(fresh)
  // Titre fini, ou titres de départ sans vidéo : l'écoute attendait la suite.
  if ((starved || full.state.exhausted) && full.next.value) {
    starved = false
    full.advance()
  }
  if (again && fresh.length < tracks.length && coming.value.length <= LOW) void follow(false)
}

async function start() {
  if (!station.value.seeds.length) return
  state.on = false
  starved = false
  // Sans profil, rien ne se reprend : chaque lancement repart des titres choisis.
  if (unsaved.value) station.value = { ...emptyStation(station.value.settings), seeds: station.value.seeds }
  const first = opening()
  if (first.length) {
    give(first)
    state.on = true
    if (full.state.folded) full.unfold(false)
    void full.listen(playable(first[0]), first.map(playable), 0, 1)
    enter(first[0])
    return follow() // la suite se prépare pendant ce temps
  }
  const tracks = await refresh()
  if (!tracks?.length) return
  state.on = true
  if (full.state.folded) full.unfold(false)
  void full.listen(playable(tracks[0]), tracks.map(playable), 0, 1)
}

function stop() {
  run++
  Object.assign(state, { on: false, loading: false })
}

/** Part de nouveaux titres. Les avis précédents ne valent que pour l'ancien départ. */
function begin(tracks: (Partial<Song> & Pick<Song, 'id' | 'title' | 'artist'>)[]) {
  const before = station.value
  station.value = { ...emptyStation(before.settings), seeds: tracks.slice(0, MAX_SEEDS).map(song) }
  const { id, name } = profile.value
  if (before.seeds.length && !unsaved.value) {
    show(`Nouveau départ dans le profil « ${name} »`, () => {
      stop()
      restore(id, before)
    })
  }
  return start()
}

/** Part de ces titres sans toucher aux profils, et sans rien enregistrer. */
function listenFree(tracks: Parameters<typeof begin>[0], settings: Partial<Settings> = {}) {
  stop()
  chosen.value = FREE
  Object.assign(station.value.settings, settings)
  return begin(tracks)
}

/** Ajoute des titres au départ d'un profil, même si ce n'est pas lui qu'on écoute. */
function addTo(id: string, tracks: Parameters<typeof begin>[0]) {
  const target = profiles.value.find((p) => p.id === id)
  if (!target) return
  const here = new Set(target.station.seeds.map((t) => t.id))
  const added = tracks.filter((t) => !here.has(t.id)).slice(0, MAX_SEEDS - here.size)
  if (!added.length) return show(here.size >= MAX_SEEDS ? `« ${target.name} » a déjà ${MAX_SEEDS} titres de départ` : `Déjà dans « ${target.name} »`)
  if (target.id === profile.value.id) addSeeds(added)
  else target.station.seeds.push(...added.map(song))
  show(`${added.length > 1 ? `${added.length} titres ajoutés` : `« ${added[0].title} » ajouté`} au profil « ${target.name} »`, () => {
    for (const { id: track } of added) {
      if (profile.value.id === id) removeSeed(track)
      else restore(id, { ...target.station, seeds: target.station.seeds.filter((t) => t.id !== track) })
    }
  })
}

function addSeeds(tracks: (Partial<Song> & Pick<Song, 'id' | 'title' | 'artist'>)[]) {
  const here = new Set(station.value.seeds.map((t) => t.id))
  const added = tracks.filter((t) => !here.has(t.id)).slice(0, MAX_SEEDS - here.size)
  if (!added.length) return
  station.value.seeds.push(...added.map(song))
  if (!state.on) return
  line(coming.value)
  void follow()
}
/** Titre de départ passé faute d'être trouvé, puis retrouvé : il revient juste après celui en cours. */
function bringBack(id: number) {
  const seed = station.value.seeds.find((t) => t.id === id)
  if (!state.on || !seed || full.state.track?.id === id) return
  station.value.played = station.value.played.filter((t) => key(t) !== key(seed))
  line(coming.value)
}
function removeSeed(id: number) {
  station.value.seeds = station.value.seeds.filter((t) => t.id !== id)
  if (!station.value.seeds.length) stop()
  else if (state.on) void follow()
}

function set(changed: Partial<Settings>) {
  Object.assign(station.value.settings, changed)
  if (state.on) void follow()
}

/** Retient un avis. Un avis donné exprès ne cède pas la place à un avis déduit. */
function note(track: Song, given: Verdict | null) {
  const others = station.value.opinions.filter((o) => o.track.id !== track.id)
  station.value.opinions = given ? [...others, { track: song(track), verdict: given }].slice(-MAX_OPINIONS) : others
}
const deduced = (v: Verdict | null) => !v || v === 'fini' || v === 'passe'

/** Avis sur le titre en cours. Le redonner l'enlève. « Pas pour moi » passe aussitôt au suivant. */
function judge(wanted: 'adore' | 'aime' | 'pas') {
  const track = current.value
  if (!track) return
  const before = verdict.value
  note(track, before === wanted ? null : wanted)
  if (wanted === 'pas' && before !== 'pas') {
    const { id } = profile.value
    show(`« ${track.title} » écarté, avec ce qui lui ressemble`, () => {
      if (profile.value.id !== id) return
      note(track, before)
      void follow()
    })
    advance()
  }
  void follow()
}

/** Titre trop entendu : il se repose quelques semaines, sans rien dire de son style. */
function tire() {
  const track = current.value
  if (!track) return
  rest(track)
  show(`« ${track.title} » reviendra dans quatre semaines`, () => wake(track.id))
  advance()
  void follow()
}

/** Change de profil. S'il a de quoi partir et qu'une écoute est en cours, elle continue avec lui. */
function choose(id: string) {
  if (id === profile.value.id || (id !== FREE && !profiles.value.some((p) => p.id === id))) return
  const playing = state.on
  stop()
  state.problem = ''
  chosen.value = id
  if (playing && station.value.seeds.length) void start()
}

/** Laisse là les titres de départ pour la suite. Rien n'en est déduit : ils la guident toujours. */
function skipSeeds() {
  if (!state.on) return
  const { seeds, played } = station.value
  const own = new Set(seeds.map(key))
  station.value.played = [...played.filter((t) => !own.has(key(t))), ...seeds.map(named)].slice(-MAX_PLAYED)
  full.replaceNext(coming.value.filter((t) => !isSeed(t.id)).map(playable))
  advance()
  if (starved && !state.loading) void follow()
}

/** Titre suivant, sans rien en déduire. */
function advance() {
  starved = !full.next.value
  if (!starved) full.advance()
}

/** Retire un avis donné plus tôt. */
function forget(id: number) {
  station.value.opinions = station.value.opinions.filter((o) => o.track.id !== id)
  if (state.on) void follow()
}
function restart() {
  const before = station.value
  station.value = { ...emptyStation(before.settings), seeds: before.seeds }
  const { id } = profile.value
  show('Avis effacés, les titres de départ sont gardés', () => restore(id, before))
  if (state.on) void follow()
}

// Ce que l'écoute dit d'un titre, faute d'avis : laissé jusqu'au bout, ou passé.
full.onLeave((id, how) => {
  const track = current.value
  if (!track || track.id !== id) return
  if (deduced(verdict.value) && !isSeed(id)) note(track, how) // un titre choisi compte déjà
  const waiting = starved && state.loading // la suite arrive déjà : la redemander la retarderait
  starved = !full.next.value
  if (starved && !waiting) void follow()
})
/** Retient qu'un titre est passé. */
function enter(track: Song) {
  const last = (list: Heard[], most: number) => [...list.filter((t) => t.title !== track.title || t.artist !== track.artist), named(track)].slice(-most)
  station.value.played = last(station.value.played, MAX_PLAYED)
  if (!unsaved.value) heard.value = last(heard.value, MAX_HEARD)
}
watch(
  () => full.state.track?.id,
  (id) => {
    if (!state.on) return
    if (!id || !given.has(id)) return stop() // fermé, ou autre chose lancé
    starved = false
    enter(given.get(id)!)
    if (coming.value.length <= LOW && !state.loading) void follow()
  },
)

// Plus rien à jouer chez Spotify dans ce qui était prévu : on demande d'autres titres.
watch(
  () => full.state.exhausted,
  (over) => {
    if (over && state.on && !state.loading && full.main.value === 'spotify') void follow()
  },
)
// La suite déjà reçue a été choisie pour l'autre service.
watch(full.main, () => state.on && void follow())

export const useRadio = () => ({
  station, state: readonly(state), isSeed, current, verdict, coming,
  start, stop, begin, listenFree, addTo, addSeeds, removeSeed, bringBack, skipSeeds, set, judge, tire, choose, forget, restart, retry: () => follow(),
})
