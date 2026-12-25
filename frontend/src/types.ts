export const CRITERIA = ['tempo', 'harmony', 'mood', 'texture', 'culture'] as const
export type Criterion = (typeof CRITERIA)[number]
export type Weights = Record<Criterion, number>

export interface CriterionResult {
  score: number
  confidence: number
  text: string
  tags?: string[]
}

export const MOODS = [
  'energy',
  'danceability',
  'valence',
  'acousticness',
  'instrumentalness',
  'speechiness',
] as const
export type Mood = Record<(typeof MOODS)[number], number>

export interface Track {
  id: number
  title: string
  full_title: string
  artist: string
  album: string
  cover: string
  link: string
  duration: number
  has_preview: boolean
  bpm: number | null
  key: string | null
  camelot: string | null
  mood: Mood | null
  mood_estimated: boolean
  tags: string[]
  analysed: boolean
  isrc: string | null
  popularity: number // 0 à 1, d'après Deezer
  waveform: number[] | null
  loudness: number | null
}

export interface Match extends Track {
  criteria: Record<Criterion, CriterionResult>
  score: number
}

/** Ce qu'il faut pour jouer un extrait. */
export type Playable = Pick<Track, 'id' | 'title' | 'artist' | 'cover' | 'has_preview' | 'waveform' | 'loudness'>

export interface Suggestion {
  id: number
  title: string
  artist: string
  album: string
  cover: string
  duration: number
}

export type StreamEvent =
  | { type: 'progress'; stage: string; message: string; done: number; total: number }
  | { type: 'source'; track: Track }
  | { type: 'results'; tracks: Match[] }
  | { type: 'update'; tracks: Match[] }
  | { type: 'done'; cached: boolean; stats: Stats; warnings: string[] }
  | { type: 'failure'; message: string; retry: boolean }

export interface Stats {
  candidates: number
  compared?: number
  analysed?: number
  seconds?: number
}

export const CRITERION_INFO: Record<Criterion, { label: string; hint: string }> = {
  tempo: { label: 'Tempo', hint: 'BPM, half-time et double-time compris' },
  harmony: { label: 'Tonalité', hint: 'Compatibilité sur la roue de Camelot' },
  mood: { label: 'Ambiance', hint: 'Énergie, humeur, danse, voix' },
  texture: { label: 'Texture sonore', hint: 'Timbre et production, à l’écoute' },
  culture: { label: 'Affinités', hint: 'Tags, écoutes et playlists communes' },
}
