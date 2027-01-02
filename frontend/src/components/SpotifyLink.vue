<script setup lang="ts">
import { ref } from 'vue'
import { searchOn, spotifyId } from '../links'
import { useFull } from '../useFull'
import { useToast } from '../useToast'

/** Titre que l'on n'a pas trouvé sur Spotify : l'utilisateur colle son lien, retenu ensuite. */
const props = defineProps<{ track: { id: number; title: string; artist: string } }>()
const emit = defineEmits<{ found: [id: number] }>()
const { useSpotify } = useFull()
const { show } = useToast()
const open = ref(false)
const link = ref('')
const problem = ref('')
function submit() {
  const id = spotifyId(link.value)
  if (!id) return (problem.value = 'Colle l’adresse d’un titre : https://open.spotify.com/track/…')
  useSpotify(props.track.id, id)
  show(`Lien Spotify retenu pour « ${props.track.title} »`)
  emit('found', props.track.id)
}
</script>

<template>
  <div class="relink">
    <button v-if="!open" type="button" class="text-button" @click="open = true">J’ai son lien Spotify</button>
    <form v-else class="paste" @submit.prevent="submit">
      <label>
        <span>Lien Spotify du titre. <a :href="searchOn('spotify', track)" target="_blank" rel="noopener noreferrer">Le chercher sur Spotify</a></span>
        <input v-model="link" type="text" inputmode="url" maxlength="300" required autocomplete="off" placeholder="https://open.spotify.com/track/…" />
      </label>
      <button type="submit" class="button">Utiliser</button>
      <p v-if="problem" class="error" role="alert">{{ problem }}</p>
    </form>
  </div>
</template>
