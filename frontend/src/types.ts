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
  artist: string
  album: string
  cover: string
  link: string // Deezer, ou YouTube pour un titre que Deezer n'a pas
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
  /** Avec plusieurs titres de départ : les critères face à chacun, dans le même ordre. */
  versus?: Record<Criterion, CriterionResult>[]
  score: number
}

/** Ce qu'il faut pour jouer un extrait. */
export type Playable = Pick<Track, 'id' | 'title' | 'artist' | 'cover' | 'has_preview' | 'loudness'> & {
  waveform: readonly number[] | null
}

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
  /** `listening` : faux si le serveur n'écoute pas les extraits, donc sans texture ni formes d'onde. `weights` : son réglage équilibré. */
  | { type: 'source'; track: Track; tracks?: Track[]; listening?: boolean; weights?: Weights }
  /** `unmeasured` : premiers titres liés, montrés avant toute mesure. */
  | { type: 'results'; tracks: Match[]; unmeasured?: boolean }
  | { type: 'update'; tracks: Match[] }
  | { type: 'done'; cached: boolean; stats: Stats; warnings: string[] }
  | { type: 'failure'; message: string; retry: boolean }

export interface Stats {
  candidates: number
  compared?: number
  analysed?: number
  seconds?: number
  /** Il reste des titres à écouter en cherchant plus loin. */
  more?: boolean
}

export const CRITERION_INFO: Record<Criterion, { label: string; hint: string }> = {
  tempo: { label: 'Tempo', hint: 'La vitesse du morceau' },
  harmony: { label: 'Tonalité', hint: 'Des notes qui vont bien ensemble' },
  mood: { label: 'Ambiance', hint: 'Énergie, humeur, envie de danser' },
  texture: { label: 'Texture', hint: 'Le grain du son : instruments, voix, production'.replace(' :', '\u00a0:') },
  culture: { label: 'Affinités', hint: 'Écoutes, playlists et tags en commun' },
}
