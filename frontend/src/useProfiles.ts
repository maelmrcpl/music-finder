import { computed, ref, watch } from 'vue'
import { load, save } from './storage'
import type { Playable } from './types'

/** Profils du mode infini : chacun ses titres de départ, ses avis et ses réglages. */

/** Avis donné sur un titre. « fini » et « passe » se déduisent de l'écoute, et comptent très peu. */
export type Verdict = 'adore' | 'aime' | 'pas' | 'fini' | 'passe'
export const VERDICTS: Record<Verdict, string> = {
  adore: 'J’adore', aime: 'J’aime', pas: 'Pas pour moi', fini: 'Écouté en entier', passe: 'Passé',
}
export type Song = Pick<Playable, 'id' | 'title' | 'artist' | 'cover' | 'has_preview'> & {
  duration: number; video?: string; near?: string; discovery?: boolean
}
export type Heard = Pick<Song, 'title' | 'artist'>
export interface Opinion {
  track: Song
  verdict: Verdict
}
export const DISCOVERY = { proche: 'Proche', equilibre: 'Équilibré', decouverte: 'Découverte' } as const
/** Titres ralentis ou accélérés. */
export const SLOWED = { pareil: 'Pareil que ma musique', oui: 'Oui', non: 'Non' } as const
export const INTENSITY = { libre: 'Peu importe', tranquille: 'Tranquille', pose: 'Posé', energique: 'Énergique', fond: 'À fond' } as const
export interface Settings {
  /** À quel point aller voir ailleurs. */
  discovery: keyof typeof DISCOVERY
  /** D'abord les titres et les artistes jamais croisés. */
  fresh: boolean
  slowed: keyof typeof SLOWED
  intensity: keyof typeof INTENSITY
  /** Ne pas jouer les titres de départ : ils guident seulement la suite. */
  straight?: boolean
}
/** Ce qu'une écoute retient : d'où elle part, ce qui a plu ou non, et ce qui a déjà été joué. */
export interface Station {
  seeds: Song[]
  opinions: Opinion[]
  played: Heard[]
  settings: Settings
}
export interface Profile {
  id: string
  name: string
  /** Dernière modification : entre deux appareils, la plus récente gagne. 0 : jamais servi. */
  changed: number
  /** Supprimé, mais gardé pour l'apprendre aux autres appareils. */
  deleted?: boolean
  station: Station
}
/** Titre trop entendu, qui se repose jusqu'à `until`. */
export interface Tired {
  track: Song
  until: number
  changed: number
}
export interface Shelf {
  profiles: Profile[]
  tired: Tired[]
}

/** Choix « Sans profil ». */
export const FREE = 'libre'
export const MAX_SEEDS = 50
export const MAX_OPINIONS = 200
export const MAX_PLAYED = 300
export const MAX_PROFILES = 20
const REMEMBERED = 40 // profils envoyés au compte, supprimés compris
export const REST = 28 * 86_400_000 // un titre trop entendu revient au bout de quatre semaines

export const usual = (): Settings => ({ discovery: 'equilibre', fresh: false, slowed: 'pareil', intensity: 'libre' })
export const emptyStation = (settings: Partial<Settings> = {}): Station => ({
  seeds: [], opinions: [], played: [], settings: { ...usual(), ...settings },
})
const starters = (): Profile[] =>
  ([
    ['quotidien', 'Tous les jours', {}],
    ['jeu', 'Jeu', {}],
    ['muscu', 'Muscu', { intensity: 'fond' }],
    ['voiture', 'Voiture', {}],
    ['soiree', 'Soirée', { intensity: 'energique' }],
  ] as const).map(([id, name, settings]) => ({ id, name, changed: 0, station: emptyStation(settings) }))

