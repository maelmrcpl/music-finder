import { expect, test } from 'vitest'
import { searchOn, spotifyId } from './links'

test('liens Spotify reconnus, et rien d’autre', () => {
  const id = '4cOdK2wGLETKBW3PvgPWqT'
  for (const link of [
    `https://open.spotify.com/track/${id}`, `https://open.spotify.com/intl-fr/track/${id}?si=abc123`, ` open.spotify.com/track/${id} `,
    `https://open.spotify.com/embed/track/${id}`, `spotify:track:${id}`,
  ]) expect(spotifyId(link)).toBe(id)
  for (const link of [
    '', 'https://youtu.be/dQw4w9WgXcQ', `https://open.spotify.com/album/${id}`, `https://open.spotify.com/track/${id}x`,
    `https://exemple.fr/?u=https://open.spotify.com/track/${id}`, `https://open.spotify.com.exemple.fr/track/${id}`,
  ]) expect(spotifyId(link)).toBeNull()
  expect(searchOn('spotify', { artist: 'A&B', title: 'C/D' })).toBe('https://open.spotify.com/search/A%26B%20C%2FD/tracks')
})
