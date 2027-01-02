import { computed, nextTick, reactive, readonly, ref, watch } from 'vue'
import { ApiError, fetchFull, fetchServices, fetchVideos, type FullSources, type OtherSources } from './api'
import { deezer } from './full/deezer'
import { within, type Driver, type Listener } from './full/driver'
import { spotify } from './full/spotify'
import { youtube } from './full/youtube'
import { youtubeFrame } from './full/youtube-frame'
import { load, save } from './storage'
import type { Playable } from './types'
import { usePlayer } from './usePlayer'

/** Écoute des titres en entier, dans le lecteur officiel d'un service. */
export const SERVICES = {
  youtube: {
    name: 'YouTube',
    // La petite fenêtre a son propre document : le lecteur y vit dans une page à lui.
    create: (host: HTMLElement, listener: Listener) => (host.ownerDocument === document ? youtube : youtubeFrame)(host, listener),
  },
  spotify: { name: 'Spotify', create: spotify },
  deezer: { name: 'Deezer', create: deezer },
} as const
export type Service = keyof typeof SERVICES
const ORDER: Service[] = ['youtube', 'spotify', 'deezer']
/** Services où une écoute peut s'enchaîner : Deezer ne dit pas quand un titre finit. */
export type MainService = 'youtube' | 'spotify'

export interface Listened {
  track: Playable
  time: number
  duration: number
}
const MAX_HISTORY = 12
const MAX_QUEUE = 80
const HEARD = 5 // secondes d'écoute avant qu'un titre entre dans l'historique
const PREVIEW = 31 // durée maximale d'un aperçu
const MAX_OWN_VIDEOS = 300

const isService = (v: unknown): v is Service => ORDER.includes(v as Service)
const isServices = (v: unknown): v is Service[] => Array.isArray(v) && v.every(isService)
const isHistory = (v: unknown): v is Listened[] =>
  Array.isArray(v) &&
  v.every((e: Listened | null) => !!e && Number.isSafeInteger(e.track?.id) && typeof e.track.title === 'string' && typeof e.time === 'number' && typeof e.duration === 'number')
const isVideos = (v: unknown): v is [number, string][] =>
  Array.isArray(v) && v.every((e) => Array.isArray(e) && typeof e[0] === 'number' && /^[\w-]{11}$/.test(String(e[1])))

/** Services que l'utilisateur a acceptés de charger : aucun ne l'est avant. */
const accepted = ref<Service[]>(load('ecoute-accord', isServices, []))
const preferred = ref<Service | null>(load('ecoute-service', (v): v is Service | null => v === null || isService(v), null))
const history = ref<Listened[]>(load('ecoutes', isHistory, []))
const isQueue = (v: unknown): v is Playable[] =>
  Array.isArray(v) && v.every((t: Playable | null) => !!t && Number.isSafeInteger(t.id) && typeof t.title === 'string')
/** Dernière liste écoutée, pour reprendre avec la suite. */
const lastQueue = ref<Playable[]>(load('ecoute-file', isQueue, []))
/** Vidéos que YouTube a refusé de jouer ici, avec la date : inutile de les proposer de nouveau avant une semaine. */
const isRefused = (v: unknown): v is [string, number][] => Array.isArray(v) && v.every((e) => Array.isArray(e) && typeof e[0] === 'string' && typeof e[1] === 'number')
const refused = ref(new Map(load('ecoute-refus', isRefused, []).filter(([, at]) => Date.now() - at < 7 * 86_400_000)))
const ownVideos = ref(new Map(load('ecoute-videos', isVideos, [])))
/** Écoute continue sans aperçus : les titres sans vidéo entière sont passés. */
const onlyWhole = ref(load('ecoute-entiers', (v): v is boolean => typeof v === 'boolean', true))
/**
 * Service d'une écoute continue, ou null si les titres peuvent venir de plusieurs. Avec Spotify, un titre absent est
 * passé et jamais remplacé par une vidéo : ses règles interdisent de mêler ses titres à ceux d'un autre service.
 */
const only = computed<MainService | null>(() => (preferred.value === 'spotify' ? 'spotify' : onlyWhole.value ? 'youtube' : null))
watch(onlyWhole, (value) => save('ecoute-entiers', value))
watch(accepted, (value) => save('ecoute-accord', value))
watch(preferred, (value) => save('ecoute-service', value))
watch(history, (value) => save('ecoutes', value))
watch(lastQueue, (value) => save('ecoute-file', value))
watch(refused, (value) => save('ecoute-refus', [...value].slice(-MAX_OWN_VIDEOS)), { deep: true })
watch(ownVideos, (value) => save('ecoute-videos', [...value].slice(-MAX_OWN_VIDEOS)))

