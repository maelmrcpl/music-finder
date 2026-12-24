import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { contributions, DEFAULT_WEIGHTS, mainReasons, rank, total } from './scoring.ts'
import type { Match } from './types.ts'

const cases = JSON.parse(
  readFileSync(new URL('../../backend/tests/scoring-cases.json', import.meta.url), 'utf8'),
)

for (const c of cases) {
  test(`même score que le backend : ${c.name}`, () => {
    assert.ok(Math.abs(total(c.criteria, c.weights) - c.expected) < 1e-6)
    const parts = Object.values(contributions(c.criteria, c.weights)).reduce((a, b) => a + b, 0)
    assert.ok(Math.abs(parts - c.expected) < 1e-6)
  })
}

const match = (id: number, artist: string, score: number) => {
  const criterion = { score, confidence: 1, text: `Même tempo (120 et 121 BPM)` }
  return {
    id,
    artist,
    criteria: { tempo: criterion, harmony: criterion, mood: criterion, texture: criterion, culture: criterion },
  } as unknown as Match
}
const tracks = [match(1, 'A', 0.5), match(2, 'A', 0.9), match(3, 'A', 0.7), match(4, 'B', 0.6)]
const ids = (options: { perArtist: number; excludeArtist: string | null }) =>
  rank(tracks, DEFAULT_WEIGHTS, options).map((r) => r.track.id)

test('classe du plus proche au moins proche', () => {
  assert.deepEqual(ids({ perArtist: 0, excludeArtist: null }), [2, 3, 4, 1])
})
test('garde les meilleurs titres de chaque artiste', () => {
  assert.deepEqual(ids({ perArtist: 1, excludeArtist: null }), [2, 4])
})
test('masque un artiste', () => {
  assert.deepEqual(ids({ perArtist: 0, excludeArtist: 'A' }), [4])
})
test('résume les raisons sans répéter les chiffres', () => {
  const [best] = rank(tracks, DEFAULT_WEIGHTS, { perArtist: 0, excludeArtist: null })
  assert.equal(mainReasons(best!)[0], 'Même tempo')
})
