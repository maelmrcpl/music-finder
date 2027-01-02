/** Identifiant d'un titre Spotify, d'après son adresse ou ce que donne « Copier le lien ». */
export const spotifyId = (link: string): string | null =>
  /^(?:https?:\/\/)?open\.spotify\.com\/(?:intl-[a-z-]+\/)?(?:embed\/)?track\/([A-Za-z0-9]{22})(?:[/?#]|$)|^spotify:track:([A-Za-z0-9]{22})$/i
    .exec(link.trim())?.slice(1).find(Boolean) ?? null

export const searchOn = (service: 'youtube' | 'spotify', { artist, title }: { artist: string; title: string }) => {
  const words = encodeURIComponent(`${artist} ${title}`)
  return service === 'spotify' ? `https://open.spotify.com/search/${words}/tracks` : `https://www.youtube.com/results?search_query=${words}`
}
