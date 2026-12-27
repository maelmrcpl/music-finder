import { computed, reactive, readonly, ref, watch } from 'vue'
import { ApiError, fetchRadio, type RadioTrack } from './api'
import { load, save } from './storage'
import type { Playable } from './types'
import { useFull } from './useFull'
import { useToast } from './useToast'

/** Mode infini : une écoute sans fin, qui suit les avis. */

/** Avis donné sur un titre. « fini » et « passe » se déduisent de l'écoute, et comptent très peu. */
export type Verdict = 'adore' | 'aime' | 'pas' | 'fini' | 'passe'
export const VERDICTS: Record<Verdict, string> = {
  adore: 'J’adore', aime: 'J’aime', pas: 'Pas pour moi', fini: 'Écouté en entier', passe: 'Passé',
}
export type Song = Pick<Playable, 'id' | 'title' | 'artist' | 'cover' | 'has_preview'> & { duration: number; video?: string; near?: string }
export interface Opinion {
  track: Song
  verdict: Verdict
}
/** Ce qu'une écoute retient : d'où elle part, ce qui a plu ou non, et ce qui a déjà été joué. */
export interface Station {
  seeds: Song[]
  opinions: Opinion[]
  played: Song[]
}
interface Tired {
  track: Song
  until: number
}

export const MAX_SEEDS = 50
const MAX_OPINIONS = 200
const MAX_PLAYED = 300
const SENT = 60 // avis envoyés : les plus récents
const AHEAD = 6 // titres demandés à la fois
const LOW = 2 // titres restants à partir desquels on en redemande
const REST = 28 * 86_400_000 // un titre trop entendu revient au bout de quatre semaines

const isSong = (v: unknown): v is Song => {
  const s = v as Song | null
  return !!s && Number.isSafeInteger(s.id) && typeof s.title === 'string' && typeof s.artist === 'string'
}
const isOpinion = (v: unknown): v is Opinion => isSong((v as Opinion | null)?.track) && Object.hasOwn(VERDICTS, (v as Opinion).verdict)
const every = <T>(check: (v: unknown) => v is T) => (v: unknown): v is T[] => Array.isArray(v) && v.every(check)
export const isStation = (v: unknown): v is Station => {
  const s = v as Station | null
  return !!s && every(isSong)(s.seeds) && every(isOpinion)(s.opinions) && every(isSong)(s.played)
}
export const emptyStation = (): Station => ({ seeds: [], opinions: [], played: [] })

const station = ref<Station>(load('radio', isStation, emptyStation()))
const tired = ref<Tired[]>(load('trop-entendus', every((v): v is Tired => isSong((v as Tired | null)?.track) && typeof (v as Tired).until === 'number'), []).filter((t) => t.until > Date.now()))
watch(station, (value) => save('radio', value), { deep: true })
watch(tired, (value) => save('trop-entendus', value))

const full = useFull()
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
  return state.on && at >= 0 ? (full.state.queue.slice(at + 1) as Playable[]) : []
})

export const song = ({ id, title, artist, cover, has_preview, duration, video, near }: Partial<Song> & Pick<Song, 'id' | 'title' | 'artist'>): Song => ({
  id, title, artist, cover: cover ?? '', has_preview: !!has_preview, duration: duration ?? 0, ...(video && { video }), ...(near && { near }),
})
const playable = (track: Song): Playable => ({ ...track, waveform: null, loudness: null })
const named = ({ title, artist }: Song) => ({ title: title.slice(0, 300), artist: artist.slice(0, 300) })

async function ask(): Promise<RadioTrack[]> {
  const { seeds, opinions, played } = station.value
  const judged = (track: Song, verdict: Verdict | 'depart') => ({ ...named(track), verdict, duration: Math.round(track.duration), video: track.video ?? null })
  const heard = [...played, ...(current.value ? [current.value] : [])]
  return fetchRadio({
    judged: [...seeds.map((t) => judged(t, 'depart')), ...opinions.slice(-SENT).map((o) => judged(o.track, o.verdict))],
    played: heard.slice(-MAX_PLAYED).map(named),
    avoid: tired.value.filter((t) => t.until > Date.now()).slice(-MAX_PLAYED).map((t) => named(t.track)),
    count: AHEAD,
  })
}

