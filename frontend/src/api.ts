import type { StreamEvent, Suggestion } from './types'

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

export const previewUrl = (id: number) => `/api/preview/${id}`

/** Ouvre le flux de résultats. Renvoie une fonction pour l'interrompre. */
export function streamSimilar(
  id: number,
  refresh: boolean,
  onEvent: (event: StreamEvent) => void,
): () => void {
  const source = new EventSource(`/api/similar/stream?track_id=${id}${refresh ? '&refresh=true' : ''}`)
  source.onmessage = (message) => {
    const event = JSON.parse(message.data) as StreamEvent
    if (event.type === 'done' || event.type === 'failure') source.close()
    onEvent(event)
  }
  source.onerror = () => {
    source.close()
    onEvent({ type: 'failure', retry: true, message: 'La connexion au serveur a été perdue. Vérifie qu’il tourne toujours, puis réessaie.' })
  }
  return () => source.close()
}
