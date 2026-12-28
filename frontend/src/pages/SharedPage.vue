<script setup lang="ts">
import { computed, ref } from 'vue'
import { ApiError, fetchShare, type Share } from '../api'
import Icon from '../components/Icon.vue'
import type { Playable } from '../types'
import { useFull } from '../useFull'
import { useLibrary } from '../useLibrary'
import { useProfiles } from '../useProfiles'
import { useRadio } from '../useRadio'
import { useToast } from '../useToast'

const props = defineProps<{ id: string }>()
const emit = defineEmits<{ radio: []; home: [] }>()
const { listen } = useFull()
const { selection, selectedIds } = useLibrary()
const { create } = useProfiles()
const { choose, begin } = useRadio()
const { show } = useToast()

const shared = ref<Share | null>(null)
const problem = ref('')
async function load() {
  problem.value = ''
  try {
    shared.value = await fetchShare(props.id)
  } catch (error) {
    problem.value = error instanceof ApiError ? error.message : 'Le serveur ne répond pas.'
  }
}
void load()

const playable = computed<Playable[]>(() => (shared.value?.tracks ?? []).map((t) => ({ ...t, waveform: null, loudness: null })))
const missing = computed(() => (shared.value?.tracks ?? []).filter((t) => !selectedIds.value.has(t.id)))

/** Dans un profil à part : ceux de la personne ne bougent pas. */
function endless() {
  const { name, tracks, settings } = shared.value!
  const made = create(name)
  if (!made) return show('Tu as déjà 20 profils : supprimes-en un pour écouter ce partage.')
  if (settings) Object.assign(made.station.settings, settings)
  choose(made.id)
  void begin(tracks.slice(0, 50).map((t) => ({ ...t, video: t.video ?? undefined })))
  emit('radio')
}
function keep() {
  const before = selection.value
  const added = missing.value
  selection.value = [
    ...before,
    ...added.map(({ id, title, artist, cover, has_preview }) => ({
      id, title, artist, cover, has_preview, album: '', link: '', isrc: null, bpm: null, key: null, camelot: null, waveform: null, loudness: null,
    })),
  ]
  show(`${added.length} titre${added.length > 1 ? 's' : ''} ajouté${added.length > 1 ? 's' : ''} à ta sélection`, () => (selection.value = before))
}
</script>

<template>
  <section class="page">
    <div v-if="problem" class="message" role="alert">
      <h1 tabindex="-1">Partage introuvable</h1>
      <p>{{ problem }}</p>
      <div class="actions">
        <button type="button" class="button" @click="load"><Icon name="refresh" :size="18" />Réessayer</button>
        <button type="button" class="button" @click="$emit('home')">Aller à l’accueil</button>
      </div>
    </div>
    <template v-else-if="shared">
      <div class="heading">
        <h1 tabindex="-1">{{ shared.name }}</h1>
        <div class="actions">
          <button type="button" class="button" :class="{ primary: shared.kind === 'selection' }" @click="listen(playable[0], playable, 0, 1)"><Icon name="full" :size="18" />Tout écouter</button>
          <button type="button" class="button" :class="{ primary: shared.kind === 'radio' }" @click="endless"><Icon name="infinite" :size="20" />Mode infini</button>
          <button v-if="missing.length" type="button" class="button" @click="keep"><Icon name="bookmark" :size="18" />Ajouter à ma sélection</button>
        </div>
      </div>
      <p class="intro">
        {{ shared.kind === 'radio' ? 'On t’a partagé un mode infini : la musique part de ces titres et ne s’arrête pas.' : 'On t’a partagé ces titres.' }}
        Tout s’écoute ici, sans compte.
      </p>
      <ul class="songs">
        <li v-for="track in shared.tracks" :key="track.id">
          <img v-if="track.cover" :src="track.cover" alt="" width="40" height="40" loading="lazy" /><span v-else class="blank" />
          <span class="names"><strong>{{ track.title }}</strong><span>{{ track.artist }}</span></span>
          <button type="button" class="icon" :aria-label="`Écouter ${track.title} en entier`" title="Écouter en entier" @click="listen(playable.find((t) => t.id === track.id)!, playable)"><Icon name="full" :size="20" /></button>
        </li>
      </ul>
    </template>
    <p v-else class="progress" role="status">Ouverture du partage</p>
  </section>
</template>
