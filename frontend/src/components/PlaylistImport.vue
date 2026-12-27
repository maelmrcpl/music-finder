<script setup lang="ts">
import { ref } from 'vue'
import { ApiError, readPlaylist, type Playlist } from '../api'
import { useProfiles } from '../useProfiles'
import { useRadio } from '../useRadio'
import Icon from './Icon.vue'

const { station } = useProfiles()
const { begin, addSeeds } = useRadio()
const text = ref('')
const busy = ref(false)
const problem = ref('')
const found = ref<Playlist | null>(null)

async function read() {
  busy.value = true
  problem.value = ''
  try {
    found.value = await readPlaylist(text.value)
  } catch (error) {
    problem.value = error instanceof ApiError ? error.message : 'Le serveur ne répond pas.'
  } finally {
    busy.value = false
  }
}
const drop = (id: number) => found.value && (found.value.tracks = found.value.tracks.filter((t) => t.id !== id))
function use(replace: boolean) {
  const { tracks } = found.value!
  if (replace) void begin(tracks)
  else addSeeds(tracks)
  found.value = null
  text.value = ''
}
const plural = (n: number, one: string, many: string) => `${n} ${n > 1 ? many : one}`
</script>

<template>
  <details class="import">
    <summary>Partir d’une playlist<Icon name="chevron" class="chevron" :size="18" /></summary>
    <form v-if="!found" @submit.prevent="read">
      <label>
        Lien d’une playlist publique YouTube, Deezer ou Spotify, ou une liste avec un titre par ligne
        <textarea v-model="text" rows="4" maxlength="20000" placeholder="Artiste - Titre" />
      </label>
      <p v-if="problem" class="error" role="alert">{{ problem }}</p>
      <button type="submit" class="button" :disabled="busy || !text.trim()">
        <span v-if="busy" class="spinner" />{{ busy ? 'Lecture des titres, quelques secondes' : 'Lire les titres' }}
      </button>
    </form>
    <div v-else>
      <p role="status">
        {{ plural(found.tracks.length, 'titre reconnu', 'titres reconnus') }}<template v-if="found.name"> dans « {{ found.name }} »</template>.
        Retire ceux qui sont faux.
        <template v-if="found.left">Seuls les 50 premiers sont lus.</template>
      </p>
      <ul class="songs long">
        <li v-for="track in found.tracks" :key="track.id">
          <img v-if="track.cover" :src="track.cover" alt="" width="40" height="40" loading="lazy" /><span v-else class="blank" />
          <span class="names"><strong>{{ track.title }}</strong><span>{{ track.artist }}</span></span>
          <button type="button" class="icon" :aria-label="`Retirer ${track.title}`" title="Retirer" @click="drop(track.id)"><Icon name="close" :size="16" /></button>
        </li>
      </ul>
      <p v-if="found.missing.length" class="hint">Non reconnus : {{ found.missing.slice(0, 10).join(' ; ') }}<template v-if="found.missing.length > 10">…</template></p>
      <div class="actions">
        <button type="button" class="button primary" :disabled="!found.tracks.length" @click="use(true)"><Icon name="infinite" :size="20" />Lancer avec ces titres</button>
        <button v-if="station.seeds.length" type="button" class="button" :disabled="!found.tracks.length" @click="use(false)">Les ajouter au départ</button>
        <button type="button" class="text-button" @click="found = null">Annuler</button>
      </div>
    </div>
  </details>
</template>