const state = reactive({
  track: null as Playable | null,
  queue: [] as Playable[],
  service: null as Service | null,
  sources: null as FullSources | null,
  phase: 'idle' as 'idle' | 'searching' | 'asking' | 'playing' | 'failed',
  message: '',
  /** Fin de liste faute de vidéos entières : les extraits restent possibles. */
  exhausted: false,
  playing: false,
  /** Lecteur affiché, mais qui ne démarre pas : il attend peut-être un clic sur son propre bouton. */
  stalled: false,
  /** Lecteur en cours de chargement : rien n'est encore à l'écran. */
  waking: false,
  /** Extrait de 30 secondes terminé : l'écoute attend qu'on choisisse comment continuer. */
  cut: false,
  /** Replié : arrêté et masqué. Un lecteur YouTube n'a pas le droit de jouer sans être visible. */
  folded: false,
  time: 0,
  duration: 0,
})

/** Titres dont on sait qu'ils n'ont pas de vidéo entière. */
const withoutVideo = reactive(new Set<number>())

/** Titres passés par l'enchaînement : le service écouté ne les a pas. */
const passed = reactive(new Set<number>())
watch(only, () => (passed.clear(), missed.clear(), (excerptsOk = false)), { flush: 'sync' })
let excerptsOk = false // extraits enchaînés à la demande : vaut pour cette écoute, sans toucher au réglage

/** Identifiants chez Spotify et Deezer, pour les titres où ils sont connus avec certitude. */
const others = reactive(new Map<number, OtherSources>())
/** Titres Spotify indiqués par l'utilisateur. Ils l'emportent sur ce que l'on a trouvé. */
const isLinks = (v: unknown): v is [number, string][] =>
  Array.isArray(v) && v.every((e) => Array.isArray(e) && typeof e[0] === 'number' && /^[A-Za-z0-9]{22}$/.test(String(e[1])))
const ownSpotify = reactive(new Map(load('ecoute-spotify', isLinks, [])))
function know(id: number, found: OtherSources) {
  others.set(id, { ...found, spotify: ownSpotify.get(id) ?? found.spotify })
}
for (const id of ownSpotify.keys()) know(id, { spotify: null, deezer: id < 5e14 ? id : null }) // au-delà, des titres que Deezer n'a pas
/** Vrai si l'on sait que l'écoute en cours ne pourra pas jouer ce titre. */
const lacking = (id: number): boolean => {
  if (only.value === 'spotify') return others.get(id)?.spotify === null || passed.has(id)
  return !!only.value && (withoutVideo.has(id) || passed.has(id)) && !ownVideos.value.has(id)
}

const index = computed(() => state.queue.findIndex((t) => t.id === state.track?.id))
const next = computed(() => (index.value >= 0 ? (state.queue[index.value + 1] ?? null) : null))
/** Titre annoncé : ceux que l'on sait absents seront passés. */
const upcoming = computed(() => (only.value && index.value >= 0 ? (state.queue.slice(index.value + 1).find((t) => !lacking(t.id)) ?? null) : next.value))
/** Ceux que l'on sait absents ne comptent pas : y revenir arrêterait l'écoute. */
const previous = computed(() => state.queue.slice(0, Math.max(0, index.value)).reverse().find((t) => !lacking(t.id)) ?? null)

let host: HTMLElement | null = null // fourni par le composant FullPlayer
/** Lecteur en place, ou en cours de création. Un seul à la fois, dans son propre cadre. */
interface Slot {
  service: Service
  box: HTMLElement
  created: Promise<Driver>
  driver: Driver | null
  spoke: boolean // a déjà répondu : il n'a plus à se charger
  played: boolean // a déjà joué sans qu'on y touche : s'il ne démarre plus, c'est le titre qui coince
}
let slot: Slot | null = null
const driver = () => slot?.driver
let opened = 0 // demande dont le titre a été ouvert dans le lecteur
let awaiting = false // titre ouvert, pas encore démarré : ce qui arrive concerne le précédent
let watchdog: ReturnType<typeof setTimeout> | undefined
const down = new Map<Service, number>() // services muets, et jusqu'à quand on les évite
const AVOID = 120_000
let strikes = 0 // échecs passagers d'affilée : au-delà de deux, c'est le service qui est en cause
const isDown = (service: Service) => (down.get(service) ?? 0) > Date.now()
const STALL = 12 // secondes avant de dire qu'un lecteur affiché attend un clic
let stall: ReturnType<typeof setTimeout> | undefined
let jumped = false // un titre vient d'être passé parce qu'il ne démarrait pas
const SILENCE = 15 // secondes sans nouvelles avant de passer à un autre service
const HUSH = 6 // la même attente, pour un lecteur déjà chargé : il répond d'ordinaire aussitôt
const AGAIN = [1, 4, 10, 20, 40, 60, 60, 60, 60, 60] // secondes avant chaque nouvel essai, quand un service ne répond pas
let attempts = 0 // essais depuis la dernière lecture
let again: ReturnType<typeof setTimeout> | undefined
let run = 0 // une demande plus récente rend caduques les réponses des précédentes
let resumeAt = 0
let chained: 1 | -1 | 0 = 0 // titre arrivé par enchaînement, et non choisi
const tried = ref(new Set<string>()) // vidéos qui ont échoué pour ce titre
const found = new Map<number, Promise<FullSources>>()

