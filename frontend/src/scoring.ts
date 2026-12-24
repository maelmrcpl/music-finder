import type { Criterion, CriterionResult, Match, Weights } from './types.ts'

const ORDER: Criterion[] = ['tempo', 'harmony', 'mood', 'texture', 'culture']
const COVERAGE_FLOOR = 0.85

export const DEFAULT_WEIGHTS: Weights = { tempo: 20, harmony: 15, mood: 25, texture: 25, culture: 15 }

export const PRESETS: { id: string; label: string; weights: Weights }[] = [
  { id: 'balanced', label: 'Équilibré', weights: DEFAULT_WEIGHTS },
  { id: 'tempo', label: 'BPM', weights: { tempo: 70, harmony: 10, mood: 10, texture: 10, culture: 5 } },
  { id: 'mix', label: 'Mix DJ', weights: { tempo: 45, harmony: 45, mood: 10, texture: 10, culture: 0 } },
  { id: 'mood', label: 'Ambiance', weights: { tempo: 10, harmony: 5, mood: 70, texture: 15, culture: 10 } },
  { id: 'texture', label: 'Texture', weights: { tempo: 5, harmony: 5, mood: 15, texture: 80, culture: 5 } },
]

type Criteria = Record<Criterion, Pick<CriterionResult, 'score' | 'confidence'>>

/**
 * Part de chaque critère dans le score global ; leur somme est le score.
 * Même formule que `total` dans backend/app/scoring/engine.py : un critère mal mesuré
 * pèse moins, et un titre mal connu est légèrement pénalisé.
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

export interface RankOptions {
  perArtist: number // 0 : sans limite
  excludeArtist: string | null
}

export interface Ranked {
  track: Match
  score: number
  parts: Record<Criterion, number>
}

export function rank(tracks: Iterable<Match>, weights: Weights, options: RankOptions): Ranked[] {
  const all: Ranked[] = []
  for (const track of tracks) {
    if (options.excludeArtist && track.artist === options.excludeArtist) continue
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

/** Les raisons qui comptent le plus avec les poids choisis, sans les chiffres déjà affichés à côté. */
export function mainReasons(entry: Ranked, count = 2): string[] {
  return ORDER.filter((c) => entry.track.criteria[c].confidence > 0 && entry.track.criteria[c].score >= 0.5)
    .sort((a, b) => entry.parts[b] - entry.parts[a])
    .slice(0, count)
    .map((c) => entry.track.criteria[c].text.replace(/ \([^)]*\)/, '').replace(/ ; .*/, ''))
}
