import type { ExportTrack } from './pendingExport'
import type { StreamEvent, Suggestion } from './types'
import type { Recent, Saved } from './useLibrary'
import type { Settings, Shelf, Song } from './useProfiles'

/** Réponse d'erreur du serveur, avec un message prêt à afficher. */
export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function failure(response: Response): Promise<ApiError> {
  const body = await response.json().catch(() => ({}))
  return new ApiError(response.status, typeof body.detail === 'string' ? body.detail : 'Le serveur ne répond pas.')
}

export async function suggest(query: string, signal: AbortSignal): Promise<Suggestion[]> {
  const response = await fetch(`/api/search?q=${encodeURIComponent(query)}`, { signal })
  const body = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(typeof body.detail === 'string' ? body.detail : 'La recherche ne répond pas.')
  }
  return body.tracks
}

export interface Health {
  ok: boolean
  model: boolean
  lastfm: boolean
  sources: Record<string, { ok: boolean; error: string | null; at: number }>
}

export async function fetchHealth(): Promise<Health> {
  const response = await fetch('/api/health')
  if (!response.ok) throw new Error('Le serveur ne répond pas.')
  return response.json()
}

/** Où écouter un titre en entier : identifiants pour chaque lecteur officiel. */
export interface FullSources {
  youtube: string[]
  spotify: string | null
  deezer: number | null
  /** Faux quand une source tardait : redemander donnera peut-être mieux. */
  complete?: boolean
}
async function get<T>(url: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal })
  if (!response.ok) throw await failure(response)
  return response.json()
}
export const fetchFull = (id: number) => get<FullSources>(`/api/full/${id}`)

/** Vidéos déjà connues de plusieurs titres (12 au plus). Liste vide : on ne sait pas, ou il n'y en a pas. */
export const fetchVideos = (ids: number[]) =>
  get<Record<string, string[]>>(`/api/videos?${new URLSearchParams(ids.map((id) => ['track_id', String(id)]))}`)

export interface RadioTrack {
  id: number
  title: string
  artist: string
  cover: string
  duration: number
  has_preview: boolean
  video: string
  /** Titre de départ ou adoré dont il est le plus proche. */
  near: string
  /** Proposé pour voir plus loin que d'habitude. */
  discovery: boolean
}
/** Suite du mode infini, d'après les titres de départ et les avis. */
export async function fetchRadio(session: object): Promise<RadioTrack[]> {
  const response = await fetch('/api/radio', send('POST', session))
  if (!response.ok) throw await failure(response)
  return (await response.json()).tracks
}

export interface Playlist {
  name: string
  tracks: (Pick<RadioTrack, 'id' | 'title' | 'artist' | 'cover' | 'duration' | 'has_preview'> & { video?: string; asked: string })[]
  /** Lignes non reconnues. */
  missing: string[]
  /** Titres laissés de côté, au-delà du maximum. */
  left: number
}
/** Titres d'une playlist, d'après son lien ou une liste collée. */
export async function readPlaylist(text: string): Promise<Playlist> {
  const response = await fetch('/api/playlist', send('POST', { text }))
  if (!response.ok) throw await failure(response)
  return response.json()
}

/** Où trouver un titre ailleurs que sur YouTube. */
export type OtherSources = Pick<FullSources, 'spotify' | 'deezer'>
/** Identifiants Spotify et Deezer de plusieurs titres. `complete` : faux si une source n'a pas répondu. */
export async function fetchServices(ids: number[]): Promise<Record<string, OtherSources & { complete: boolean }>> {
  const found = {}
  for (let at = 0; at < ids.length; at += 12) {
    Object.assign(found, await get(`/api/services?${new URLSearchParams(ids.slice(at, at + 12).map((id) => ['track_id', String(id)]))}`))
  }
  return found
}

/** Vérifie une vidéo collée par l'utilisateur. */
export const checkVideo = (link: string) =>
  get<{ id: string; title: string; channel: string }>(`/api/video?url=${encodeURIComponent(link)}`)

/** Article complet sur l'artiste d'un titre, tiré de Wikipédia. */
export interface Article {
  title: string
  lang: string
  url: string
  sections: { title: string; level: number; paragraphs: string[] }[]
}
export const fetchArticle = (id: number) => get<Article>(`/api/artist/${id}`)

export const previewUrl = (id: number) => `/api/preview/${id}`

