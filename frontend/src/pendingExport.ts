import type { Saved } from './useLibrary'

export type ExportTrack = Pick<Saved, 'id' | 'title' | 'artist' | 'isrc'>

/** Ce qu'une page propose d'exporter. `pick` : laisser choisir combien de titres envoyer. */
export interface ExportRequest {
  name: string
  tracks: ExportTrack[]
  pick?: boolean
}

/** Export mis en attente le temps d'une autorisation. Propre à l'onglet, et lu une seule fois. */
export interface Pending {
  service: string
  name: string
  tracks: ExportTrack[]
}
const KEY = 'music-finder:export'

export function keepPending(pending: Pending) {
  try {
    sessionStorage.setItem(KEY, JSON.stringify(pending))
  } catch {
    // Stockage interdit : au retour, il suffira de relancer l'export.
  }
}

export function takePending(): Pending | null {
  try {
    const value = JSON.parse(sessionStorage.getItem(KEY) ?? 'null') as Pending | null
    sessionStorage.removeItem(KEY)
    return value && typeof value.service === 'string' && typeof value.name === 'string' && Array.isArray(value.tracks) ? value : null
  } catch {
    return null
  }
}
