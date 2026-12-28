import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'vitest'
import { contributions, DEFAULT_WEIGHTS, mainReasons, mixableTempo, PRESETS, rank, shares, total, verdict, type RankOptions } from './scoring'
import type { Match } from './types'

const cases = JSON.parse(
  readFileSync('../backend/tests/scoring-cases.json', 'utf8'),
)

for (const c of cases) {
  test(`même score que le backend : ${c.name}`, () => {
    assert.ok(Math.abs(total(c.criteria, c.weights) - c.expected) < 1e-6)
    const parts = Object.values(contributions(c.criteria, c.weights)).reduce((a, b) => a + b, 0)
    assert.ok(Math.abs(parts - c.expected) < 1e-6)
  })
}

test('mêmes poids par défaut que le backend', () => {
  assert.deepEqual(cases.filter((c: { defaults?: boolean }) => c.defaults).map((c: { weights: object }) => c.weights), [DEFAULT_WEIGHTS])
})

const match = (id: number, artist: string, score: number, bpm = 120, popularity = 0.6) => {
  const criterion = { score, confidence: 1, text: `Même tempo (120 et 121 BPM)` }
  return {
    id,
    artist,
    bpm,
    popularity,
    criteria: { tempo: criterion, harmony: criterion, mood: criterion, texture: criterion, culture: criterion },
  } as unknown as Match
}
const tracks = [match(1, 'A', 0.5), match(2, 'A', 0.9), match(3, 'A', 0.7), match(4, 'B', 0.6)]
const NONE: RankOptions = { perArtist: 0, excludeArtists: [], popularity: 'all', nearTempo: null, nearKey: false }
const ids = (options: Partial<RankOptions>, list = tracks) =>
  rank(list, DEFAULT_WEIGHTS, { ...NONE, ...options }).map((r) => r.track.id)

test('classe du plus proche au moins proche', () => {
  assert.deepEqual(ids({ perArtist: 0, excludeArtists: [] }), [2, 3, 4, 1])
})
test('garde les meilleurs titres de chaque artiste', () => {
  assert.deepEqual(ids({ perArtist: 1, excludeArtists: [] }), [2, 4])
})
test('masque un artiste', () => {
  assert.deepEqual(ids({ perArtist: 0, excludeArtists: ['A'] }), [4])
})
test('résume les raisons sans répéter les chiffres', () => {
  const [best] = rank(tracks, DEFAULT_WEIGHTS, NONE)
  assert.equal(mainReasons(best!)[0], 'Même tempo')
})
test('écarte les tubes, ou ne garde que les titres peu connus', () => {
  const list = [match(1, 'A', 0.9, 120, 0.95), match(2, 'B', 0.8, 120, 0.6), match(3, 'C', 0.7, 120, 0.2)]
  assert.deepEqual(ids({ popularity: 'no-hits' }, list), [2, 3])
  assert.deepEqual(ids({ popularity: 'gems' }, list), [3])
})
test('tempo calable, half-time et double-time compris', () => {
  assert.ok(mixableTempo(120, 126) && mixableTempo(120, 114) && mixableTempo(75, 150) && mixableTempo(174, 87))
  assert.ok(!mixableTempo(120, 130) && !mixableTempo(120, 90))
  assert.deepEqual(ids({ nearTempo: 60 }, [match(1, 'A', 0.5, 120), match(2, 'B', 0.5, 140)]), [1])
})
test('tonalité compatible', () => {
  assert.deepEqual(ids({ nearKey: true }), [2])
})
test('parts affichées : entières et de somme 100', () => {
  for (const { weights } of PRESETS) {
    assert.equal(Object.values(shares(weights)).reduce((a, b) => a + b, 0), 100)
  }
  assert.equal(shares({ tempo: 0, harmony: 0, mood: 0, texture: 0, culture: 0 }).tempo, 0)
})
test('le score en un mot', () => {
  assert.deepEqual([0.8, 0.596, 0.5, 0.1].map(verdict), ['Très proche', 'Proche', 'Assez proche', 'Éloigné'])
})