const excerpts = usePlayer()
// Un seul son à la fois : un extrait lancé met le titre entier en pause.
watch(
  () => excerpts.state.playing || excerpts.state.loading,
  (on) => {
    if (on && state.track) fold()
  },
)

/** Sources d'un titre, demandées une seule fois. */
function lookup(id: number): Promise<FullSources> {
  const known = found.get(id)
  if (known) return known
  const asked = fetchFull(id)
  found.set(id, asked)
  // Réponse partielle ou en échec : elle sera redemandée.
  asked.then((sources) => {
    if (sources.complete === false) return void found.delete(id)
    if (!sources.youtube.length) withoutVideo.add(id)
    if (sources.identified) know(id, { spotify: sources.spotify, deezer: sources.deezer })
  }, () => found.delete(id))
  return asked
}

/** Demande à quels titres correspondent ces numéros chez Spotify et Deezer. Sans réponse sûre, un titre reste inconnu. */
async function identify(ids: number[]) {
  const unknown = ids.filter((id) => !others.has(id))
  for (let at = 0; at < unknown.length; at += 12) {
    const answer = await fetchServices(unknown.slice(at, at + 12))
    for (const [id, { identified, ...found }] of Object.entries(answer)) if (identified) know(Number(id), found)
  }
}
/** Sources d'un titre, avec ses identifiants ailleurs s'ils sont connus. Un titre du mode infini arrive avec sa seule vidéo. */
const gathered = (id: number, sources: FullSources): FullSources => ({ ...sources, ...others.get(id) })

const video = () => {
  const own = state.track && ownVideos.value.get(state.track.id)
  return [...(own ? [own] : []), ...(state.sources?.youtube ?? [])].find((id) => !tried.value.has(id) && (id === own || !refused.value.has(id))) ?? null
}
/** Identifiant du titre chez un service, ou null s'il n'y est pas. */
const idFor = (service: Service): string | null => {
  if (!state.sources) return null
  if (service === 'youtube') return video()
  if (service === 'spotify') return state.sources.spotify
  return state.sources.deezer ? String(state.sources.deezer) : null
}
const available = computed(() => ORDER.filter((service) => !!idFor(service)))

/** Écoute un titre en entier. `list` : ce qui suivra. `following` : sens de l'enchaînement, s'il n'a pas été choisi. */
async function listen(track: Playable, list: Playable[] = [track], at = 0, following: 1 | -1 | 0 = 0) {
  remember() // où en était le titre que l'on quitte
  const mine = ++run
  clearTimeout(watchdog)
  clearTimeout(again)
  // Réduit entre-temps, ou extrait lancé : le titre suivant attend qu'on rouvre le lecteur.
  const waiting = !!following && state.folded
  if (!following) {
    missed.clear()
    excerptsOk = false
  }
  place = { id: track.id, time: at }
  if (excerpts.state.track && !waiting) excerpts.close()
  // Déjà finie, elle n'a pas à être arrêtée : page cachée, cet ordre arriverait en retard, sur la suivante.
  if (state.playing || awaiting) driver()?.pause()
  tried.value = new Set()
  resumeAt = at
  chained = following
  Object.assign(state, {
    track,
    queue: list.some((t) => t.id === track.id) ? [...list] : [track, ...list],
    sources: null, phase: 'searching', message: '', exhausted: false, cut: false, playing: false, folded: waiting, time: at, duration: 0,
  })
  try {
    let trouble: unknown
    if (preferred.value && preferred.value !== 'youtube') await identify([track.id]).catch((error: unknown) => (trouble = error))
    if (mine !== run) return
    // Spotify a le titre : il part sans attendre qu'on ait cherché sa vidéo.
    const quick = preferred.value === 'spotify' && !!others.get(track.id)?.spotify
    const asked = lookup(track.id)
    const absent = !!following && only.value === 'spotify' && others.get(track.id)?.spotify === null
    const sources = quick || absent ? { youtube: [], spotify: null, deezer: null } : await asked
    if (mine !== run) return
    state.sources = gathered(track.id, sources)
    void fill(track.id, asked)
    if (following && only.value === 'spotify' && !others.has(track.id)) return unmatched(trouble)
    if (following && only.value) {
      down.delete(only.value) // rien d'autre ne convient ici : un raté passé ne condamne pas ce titre
      return idFor(only.value) ? start(only.value, takeMissed()) : void seek(following)
    }
    // Pendant un enchaînement, on passe un titre qui demanderait un nouvel accord : l'écoute s'arrêterait.
    if (following && accepted.value.length && !accepted.value.includes(pick()!)) {
      if (following > 0 ? next.value : previous.value) return step(following)
      return fail('Plus aucun titre de la liste ne peut se lire sans un nouvel accord.')
    }
  } catch (error) {
    if (mine !== run) return
    if (following && only.value === 'spotify') return unmatched(error)
    fail(error instanceof ApiError ? error.message : 'Le serveur ne répond pas.')
    return
  }
  start()
}