/** Demande la suite. Une demande plus récente rend la précédente caduque. */
async function refresh(): Promise<Song[] | null> {
  const mine = ++run
  state.loading = true
  state.problem = ''
  try {
    const tracks = (await ask()).map(song)
    if (mine !== run) return null
    for (const track of tracks) {
      given.set(track.id, track)
      if (track.video) full.provide(track.id, track.video)
    }
    if (!tracks.length) state.problem = 'Plus aucun titre proche. Ajoute un titre de départ, ou retire un avis.'
    return tracks
  } catch (error) {
    if (mine === run) state.problem = error instanceof ApiError ? error.message : 'Le serveur ne répond pas.'
    return null
  } finally {
    if (mine === run) state.loading = false
  }
}

/** Remplace ce qui suit, sans couper le titre en cours. */
async function follow() {
  const tracks = await refresh()
  if (!tracks || !state.on) return
  full.replaceNext(tracks.map(playable))
  if (starved && tracks.length) {
    starved = false
    full.advance()
  }
}

async function start() {
  if (!station.value.seeds.length) return
  state.on = false
  starved = false
  const tracks = await refresh()
  if (!tracks?.length) return
  state.on = true
  void full.listen(playable(tracks[0]), tracks.map(playable))
}

function stop() {
  run++
  Object.assign(state, { on: false, loading: false })
}

/** Part de nouveaux titres. Les avis précédents ne valent que pour l'ancien départ. */
function begin(tracks: (Partial<Song> & Pick<Song, 'id' | 'title' | 'artist'>)[]) {
  const before = station.value
  station.value = { ...emptyStation(), seeds: tracks.slice(0, MAX_SEEDS).map(song) }
  if (before.opinions.some((o) => o.verdict !== 'fini' && o.verdict !== 'passe')) {
    show('Nouveau départ : tes avis précédents sont remis à zéro', () => {
      stop()
      station.value = before
    })
  }
  return start()
}

function addSeed(track: Partial<Song> & Pick<Song, 'id' | 'title' | 'artist'>) {
  if (station.value.seeds.some((t) => t.id === track.id) || station.value.seeds.length >= MAX_SEEDS) return
  station.value.seeds.push(song(track))
  if (state.on) void follow()
}
function removeSeed(id: number) {
  station.value.seeds = station.value.seeds.filter((t) => t.id !== id)
  if (!station.value.seeds.length) stop()
  else if (state.on) void follow()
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
    show(`« ${track.title} » écarté, avec ce qui lui ressemble`, () => {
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
  tired.value = [...tired.value.filter((t) => t.track.id !== track.id), { track, until: Date.now() + REST }]
  show(`« ${track.title} » reviendra dans quatre semaines`, () => rested(track.id))
  advance()
  void follow()
}
const rested = (id: number) => (tired.value = tired.value.filter((t) => t.track.id !== id))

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
  station.value = { ...emptyStation(), seeds: before.seeds }
  show('Avis effacés, les titres de départ sont gardés', () => (station.value = before))
  if (state.on) void follow()
}

// Ce que l'écoute dit d'un titre, faute d'avis : laissé jusqu'au bout, ou passé.
full.onLeave((id, how) => {
  const track = current.value
  if (!track || track.id !== id) return
  if (deduced(verdict.value)) note(track, how)
  starved = !full.next.value
  if (starved) void follow()
})
watch(
  () => full.state.track?.id,
  (id) => {
    if (!state.on) return
    if (!id || !given.has(id)) return stop() // fermé, ou autre chose lancé
    starved = false
    const track = given.get(id)!
    station.value.played = [...station.value.played.filter((t) => t.id !== id), track].slice(-MAX_PLAYED)
    if (coming.value.length <= LOW && !state.loading) void follow()
  },
)

export const useRadio = () => ({
  station, tired, state: readonly(state), current, verdict, coming,
  start, stop, begin, addSeed, removeSeed, judge, tire, rested, forget, restart, retry: follow,
})
