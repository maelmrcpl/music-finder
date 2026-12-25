import type { Saved } from './useLibrary'

export const asText = (tracks: Pick<Saved, 'artist' | 'title'>[]) =>
  tracks.map((t) => `${t.artist} - ${t.title}`).join('\n')

/** Protège les tableurs : une cellule qui commence comme une formule est traitée comme du texte. */
function cell(value: string | number | null): string {
  if (value === null) return ''
  if (typeof value === 'number') return String(value)
  const safe = /^[=+\-@\t\r][\s\S]/.test(value) ? `'${value}` : value
  return /[",\n\r]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe
}

export function asCsv(tracks: Saved[]): string {
  const head = ['Artist', 'Title', 'Album', 'ISRC', 'BPM', 'Key', 'Camelot', 'Link']
  const rows = tracks.map((t) =>
    [t.artist, t.title, t.album, t.isrc, t.bpm && Math.floor(t.bpm + 0.5), t.key, t.camelot, t.link].map(cell).join(','),
  )
  return [head.join(','), ...rows].join('\r\n')
}

export function download(name: string, content: string, type: string) {
  const url = URL.createObjectURL(new Blob(['\ufeff', content], { type: `${type};charset=utf-8` }))
  const link = Object.assign(document.createElement('a'), { href: url, download: name })
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