/** Complète ce que l'on sait du titre en cours : sa vidéo, et ses identifiants ailleurs. */
async function fill(id: number, asked: Promise<FullSources>) {
  const mine = run
  const update = (sources: FullSources) => mine === run && state.sources && (state.sources = gathered(id, sources))
  try {
    const sources = await asked
    update(sources)
    // Un titre du mode infini arrive avec sa seule vidéo. Ailleurs, le serveur a déjà cherché.
    if (sources.identified !== undefined) return
    await identify([id])
    update(sources)
  } catch {
    // Le titre joue déjà : tant pis pour les autres services.
  }
}

/** Titres passés faute d'être sur Spotify, à annoncer avec le prochain qui joue. */
const missed = new Map<number, string>()
function takeMissed(): string {
  const [first] = missed.values()
  const count = missed.size
  missed.clear()
  if (!count) return ''
  return count > 1 ? `${count} titres introuvables sur Spotify : passés.` : `« ${first} » est introuvable sur Spotify : passé.`
}

const known = new Map<number, string[]>() // vidéos déjà demandées par groupes

let hunt = 0 // recherche en cours dans la liste : un titre lancé entre-temps l'annule
/** Prochain titre de la liste que le service écouté peut jouer en entier, cherché par groupes. */
async function seek(direction: 1 | -1) {
  const mine = run
  const current = ++hunt
  const spotify = only.value === 'spotify'
  const rest = direction > 0 ? state.queue.slice(index.value + 1) : state.queue.slice(0, Math.max(0, index.value)).reverse()
  state.message = spotify ? 'Recherche du prochain titre présent sur Spotify' : 'Recherche du prochain titre avec une vidéo entière'
  const ask = async (ids: number[]) => {
    if (spotify) return identify(ids)
    const unknown = ids.filter((id) => !known.has(id))
    if (unknown.length) for (const [id, videos] of Object.entries(await fetchVideos(unknown))) known.set(Number(id), videos)
  }
  const usable = (id: number) =>
    spotify ? !!others.get(id)?.spotify : ownVideos.value.has(id) || !!known.get(id)?.some((found) => !refused.value.has(found))
  for (let at = 0; at < rest.length; at += 12) {
    const group = rest.slice(at, at + 12)
    const problem = await ask(group.map((t) => t.id)).then(() => null, (error: unknown) => error)
    if (mine !== run || current !== hunt) return
    if (problem && !spotify) return fail(problem instanceof ApiError ? problem.message : 'Le serveur ne répond pas.')
    const target = group.find((t) => usable(t.id))
    const without = group.slice(0, target ? group.indexOf(target) : undefined)
    // Correspondance en panne : ces titres sont peut-être sur Spotify, on ne les écarte pas.
    if (spotify && without.some((t) => !others.has(t.id))) return unmatched(problem)
    for (const t of without) passed.add(t.id)
    if (spotify) for (const t of [state.track!, ...without]) missed.set(t.id, t.title)
    if (target) return void listen(target as Playable, state.queue as Playable[], 0, direction)
  }
  if (spotify && state.track) missed.set(state.track.id, state.track.title)
  const which = direction > 0 ? 'Plus aucun titre de la liste' : 'Aucun des titres précédents'
  fail(`${which} n’a ${spotify ? 'été trouvé sur Spotify' : 'de vidéo entière connue'}.`)
  state.exhausted = true
}

/** Spotify ne donne que 30 secondes à qui n'est pas connecté chez lui. */
const shortened = () => state.service === 'spotify' && state.duration > 0 && state.duration < PREVIEW
const isPreview = () => state.phase === 'playing' && shortened()

/** Le service que l'utilisateur préfère, sinon le premier qui a le titre. Un service muet passe en dernier. */
function pick(wanted = preferred.value): Service | undefined {
  const possible = ORDER.filter((s) => !!idFor(s))
  const alive = possible.filter((s) => !isDown(s))
  return wanted && alive.includes(wanted) ? wanted : (alive[0] ?? possible[0])
}

function start(wanted?: Service, message = '') {
  clearTimeout(watchdog)
  settle()
  hunt++
  state.exhausted = false
  const service = wanted ?? pick()
  if (!service) return fail('Ce titre n’est disponible en entier sur aucun service.')
  if (!message && !wanted && preferred.value === 'spotify' && service !== 'spotify' && !idFor('spotify')) {
    const sure = others.has(state.track!.id)
    message = `Titre introuvable sur Spotify${sure ? '' : ' pour le moment'} : voici ${SERVICES[service].name}.`
  }
  state.service = service
  if (!accepted.value.includes(service)) {
    driver()?.pause()
    Object.assign(state, { phase: 'asking', message, playing: false })
    return
  }
  void drive(service, message)
}

