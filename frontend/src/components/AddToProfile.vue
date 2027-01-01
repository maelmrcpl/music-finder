<script setup lang="ts">
import { computed } from 'vue'
import { MAX_PROFILES, useProfiles, type Song } from '../useProfiles'
import { song, useRadio } from '../useRadio'
import { useToast } from '../useToast'
import Icon from './Icon.vue'

/** Range des titres dans un profil, sans quitter ce qu'on écoute. `small` : l'icône seule. */
const props = withDefaults(defineProps<{ tracks: (Partial<Song> & Pick<Song, 'id' | 'title' | 'artist'>)[]; label?: string; small?: boolean }>(), { label: 'Ajouter à un profil' })
const { profiles, create, remove } = useProfiles()
const { addTo } = useRadio()
const { show } = useToast()
const NEW = 'nouveau'

const choices = computed(() =>
  profiles.value.map((p) => {
    const here = new Set(p.station.seeds.map((t) => t.id))
    return { id: p.id, name: p.name, has: props.tracks.every((t) => here.has(t.id)) }
  }),
)
function pick(event: Event) {
  const select = event.target as HTMLSelectElement
  const id = select.value
  select.value = '' // prêt pour un autre ajout
  if (id !== NEW) return addTo(id, props.tracks)
  const made = create(props.tracks[0].title, { seeds: props.tracks.map(song) })
  if (made) show(`Profil « ${made.name} » créé`, () => remove(made.id))
}
</script>

<template>
  <!-- Une liste du navigateur : rien ne se pose sur la vidéo. -->
  <label class="adding" :class="small ? 'icon' : 'button'" :title="label">
    <Icon name="plus" :size="18" /><template v-if="!small">{{ label }}</template>
    <select :aria-label="label" @change="pick">
      <option value="" selected disabled>{{ label }}</option>
      <option v-for="p in choices" :key="p.id" :value="p.id" :disabled="p.has">{{ p.name }}{{ p.has ? ' (déjà dedans)' : '' }}</option>
      <option v-if="profiles.length < MAX_PROFILES" :value="NEW">Nouveau profil avec {{ tracks.length > 1 ? 'ces titres' : 'ce titre' }}</option>
    </select>
  </label>
</template>
