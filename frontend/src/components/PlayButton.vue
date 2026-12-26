<script setup lang="ts">
import { computed } from 'vue'
import type { Playable } from '../types'
import { usePlayer } from '../usePlayer'
import Icon from './Icon.vue'

const props = defineProps<{ track: Playable; size: number }>()
const { state, toggle } = usePlayer()
const current = computed(() => state.track?.id === props.track.id)
const active = computed(() => current.value && (state.playing || state.loading))
</script>

<template>
  <button
    type="button"
    class="cover-play"
    :class="{ active }"
    :style="{ '--size': `${size}px` }"
    :disabled="!track.has_preview"
    :aria-label="`${active ? 'Mettre en pause' : 'Écouter un extrait de'} ${track.title}, ${track.artist}`"
    :title="track.has_preview ? 'Extrait de 30 secondes' : 'Pas d’extrait disponible'"
    @click.stop="toggle(track)"
  >
    <img v-if="track.cover" :src="track.cover" alt="" :width="size" :height="size" loading="lazy" />
    <span v-if="track.has_preview && size >= 56" class="length" aria-hidden="true">30 s</span>
    <span v-if="track.has_preview" class="glyph">
      <span v-if="current && state.loading" class="spinner" />
      <Icon v-else :name="active ? 'pause' : 'play'" :size="Math.round(size / 2.6)" />
    </span>
  </button>
</template>