/** Ouvre le titre courant chez un service. Replié, le titre attend : il partira quand on le rouvrira. */
async function drive(service: Service, message = '') {
  const mine = run
  Object.assign(state, { phase: 'playing', message })
  await nextTick() // le composant vient peut-être d'apparaître
  if (!host || mine !== run || state.folded) return
  if (slot?.service !== service) {
    release()
    const box = host.appendChild(document.createElement('div'))
    const fresh: Slot = { service, box, driver: null, spoke: false, played: false, created: within(SERVICES[service].create(box, listener(box)), SILENCE) }
    fresh.created.then((made) => {
      if (slot === fresh) fresh.driver = made
      else made.destroy() // remplacé pendant sa création
    }, () => undefined)
    slot = fresh
    state.waking = true
  }
  const current = slot
  try {
    await current.created
  } catch {
    if (slot === current) release()
    if (mine === run && state.service === service) silent(service)
    return
  }
  // Pendant la création, on a pu changer de titre, de service, ou replier.
  const id = idFor(service)
  if (slot !== current || mine !== run || state.service !== service || state.phase !== 'playing' || state.folded || !id) return
  opened = run
  awaiting = true
  clearTimeout(watchdog)
  watchdog = setTimeout(() => slot === current && silent(service), (current.spoke ? HUSH : SILENCE) * 1000)
  current.driver?.open(id, resumeAt)
  settle()
  if (current.spoke) expectStart()
  remember()
  prepareNext()
}

/** Le lecteur est affiché : s'il ne joue pas bientôt, il faudra un geste. */
function expectStart() {
  if (awaiting && !stall && !state.folded && slot?.service === 'spotify') stall = setTimeout(stuck, STALL * 1000)
}
function settle() {
  clearTimeout(stall)
  stall = undefined
  state.stalled = false
}
/** Spotify est affiché mais ne joue pas : navigateur qui exige un clic, ou titre interdit dans ce pays. */
function stuck() {
  stall = undefined
  if (!awaiting || opened !== run || state.phase !== 'playing' || state.folded) return
  const beyond = chained < 0 ? previous.value : next.value
  // Un seul titre passé ainsi : si le suivant ne part pas non plus, c'est le navigateur qui attend un geste.
  if (slot?.played && !jumped && chained && beyond) {
    jumped = true
    return step(chained)
  }
  state.stalled = true
}

/** `box` désigne le lecteur : un lecteur remplacé n'est plus écouté. */
const listener = (box: HTMLElement): Listener => {
  const heard = () => {
    if (slot?.box !== box || !state.track) return false
    slot.spoke = true
    state.waking = false
    clearTimeout(watchdog)
    expectStart()
    return true
  }
  return {
    alive: () => void heard(),
    playing(on) {
      if (!heard()) return
      // Replié, en erreur ou en recherche : le lecteur est masqué, il n'a pas le droit de jouer.
      if (on && (state.folded || state.phase !== 'playing' || opened !== run)) return driver()?.pause()
      if (on) {
        awaiting = false
        strikes = attempts = 0
        if (!state.stalled) slot!.played = true
        jumped = false
        state.cut = false
        settle()
      }
      if (awaiting) return
      state.playing = on
      if (on && excerpts.state.playing) excerpts.resume()
      if (!on) remember()
    },
    progress(time, duration) {
      // En attente, c'est encore la vidéo précédente : un lecteur planté la répète sans fin.
      if (awaiting || opened !== run || !heard()) return
      const before = state.time
      Object.assign(state, { time, duration })
      if (state.service === 'spotify' && duration) excerpt.value = duration < PREVIEW
      if (Math.floor(time / 15) !== Math.floor(before / 15)) remember()
    },
    ended() {
      if (!heard() || awaiting || opened !== run) return
      state.playing = false
      // Fin d'un aperçu de 30 secondes : on reste sur le titre, avec l'explication à l'écran.
      if (onlyWhole.value && !excerptsOk && isPreview()) return void (state.cut = true)
      finish()
    },
    failed(gone) {
      if (!heard() || opened !== run) return
      const id = slot!.service === 'youtube' && video()
      if (id && gone) refused.value.set(id, Date.now())
      if (!id) return silent(slot!.service) // Spotify n'a pas pu se charger : ses autres titres n'iraient pas mieux
      tried.value.add(id)
      if (!gone && ++strikes >= 3) return silent(slot!.service)
      fallback(slot!.service)
    },
  }
}

/** Titre terminé : au suivant. */
function finish() {
  state.time = 0
  remember()
  if (state.track) leaving(state.track.id, 'fini')
  step(1)
}
/** Accepte d'enchaîner les extraits de 30 secondes, et passe au suivant. */
function chainExcerpts() {
  excerptsOk = true
  state.cut = false
  finish()
}

/** Service bloqué ou muet : ses autres titres n'iraient pas mieux. On l'évite un moment. */
function silent(service: Service) {
  down.set(service, Date.now() + AVOID)
  opened = 0
  strikes = 0
  release() // un lecteur resté muet ne se réveille pas : le prochain essai en créera un neuf
  // Un seul service pour toute l'écoute : parcourir la liste ne servirait à rien.
  if (chained && only.value) return later(service)
  relay(service)
}

/** Titre refusé par un service : une autre vidéo, puis le titre suivant ou un autre service. */
function fallback(service: Service) {
  opened = 0
  if (service === 'youtube' && video() && !isDown('youtube')) return void drive('youtube')
  relay(service)
}

