import { computed, ref, watch } from 'vue'
import { load, save } from './storage'
import type { Playable, Track } from './types'
import { useToast } from './useToast'

export type Recent = Pick<Track, 'id' | 'title' | 'artist' | 'cover'>
export type Saved = Playable & Pick<Track, 'album' | 'link' | 'isrc' | 'bpm' | 'key' | 'camelot'>

const isRecent = (v: unknown): v is Recent => {
  const t = v as Recent | null
  return !!t && Number.isSafeInteger(t.id) && typeof t.title === 'string' && typeof t.artist === 'string'
}
const listOf =
  <T extends Recent>() =>
  (v: unknown): v is T[] =>
    Array.isArray(v) && v.every(isRecent)

const recents = ref<Recent[]>(load('recents', listOf<Recent>(), []))
const selection = ref<Saved[]>(load('selection', listOf<Saved>(), []))
const selectedIds = computed(() => new Set(selection.value.map((t) => t.id)))

watch(recents, (value) => save('recents', value))
watch(selection, (value) => save('selection', value))
// Garde deux onglets d'accord entre eux.
window.addEventListener('storage', (event) => {
  if (event.key === 'music-finder:selection') selection.value = load('selection', listOf<Saved>(), [])
  if (event.key === 'music-finder:recents') recents.value = load('recents', listOf<Recent>(), [])
})

const { show } = useToast()

function remember({ id, title, artist, cover }: Recent) {
  recents.value = [{ id, title, artist, cover }, ...recents.value.filter((t) => t.id !== id)].slice(0, 8)
}

function clearRecents() {
  const before = recents.value
  recents.value = []
  show('Recherches récentes effacées', () => (recents.value = before))
}

function toggleSaved(track: Saved) {
  if (selectedIds.value.has(track.id)) {
    const before = selection.value
    selection.value = before.filter((t) => t.id !== track.id)
    show(`« ${track.title} » retiré de ta sélection`, () => (selection.value = before))
    return
  }
  const { id, title, artist, cover, album, link, isrc, bpm, key, camelot, has_preview, waveform, loudness } = track
  selection.value = [
    ...selection.value,
    { id, title, artist, cover, album, link, isrc, bpm, key, camelot, has_preview, waveform, loudness },
  ]
  show(`« ${title} » ajouté à ta sélection`)
}

function clearSelection() {
  const before = selection.value
  selection.value = []
  show('Sélection vidée', () => (selection.value = before))
}

export const useLibrary = () => ({
  recents, selection, selectedIds, remember, clearRecents, toggleSaved, clearSelection,
})