const isHeard = (v: unknown): v is Heard => typeof (v as Heard | null)?.title === 'string' && typeof (v as Heard).artist === 'string'
const isSong = (v: unknown): v is Song => isHeard(v) && Number.isSafeInteger((v as Song).id)
const isOpinion = (v: unknown): v is Opinion => isSong((v as Opinion | null)?.track) && Object.hasOwn(VERDICTS, (v as Opinion).verdict)
const every = <T>(check: (v: unknown) => v is T) => (v: unknown): v is T[] => Array.isArray(v) && v.every(check)
export const isListOfHeard = every(isHeard)
const isSettings = (v: unknown): v is Settings => {
  const s = v as Settings | null
  return (
    !!s && Object.hasOwn(DISCOVERY, s.discovery) && typeof s.fresh === 'boolean' &&
    Object.hasOwn(SLOWED, s.slowed) && Object.hasOwn(INTENSITY, s.intensity) && ['undefined', 'boolean'].includes(typeof s.straight)
  )
}
const isStation = (v: unknown): v is Station => {
  const s = v as Station | null
  return !!s && every(isSong)(s.seeds) && every(isOpinion)(s.opinions) && every(isHeard)(s.played) && isSettings(s.settings)
}
const isProfile = (v: unknown): v is Profile => {
  const p = v as Profile | null
  return !!p && typeof p.id === 'string' && typeof p.name === 'string' && typeof p.changed === 'number' && isStation(p.station)
}
const isTired = (v: unknown): v is Tired => isSong((v as Tired | null)?.track) && typeof (v as Tired).until === 'number' && typeof (v as Tired).changed === 'number'
const isName = (v: unknown): v is string => typeof v === 'string'
const isSlowed = (v: unknown): v is Settings['slowed'] => typeof v === 'string' && Object.hasOwn(SLOWED, v)

/** Avec les profils de départ, s'ils manquent. */
const complete = (list: Profile[]) => [...list, ...starters().filter((s) => !list.some((p) => p.id === s.id))]
const recent = (list: Tired[]) => list.filter((t) => Math.max(t.until, t.changed + REST) > Date.now()).slice(-300)

const all = ref<Profile[]>(complete(load('profils', every(isProfile), [])))
const resting = ref<Tired[]>(recent(load('trop-entendus', every(isTired), [])))
const chosen = ref(load('profil', isName, FREE))
/** L'écoute sans profil : elle ne vit que dans cette page, jamais dans le navigateur ni dans le compte. */
const free = ref<Profile>({ id: FREE, name: 'Sans profil', changed: 0, station: emptyStation() })
/** Réglage slowed de la recherche, à part de ceux des profils. */
const slowed = ref(load('slowed', isSlowed, all.value.find((p) => p.id === chosen.value)?.station.settings.slowed ?? 'pareil'))
save('slowed', slowed.value)
watch(slowed, (value) => save('slowed', value))

const profiles = computed(() => all.value.filter((p) => !p.deleted))
const profile = computed(() => profiles.value.find((p) => p.id === chosen.value) ?? free.value)
const unsaved = computed(() => profile.value.id === FREE)
const station = computed<Station>({ get: () => profile.value.station, set: (value) => (profile.value.station = value) })
const tired = computed(() => resting.value.filter((t) => t.until > Date.now()))

// Un profil modifié ici prend la date du jour ; un profil reçu du compte garde la sienne.
const print = (p: Profile) => JSON.stringify([p.name, p.deleted, p.station])
let prints = new Map(all.value.map((p) => [p.id, print(p)]))
watch(all, (list) => {
  for (const p of list) {
    const now = print(p)
    const before = prints.get(p.id)
    prints.set(p.id, now)
    // Toujours après la version précédente : sinon, deux changements dans la même milliseconde n'en font qu'un pour le compte.
    if (before !== undefined && before !== now) p.changed = Math.max(Date.now(), p.changed + 1)
  }
  save('profils', list)
}, { deep: true, flush: 'sync' })
watch(resting, (list) => save('trop-entendus', list))
watch(chosen, (id) => save('profil', id))
// Un autre onglet a changé un profil : le garder évite d'écraser ses avis.
window.addEventListener('storage', (event) => {
  if (event.key === 'music-finder:profils') replace({ profiles: load('profils', every(isProfile), []), tired: resting.value })
  if (event.key === 'music-finder:trop-entendus') resting.value = load('trop-entendus', every(isTired), [])
})