function relay(service: Service) {
  const other = ORDER.find((s) => s !== service && !isDown(s) && !!idFor(s))
  // Vidéo refusée pendant un enchaînement : le titre suivant plutôt qu'un aperçu ou une demande d'accord.
  const beyond = chained < 0 ? previous.value : next.value
  if (chained && beyond && !isDown(service) && (only.value || (other && !accepted.value.includes(other)))) return step(chained)
  if (!other) return later(service)
  start(other, `${SERVICES[service].name} ne peut pas lire ce titre ici : voici ${SERVICES[other].name}.`)
}

/** Service muet : on réessaie tout seul, de moins en moins souvent, tant que rien d'autre n'est demandé. */
function later(service: Service) {
  waitAndRetry(`${SERVICES[service].name} ne répond pas pour le moment.`)
}
/** On ne sait pas quels titres sont sur Spotify : on attend, sans en écarter aucun. */
function unmatched(problem?: unknown) {
  const busy = problem instanceof ApiError && problem.status === 429
  waitAndRetry(busy ? problem.message : 'Impossible de retrouver les titres sur Spotify pour le moment.', busy ? 60 : 0)
  matching = true
  state.service = 'spotify'
}
function waitAndRetry(message: string, least = 0) {
  const wait = AGAIN[attempts]
  matching = false
  clearTimeout(again)
  fail(`${message}${wait ? ' Nouvel essai automatique.' : ''}`)
  if (wait) again = setTimeout(tryAgain, Math.max(wait, least) * 1000)
}
let matching = false // c'est la correspondance qui manque, pas un titre qui coince
function tryAgain() {
  clearTimeout(again)
  if (state.phase !== 'failed' || state.folded || !state.track) return
  attempts++
  // Deux essais sur ce titre, puis le suivant : c'est peut-être lui qui coince.
  if (attempts === 3 && !matching && chained && (chained < 0 ? previous.value : next.value)) return step(chained)
  retry()
}
// De retour en ligne ou sur la page : inutile d'attendre la fin du délai.
const hasten = () => {
  if ((attempts || matching) && state.phase === 'failed' && document.visibilityState === 'visible') tryAgain()
}
window.addEventListener('online', hasten)
document.addEventListener('visibilitychange', hasten)

function fail(message: string) {
  settle()
  driver()?.pause()
  Object.assign(state, { phase: 'failed', message, playing: false })
}

function release() {
  clearTimeout(watchdog)
  const old = slot
  state.waking = excerpt.value = false
  slot = null // d'abord : ce que dit un lecteur qui se ferme ne compte plus
  old?.driver?.destroy()
  old?.box.remove()
}

/**
 * Ouvre Spotify dans une fenêtre liée à la nôtre, pour que son lecteur intégré reconnaisse le compte. Firefox cache la
 * connexion aux lecteurs intégrés. Il la montre, trente jours, à un service que le site a ouvert lui-même et où l'on a
 * cliqué : d'où le lien gardé entre les fenêtres, et le clic demandé. Sans cela, chaque titre retombe en extrait.
 * https://developer.mozilla.org/docs/Web/Privacy/Guides/State_Partitioning
 */
function openSpotify() {
  const opened = window.open('https://open.spotify.com/', 'spotify')
  if (!opened) return // bloquée par le navigateur, qui le signale lui-même
  const back = () => {
    clearInterval(closed)
    window.removeEventListener('focus', back)
    // Le lecteur en place a été chargé sans la connexion : il en faut un neuf.
    if (slot?.service !== 'spotify' || !(excerpt.value || state.cut)) return
    release()
    state.cut = false
    resumeAt = place.id === state.track?.id ? place.time : 0
    Object.assign(state, { time: resumeAt, duration: 0, playing: false })
    if (state.phase === 'playing' && !state.folded) void drive('spotify')
  }
  const closed = setInterval(() => opened.closed && back(), 500)
  window.addEventListener('focus', back)
}

function accept() {
  if (!state.service) return
  accepted.value = [...new Set([...accepted.value, state.service])]
  void drive(state.service)
}

let place = { id: 0, time: 0 } // où en était le vrai titre, avant un extrait
/** Change de service, et s'en souvient pour les titres suivants. Deezer, qui ne s'enchaîne pas, ne remplace pas Spotify. */
function choose(service: Service) {
  // Un aperçu est pris au milieu du titre : sa position ne vaut pas ailleurs. On revient à celle d'avant lui.
  const id = state.track?.id ?? 0
  remember()
  if (!shortened() && state.service !== 'deezer' && state.time) place = { id, time: state.time }
  resumeAt = service !== 'deezer' && place.id === id ? place.time : 0
  Object.assign(state, { time: resumeAt, duration: 0 })
  if (service !== 'deezer' || preferred.value !== 'spotify') preferred.value = service
  state.cut = false
  down.delete(service) // demandé exprès : on lui redonne sa chance
  start(service)
}

