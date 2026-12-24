<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { Track } from '../types'
import { usePlayer } from '../usePlayer'
import Icon from './Icon.vue'

const props = defineProps<{ source: Track | null }>()
const { state, play, toggle, seek, close } = usePlayer()

const rival = ref<typeof state.track>(null)
const onSource = computed(() => !!props.source && state.track?.id === props.source.id)
watch(
  () => state.track,
  (track) => {
    if (track && !onSource.value) rival.value = { ...track }
  },
)
watch(() => props.source?.id, () => (rival.value = null))

const other = computed(() => (onSource.value ? rival.value : props.source))
const compare = () => {
  if (other.value) play({ ...other.value }, state.time)
}
const clock = (seconds: number) => `0:${String(Math.floor(seconds)).padStart(2, '0')}`
</script>

<template>
  <section v-if="state.track" class="player" aria-label="Lecteur d’extraits">
    <button
      type="button"
      class="round"
      :aria-label="state.playing ? 'Mettre en pause' : 'Reprendre la lecture'"
      @click="toggle({ ...state.track })"
    >
      <span v-if="state.loading" class="spinner" />
      <Icon v-else :name="state.playing ? 'pause' : 'play'" :size="22" />
    </button>
    <div class="now">
      <strong>{{ state.track.title }}</strong>
      <span v-if="state.error" class="error" role="alert">{{ state.error }}</span>
      <span v-else>{{ onSource ? 'Titre de départ' : state.track.artist }}</span>
    </div>
    <div class="timeline">
      <span>{{ clock(state.time) }}</span>
      <input
        type="range"
        min="0"
        :max="state.duration"
        step="0.1"
        :value="state.time"
        aria-label="Position dans l’extrait"
        :aria-valuetext="clock(state.time)"
        :style="{ '--fill': `${(state.time / state.duration) * 100}%` }"
        @input="seek(Number(($event.target as HTMLInputElement).value))"
      />
      <span>{{ clock(state.duration) }}</span>
    </div>
    <button v-if="other" type="button" class="button compare" :title="`Écouter ${other.title}`" @click="compare">
      <Icon name="swap" :size="18" />
      <span>{{ onSource ? 'Revenir au résultat' : 'Comparer à la source' }}</span>
    </button>
    <button type="button" class="round quiet" aria-label="Fermer le lecteur" @click="close">
      <Icon name="close" :size="18" />
    </button>
  </section>
</template>