function replace(shelf: Shelf) {
  const list = complete(shelf.profiles)
  prints = new Map(list.map((p) => [p.id, print(p)]))
  all.value = list
  resting.value = recent(shelf.tired)
}

/** Remet un profil dans un état précédent, même si on en a changé depuis. */
function restore(id: string, before: Station) {
  const found = id === FREE ? free.value : all.value.find((p) => p.id === id)
  if (found) found.station = before
}
function create(name: string, from: Partial<Station> = {}): Profile | null {
  const label = name.trim().slice(0, 40)
  if (!label || profiles.value.length >= MAX_PROFILES) return null
  const id = `p${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`
  all.value.push({ id, name: label, changed: Date.now(), station: { ...emptyStation(), ...from } })
  return all.value.at(-1)!
}
function rename(id: string, name: string) {
  const found = all.value.find((p) => p.id === id)
  if (found && name.trim()) found.name = name.trim().slice(0, 40)
}
/** Supprime un profil. Renvoie de quoi l'annuler. */
function remove(id: string): (() => void) | null {
  const found = all.value.find((p) => p.id === id)
  if (!found) return null
  const before = found.station
  Object.assign(found, { deleted: true, station: emptyStation() })
  return () => {
    const again = all.value.find((p) => p.id === id)
    if (again) Object.assign(again, { deleted: false, station: before })
  }
}

/** Ce qui part vers le compte : les profils qui ont servi, les plus récents d'abord. */
const shelf = (): Shelf => ({
  profiles: all.value.filter((p) => p.changed).sort((a, b) => b.changed - a.changed).slice(0, REMEMBERED),
  tired: resting.value,
})

/**
 * Réunit les profils d'ici et ceux du compte. Pour chacun, la version la plus récente gagne.
 * `first` : première rencontre avec ce compte. Un profil servi des deux côtés est alors gardé en double.
 */
function receive(theirs: Shelf, first: boolean) {
  const mine = all.value
  const merged = theirs.profiles.map((p) => ({ ...p }))
  for (const p of mine) {
    const other = merged.findIndex((t) => t.id === p.id)
    if (other < 0) merged.push(p)
    else if (first && p.changed && !p.deleted && !merged[other].deleted && print(p) !== print(merged[other])) {
      merged.push({ ...p, id: `${p.id.slice(0, 30)}-${p.changed.toString(36)}`, name: `${p.name.slice(0, 25)} (cet appareil)` })
    } else if (p.changed > merged[other].changed) merged[other] = p
  }
  const rested = new Map(theirs.tired.map((t) => [t.track.id, t]))
  for (const t of resting.value) if (t.changed > (rested.get(t.track.id)?.changed ?? 0)) rested.set(t.track.id, t)
  replace({ profiles: merged, tired: [...rested.values()] })
}
/** Repart de profils neufs : après une déconnexion, ou pour une autre personne. */
function clear() {
  replace({ profiles: [], tired: [] })
  free.value.station = emptyStation()
}

function rest(track: Song) {
  resting.value = recent([...resting.value.filter((t) => t.track.id !== track.id), { track, until: Date.now() + REST, changed: Date.now() }])
}
/** Laisse revenir un titre. La trace reste un temps, pour que les autres appareils l'apprennent. */
function wake(id: number) {
  resting.value = resting.value.map((t) => (t.track.id === id ? { ...t, until: 0, changed: Date.now() } : t))
}

export const useProfiles = () => ({ all, profiles, profile, unsaved, slowed, chosen, station, tired, resting, restore, create, rename, remove, shelf, receive, clear, rest, wake })