let promised = '' // annonce d'un changement de service au prochain titre
/** Service de toute l'écoute, choisi d'avance. Le titre en cours change de lecteur s'il y est, sinon le choix vaut pour la suite. */
function prefer(service: MainService) {
  if (state.message === promised) state.message = ''
  attempts = 0
  clearTimeout(again)
  if (state.track && state.service !== service && idFor(service)) return choose(service)
  preferred.value = service
  if (!state.track) return
  const { id } = state.track
  // L'écoute était arrêtée, faute de titres ou de titres entiers chez l'autre service.
  if (state.cut) return void listen(state.track as Playable, state.queue as Playable[], 0, 1)
  if (state.phase === 'searching') return void listen(state.track as Playable, state.queue as Playable[], state.time, chained)
  if (state.phase === 'failed') return retry()
  prepareNext()
  const wait = () => {
    if (state.phase === 'playing' && state.service !== service) state.message = promised = `${SERVICES[service].name} prendra la suite au prochain titre.`
  }
  if (service !== 'spotify' || others.has(id)) return void wait()
  // On ne sait pas encore si Spotify a le titre en cours : il changera de lecteur dès qu'on le saura.
  const mine = run
  const before = state.service
  identify([id]).then(() => {
    if (mine !== run || preferred.value !== 'spotify' || state.service !== before || !state.sources) return
    state.sources = gathered(id, state.sources as FullSources)
    if (idFor('spotify')) choose('spotify')
    else wait()
  }, () => undefined)
}

/** Retient la vidéo indiquée par l'utilisateur pour ce titre. */
function useVideo(id: string) {
  if (!state.track) return
  const videos = new Map(ownVideos.value)
  videos.delete(state.track.id)
  ownVideos.value = videos.set(state.track.id, id)
  tried.value.delete(id)
  down.delete('youtube')
  resumeAt = 0
  state.sources ??= { youtube: [], spotify: null, deezer: state.track.id }
  start('youtube')
}

/** Retient le titre Spotify indiqué par l'utilisateur, ou l'oublie. S'il est en cours, il part aussitôt. */
function useSpotify(id: number, link: string | null) {
  if (link) ownSpotify.set(id, link)
  else ownSpotify.delete(id)
  save('ecoute-spotify', [...ownSpotify].slice(-MAX_OWN_VIDEOS))
  passed.delete(id)
  missed.delete(id)
  found.delete(id) // ce que l'on avait trouvé, s'il faut y revenir
  others.delete(id)
  if (link) know(id, { spotify: null, deezer: id < 5e14 ? id : null })
  if (!link || state.track?.id !== id) return
  state.sources = gathered(id, (state.sources as FullSources | null) ?? { youtube: [], spotify: null, deezer: null })
  resumeAt = 0
  down.delete('spotify')
  if (slot?.service === 'spotify') release() // le lecteur tient peut-être encore le mauvais titre
  start('spotify')
}

/** Joue les extraits de la liste à la suite, quand les titres entiers manquent. */
function listenExcerpts() {
  const list = state.queue.filter((t) => t.has_preview) as Playable[]
  close()
  excerpts.playAll(list)
}

/** Nouvel essai après un échec, en oubliant ce qui n'avait pas répondu. */
function retry() {
  if (!state.track) return
  down.clear()
  passed.clear()
  known.clear()
  const accepted = excerptsOk
  void listen(state.track as Playable, state.queue as Playable[], shortened() ? place.time : state.time, chained)
  excerptsOk = accepted // c'est la même écoute
}

/** Oublie la vidéo indiquée par l'utilisateur et revient à celle d'origine. */
function forgetVideo() {
  if (!state.track) return
  const videos = new Map(ownVideos.value)
  videos.delete(state.track.id)
  ownVideos.value = videos
  resumeAt = 0
  start()
}

/** Ce que l'on fait d'un titre en le quittant : laissé jusqu'au bout, ou passé. Le mode infini s'en sert. */
type Leaving = (id: number, how: 'fini' | 'passe') => void
let leaving: Leaving = () => undefined

/** Remplace ce qui suit le titre en cours, sans le couper. */
function replaceNext(tracks: Playable[]) {
  if (!state.track) return
  const known = new Set(tracks.map((t) => t.id))
  const before = state.queue.slice(Math.max(0, index.value - MAX_QUEUE / 2), index.value).filter((t) => !known.has(t.id))
  state.queue = [...before, state.track, ...tracks.filter((t) => t.id !== state.track?.id)]
  prepareNext()
}
/** Vidéo déjà connue d'un titre : elle n'aura pas à être cherchée. */
function provide(id: number, video: string) {
  known.set(id, [video])
  withoutVideo.delete(id)
  passed.delete(id)
  if (!found.has(id)) found.set(id, Promise.resolve({ youtube: [video], spotify: null, deezer: null }))
}
/** Changement de titre demandé par l'utilisateur. */
function move(direction: 1 | -1) {
  if (direction > 0 && state.track) leaving(state.track.id, 'passe')
  step(direction)
}

function step(direction: 1 | -1) {
  const target = direction > 0 ? next.value : previous.value
  if (target) void listen(target, state.queue, 0, direction)
}

