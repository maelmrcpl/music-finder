<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { Playable } from '../types'
import { usePlayer } from '../usePlayer'
import AddToProfile from './AddToProfile.vue'
import Icon from './Icon.vue'

const props = defineProps<{ source: Playable | null }>()
const { state, play, resume, seek, step, close, setVolume, setChain } = usePlayer()

const rival = ref<Playable | null>(null)
const onSource = computed(() => !!props.source && state.track?.id === props.source.id)
watch(
  () => state.track,
  (track) => {
    if (track && !onSource.value) rival.value = track as Playable
  },
)
watch(() => props.source?.id, () => (rival.value = null))

const other = computed(() => (onSource.value ? rival.value : props.source))
const compare = () => {
  if (other.value) play(other.value, { seconds: state.time })
}
defineExpose({ compare })

const bars = computed(() => state.track?.waveform ?? [])
const ratio = computed(() => state.time / state.duration)
const clock = (seconds: number) => `0:${String(Math.floor(seconds)).padStart(2, '0')}`
const number = (event: Event) => Number((event.target as HTMLInputElement).value)
let volumeBeforeMute = 0.9
function mute() {
  if (state.volume > 0) volumeBeforeMute = state.volume
  setVolume(state.volume > 0 ? 0 : volumeBeforeMute)
}
</script>

<template>
  <section v-if="state.track" class="player" aria-label="Lecteur d’extraits">
    <div class="transport">
      <button type="button" class="icon" aria-label="Extrait précédent" title="Extrait précédent" @click="step(-1)">
        <Icon name="previous" :size="18" />
      </button>
      <button
        type="button"
        class="round"
        :aria-label="state.playing ? 'Mettre en pause' : 'Reprendre la lecture'"
        @click="resume"
      >
        <span v-if="state.loading" class="spinner" />
        <Icon v-else :name="state.playing ? 'pause' : 'play'" :size="22" />
      </button>
      <button type="button" class="icon" aria-label="Extrait suivant" title="Extrait suivant" @click="step(1)">
        <Icon name="next" :size="18" />
      </button>
    </div>
    <div class="now">
      <strong>{{ state.track.title }}</strong>
      <span v-if="state.error" class="error" role="alert">{{ state.error }}</span>
      <span v-else>{{ onSource ? 'Titre de départ' : state.track.artist }}</span>
    </div>
    <div class="timeline">
      <span>{{ clock(state.time) }}</span>
      <div class="seek" :class="{ plain: !bars.length, source: onSource }">
        <svg v-if="bars.length" :viewBox="`0 0 ${bars.length} 100`" preserveAspectRatio="none" aria-hidden="true">
          <rect
            v-for="(level, index) in bars"
            :key="index"
            :x="index + 0.17"
            :y="50 - Math.max(4, level) / 2"
            width="0.66"
            :height="Math.max(4, level)"
            :class="{ played: index / bars.length < ratio }"
          />
        </svg>
        <input
          type="range"
          min="0"
          :max="state.duration"
          step="0.1"
          :value="state.time"
          aria-label="Position dans l’extrait"
          :aria-valuetext="`${Math.floor(state.time)} secondes sur ${Math.floor(state.duration)}`"
          :style="{ '--fill': `${ratio * 100}%` }"
          @input="seek(number($event))"
        />
      </div>
      <span>{{ clock(state.duration) }}</span>
    </div>
    <div class="tools">
      <button v-if="other" type="button" class="button compare" :title="`Écouter ${other.title} au même endroit`" @click="compare">
        <Icon name="swap" :size="18" />
        <span class="long">{{ onSource ? `Revenir à ${other.title}` : 'Comparer au départ' }}</span>
        <span class="short">{{ onSource ? 'Revenir' : 'Comparer' }}</span>
      </button>
      <AddToProfile :tracks="[state.track]" small />
      <button
        type="button"
        class="icon"
        :aria-pressed="state.chain"
        aria-label="Enchaîner les extraits"
        :title="state.chain ? 'Enchaînement activé' : 'Enchaîner les extraits'"
        @click="setChain(!state.chain)"
      >
        <Icon name="chain" />
      </button>
      <div class="volume" :class="{ muted: !state.volume }">
        <button type="button" class="icon" :aria-label="state.volume ? 'Couper le son' : 'Remettre le son'" @click="mute">
          <Icon :name="state.volume ? 'volume' : 'muted'" />
        </button>
        <input
          type="range"
          min="0"
          max="1"
          step="0.05"
          :value="state.volume"
          aria-label="Volume"
          :aria-valuetext="`${Math.round(state.volume * 100)} %`"
          :style="{ '--fill': `${state.volume * 100}%` }"
          @input="setVolume(number($event))"
        />
      </div>
      <button type="button" class="icon" aria-label="Fermer le lecteur" title="Fermer" @click="close">
        <Icon name="close" :size="18" />
      </button>
    </div>
  </section>
</template>
