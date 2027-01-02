import type { Criterion, CriterionResult, Match, Weights } from './types.ts'

const ORDER: Criterion[] = ['tempo', 'harmony', 'mood', 'texture', 'culture']
const COVERAGE_FLOOR = 0.6

/** Fondés sur une mesure : voir DEFAULT_WEIGHTS dans backend/app/scoring/engine.py. */
export const DEFAULT_WEIGHTS: Weights = { tempo: 0, harmony: 0, mood: 5, texture: 10, culture: 85 }
/** Réglages par défaut des versions précédentes : gardés sans avoir été choisis, ils laissent la place au nouveau. */
export const FORMER_DEFAULTS: Weights[] = [
  { tempo: 20, harmony: 15, mood: 25, texture: 25, culture: 15 },
  { tempo: 10, harmony: 5, mood: 15, texture: 40, culture: 30 },
]

export const sameWeights = (a: Weights, b: Weights) => ORDER.every((c) => a[c] === b[c])

export const PRESETS: { id: string; label: string; weights: Weights }[] = [
  { id: 'balanced', label: 'Par défaut', weights: DEFAULT_WEIGHTS },
  { id: 'tempo', label: 'Tempo', weights: { tempo: 70, harmony: 10, mood: 10, texture: 10, culture: 5 } },
  { id: 'mix', label: 'Mix DJ', weights: { tempo: 45, harmony: 45, mood: 10, texture: 10, culture: 0 } },
  { id: 'mood', label: 'Ambiance', weights: { tempo: 10, harmony: 5, mood: 70, texture: 15, culture: 10 } },
  { id: 'texture', label: 'Texture', weights: { tempo: 5, harmony: 5, mood: 15, texture: 80, culture: 5 } },
]

type Criteria = Record<Criterion, Pick<CriterionResult, 'score' | 'confidence'>>

/**
 * Part de chaque critère dans le score global ; leur somme est le score.
 * Même formule que `total` dans backend/app/scoring/engine.py : un critère mal mesuré
 * pèse moins, et un titre mal connu est pénalisé.
 */
export function contributions(criteria: Criteria, weights: Weights): Record<Criterion, number> {
  const result: Record<Criterion, number> = { tempo: 0, harmony: 0, mood: 0, texture: 0, culture: 0 }
  let asked = 0
  let known = 0
  for (const c of ORDER) {
    asked += weights[c]
    known += weights[c] * criteria[c].confidence
  }
  if (asked <= 0 || known <= 0) return result
  const coverage = COVERAGE_FLOOR + (1 - COVERAGE_FLOOR) * (known / asked)
  for (const c of ORDER) {
    result[c] = ((weights[c] * criteria[c].confidence * criteria[c].score) / known) * coverage
  }
  return result
}

export function total(criteria: Criteria, weights: Weights): number {
  const parts = contributions(criteria, weights)
  return ORDER.reduce((sum, c) => sum + parts[c], 0)
}

export type Popularity = 'all' | 'no-hits' | 'gems'

export interface RankOptions {
  perArtist: number // 0 : sans limite
  excludeArtists: string[]
  popularity: Popularity
  nearTempo: number | null // BPM de référence, ou null pour ne pas filtrer
  nearKey: boolean
}

const HIT = 0.8
const GEM = 0.4
const PITCH_RANGE = Math.log2(1.06) // ±6 % : la course habituelle d'un pitch de platine

/** Deux tempos calables ensemble en variant le pitch de 6 % au plus, half-time et double-time compris. */
export function mixableTempo(a: number, b: number): boolean {
  const gap = Math.log2(b / a)
  return Math.min(Math.abs(gap), Math.abs(gap - 1), Math.abs(gap + 1)) <= PITCH_RANGE
}

function accepts(track: Match, options: RankOptions): boolean {
  if (options.excludeArtists.includes(track.artist)) return false
  if (options.popularity === 'no-hits' && track.popularity >= HIT) return false
  if (options.popularity === 'gems' && track.popularity >= GEM) return false
  if (options.nearTempo && !(track.bpm && mixableTempo(options.nearTempo, track.bpm))) return false
  if (options.nearKey && !(track.criteria.harmony.confidence > 0 && track.criteria.harmony.score >= 0.85)) return false
  return true
}

export interface Ranked {
  track: Match
  score: number
  parts: Record<Criterion, number>
}

export function rank(tracks: Iterable<Match>, weights: Weights, options: RankOptions): Ranked[] {
  const all: Ranked[] = []
  for (const track of tracks) {
    if (!accepts(track, options)) continue
    all.push({ track, score: total(track.criteria, weights), parts: contributions(track.criteria, weights) })
  }
  all.sort((a, b) => b.score - a.score || a.track.id - b.track.id)
  if (!options.perArtist) return all
  const seen = new Map<string, number>()
  return all.filter(({ track }) => {
    const count = (seen.get(track.artist) ?? 0) + 1
    seen.set(track.artist, count)
    return count <= options.perArtist
  })
}

const WORTH_SAYING: Record<Criterion, number> = { tempo: 0.6, harmony: 0.6, mood: 0.6, texture: 0.55, culture: 0.45 }

/** Les raisons qui comptent le plus avec les poids choisis, sans les chiffres déjà affichés à côté. */
export function mainReasons(entry: Ranked, count = 2): string[] {
  return ORDER.filter((c) => entry.track.criteria[c].confidence > 0 && entry.track.criteria[c].score >= WORTH_SAYING[c])
    .sort((a, b) => entry.parts[b] - entry.parts[a])
    .slice(0, count)
    .map((c) => entry.track.criteria[c].text.replace(/ \([^)]*\)/, '').replace(/\u00a0; .*/, ''))
}

/**
 * Le score en un mot. Seuils réglés sur 60 recherches : en général, 4 titres sur 60 sont « très proches »
 * et une vingtaine au moins « proches ».
 */
export function verdict(score: number): string {
  const shown = Math.round(score * 100) // le mot suit le chiffre affiché
  if (shown >= 65) return 'Très proche'
  if (shown >= 52) return 'Proche'
  if (shown >= 40) return 'Assez proche'
  return 'Éloigné'
}

/** Part de chaque critère dans le score, en pourcentages entiers dont la somme fait 100. */
export function shares(weights: Weights): Record<Criterion, number> {
  const sum = ORDER.reduce((total, c) => total + weights[c], 0)
  const exact = ORDER.map((c) => ({ c, value: sum ? (weights[c] / sum) * 100 : 0 }))
  const result = Object.fromEntries(exact.map(({ c, value }) => [c, Math.floor(value)])) as Record<Criterion, number>
  let missing = sum ? 100 - ORDER.reduce((total, c) => total + result[c], 0) : 0
  for (const { c } of [...exact].sort((a, b) => (b.value % 1) - (a.value % 1))) {
    if (missing-- <= 0) break
    result[c]++
  }
  return result
}