/** Prépare le titre suivant : il partira sans attendre. */
function prepareNext() {
  if (!next.value) return
  const { id } = next.value
  ;(only.value === 'spotify' ? identify([id]) : lookup(id)).catch(() => undefined)
}

function fold() {
  driver()?.pause()
  settle()
  Object.assign(state, { folded: true, playing: false })
  remember()
}
/** `play` : faux pour rouvrir un titre que l'utilisateur avait mis en pause. */
function unfold(play = true) {
  if (excerpts.state.track) excerpts.close()
  state.folded = false
  if (!play || state.phase !== 'playing' || !state.service) return
  if (opened === run && slot?.service === state.service) {
    driver()?.play()
    expectStart()
  } else void drive(state.service) // replié avant d'avoir démarré
}
/** Lecture ou pause du titre entier. */
function toggle() {
  if (!state.track) return
  if (state.folded) unfold()
  else if (state.playing) driver()?.pause()
  else driver()?.play()
}

function close() {
  remember()
  run++
  attempts = 0
  clearTimeout(again)
  settle()
  release()
  excerptsOk = false
  Object.assign(state, {
    track: null, queue: [], service: null, sources: null, phase: 'idle', message: '', exhausted: false, cut: false, playing: false, folded: false, time: 0, duration: 0,
  })
}

/** Donne au lecteur l'endroit où s'afficher. S'il jouait ailleurs, il reprend ici où il en était. */
function attach(element: HTMLElement) {
  if (host === element) return
  host = element
  if (slot) resumeAt = state.time
  else if (!moved) return
  release()
  moved = false
  if (state.phase !== 'playing' || !state.service || state.folded) return
  void drive(state.service)
}
let moved = false // le lecteur vient de perdre sa place alors qu'il jouait
function detach(element: HTMLElement) {
  if (host !== element) return // déjà installé ailleurs
  host = null
  if (slot) {
    moved = true
    resumeAt = state.time // l'autre lecteur partira d'ici
  }
  release()
  opened = 0
}

const slim = ({ id, title, artist, cover, has_preview, loudness }: Playable): Playable => ({
  id, title, artist, cover, has_preview, loudness, waveform: null,
})

/** Note où en est l'écoute, pour la reprendre plus tard. */
function remember() {
  if (!state.track || state.phase !== 'playing' || opened !== run) return
  const { id } = state.track
  const known = history.value.some((e) => e.track.id === id)
  if (isPreview() || (known && state.service === 'deezer')) return // n'écrase pas une vraie position
  // Deezer ne dit pas où il en est : on le croit. Ailleurs, un aperçu ou quelques secondes ne comptent pas.
  if (state.service !== 'deezer' && !known && state.time < HEARD) return
  if (!state.duration && (known || state.service !== 'deezer')) return // pas encore démarré : la position retenue reste bonne
  const entry: Listened = {
    track: slim(state.track),
    time: Math.floor(state.time),
    duration: Math.floor(state.duration),
  }
  history.value = [entry, ...history.value.filter((e) => e.track.id !== id)].slice(0, MAX_HISTORY)
  if (lastQueue.value.map((t) => t.id).join() !== state.queue.slice(0, MAX_QUEUE).map((t) => t.id).join()) {
    lastQueue.value = state.queue.slice(0, MAX_QUEUE).map((t) => slim(t as Playable))
  }
}
/** Reprend un titre de l'historique, suivi de la liste où il a été écouté si elle est encore connue. */
function resume({ track, time }: Listened) {
  const list = lastQueue.value.some((t) => t.id === track.id) ? lastQueue.value : history.value.map((e) => e.track)
  return listen(track, list, time)
}
window.addEventListener('pagehide', remember)

function forgetHistory() {
  const before = [history.value, lastQueue.value] as const
  history.value = []
  lastQueue.value = []
  return () => ([history.value, lastQueue.value] = before)
}
/** Retire l'accord donné aux services : ils ne seront plus chargés sans le redemander. */
function withdraw() {
  close()
  accepted.value = []
  refused.value = new Map()
  down.clear()
  preferred.value = null
}

/** Service de l'écoute continue, tel qu'on le montre : YouTube si rien n'a été choisi. */
const main = computed<MainService>(() => (preferred.value === 'spotify' ? 'spotify' : 'youtube'))
/** Spotify s'en tient aux extraits. Reste vrai d'un titre à l'autre, pour que l'explication ne clignote pas. */
const excerpt = ref(false)
const preview = computed(() => state.service === 'spotify' && excerpt.value && (state.phase === 'playing' || state.phase === 'searching'))

export const useFull = () => ({
  state: readonly(state),
  next, previous, upcoming, available, ownVideos, history, accepted, onlyWhole, main, preview, prefer, identify, lacking,
  listen, resume, retry: () => ((attempts = 0), retry()), listenExcerpts, chainExcerpts, openSpotify, withoutVideo, accept, choose, useVideo, useSpotify, ownSpotify, forgetVideo, step: move, advance: () => step(1), replaceNext, provide, fold, unfold, toggle, close, forgetHistory, withdraw,
  onLeave: (callback: Leaving) => (leaving = callback),
  attach, detach,
})