/** Ouvre le flux de résultats. Renvoie une fonction pour l'interrompre. */
export function streamSimilar(
  ids: number[],
  { refresh = false, depth = 1, slowed = 'pareil' },
  onEvent: (event: StreamEvent) => void,
): () => void {
  const query = new URLSearchParams(ids.map((id) => ['track_id', String(id)]))
  if (refresh) query.set('refresh', 'true')
  if (depth > 1) query.set('depth', String(depth))
  if (slowed !== 'pareil') query.set('slowed', slowed)
  const source = new EventSource(`/api/similar/stream?${query}`)
  source.onmessage = (message) => {
    const event = JSON.parse(message.data) as StreamEvent
    if (event.type === 'done' || event.type === 'failure') source.close()
    onEvent(event)
  }
  source.onerror = () => {
    source.close()
    onEvent({ type: 'failure', retry: true, message: 'La connexion au serveur a été perdue. Réessaie dans un instant.' })
  }
  return () => source.close()
}

export interface User {
  id: string
  email: string
  name: string
}
export interface Library {
  version: number
  selection: Saved[]
  recents: Recent[]
}

const send = (method: string, body?: object): RequestInit => ({
  method,
  headers: body && { 'Content-Type': 'application/json' },
  body: body && JSON.stringify(body),
})

export async function fetchMe(): Promise<{ available: boolean; user: User | null }> {
  const response = await fetch('/api/me')
  if (!response.ok) throw await failure(response)
  return response.json()
}

export async function logout(): Promise<void> {
  const response = await fetch('/api/logout', send('POST'))
  if (!response.ok) throw await failure(response)
}

export async function deleteAccount(): Promise<void> {
  const response = await fetch('/api/me', send('DELETE'))
  if (!response.ok) throw await failure(response)
}

export async function fetchLibrary(): Promise<Library> {
  const response = await fetch('/api/library')
  if (!response.ok) throw await failure(response)
  return response.json()
}

/** Enregistre par-dessus `version`. Renvoie le contenu en place si un autre appareil l'a changé entre-temps. */
export async function saveLibrary(library: Library): Promise<Library | null> {
  const response = await fetch('/api/library', send('PUT', library))
  if (response.status === 409) return response.json()
  if (!response.ok) throw await failure(response)
  return null
}

export interface Profiles extends Shelf {
  version: number
}
export async function fetchProfiles(): Promise<Profiles> {
  const response = await fetch('/api/profiles')
  if (!response.ok) throw await failure(response)
  return response.json()
}

/** Comme `saveLibrary`, pour les profils du mode infini. */
export async function saveProfiles(profiles: Profiles): Promise<Profiles | null> {
  const response = await fetch('/api/profiles', send('PUT', profiles))
  if (response.status === 409) return response.json()
  if (!response.ok) throw await failure(response)
  return null
}

/** Page d'autorisation d'un service, puis retour à l'adresse actuelle. `invitation` : code de parrainage reçu. */
export const connectUrl = (service: string, invitation = '') =>
  `/api/connect/${service}?then=${encodeURIComponent(location.pathname + location.search)}${invitation && `&parrain=${encodeURIComponent(invitation)}`}`

/** Contenu d'un lien de partage. */
export interface Share {
  kind: 'selection' | 'radio'
  name: string
  tracks: Pick<Song, 'id' | 'title' | 'artist' | 'cover' | 'duration' | 'has_preview' | 'video'>[]
  settings: Settings | null
}
export async function createShare(share: Share): Promise<string> {
  const response = await fetch('/api/share', send('POST', share))
  if (!response.ok) throw await failure(response)
  return (await response.json()).id
}
export async function fetchShare(id: string): Promise<Share> {
  const response = await fetch(`/api/share/${id}`)
  if (!response.ok) throw await failure(response)
  return response.json()
}

/** Code de parrainage, et nombre de comptes créés avec lui. */
export async function fetchInvitation(): Promise<{ code: string; count: number }> {
  const response = await fetch('/api/invitation')
  if (!response.ok) throw await failure(response)
  return response.json()
}

/** Services où l'on peut créer une playlist directement, avec ou sans autorisation déjà donnée. */
export async function fetchExportServices(): Promise<Record<string, { connected: boolean }>> {
  const response = await fetch('/api/export')
  if (!response.ok) throw await failure(response)
  return response.json()
}

export type ExportEvent =
  | { type: 'progress'; stage: 'match' | 'add'; done: number; total: number }
  | { type: 'done'; url: string; added: number; missing: number[]; note: string }
  | { type: 'failure'; message: string; reconnect: boolean }

/** Crée une playlist, en signalant chaque étape. */
export async function exportPlaylist(
  service: string,
  name: string,
  tracks: ExportTrack[],
  onEvent: (event: ExportEvent) => void,
): Promise<void> {
  const response = await fetch(`/api/export/${service}`, send('POST', { name, tracks }))
  if (!response.ok) throw await failure(response)
  const reader = response.body!.getReader()
  const decoder = new TextDecoder()
  let pending = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) return
    const lines = (pending + decoder.decode(value, { stream: true })).split('\n')
    pending = lines.pop() ?? ''
    for (const line of lines) onEvent(JSON.parse(line) as ExportEvent)
  }
}
