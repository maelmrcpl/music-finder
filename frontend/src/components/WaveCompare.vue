<script setup lang="ts">
import { computed } from 'vue'
import type { Playable } from '../types'
import { usePlayer } from '../usePlayer'

/** Les deux extraits dos à dos : titre de départ au-dessus, titre trouvé en dessous. */
const props = defineProps<{ source: Playable; match: Playable }>()
const { state, play } = usePlayer()

const halves = computed(() =>
  ([['source', props.source], ['match', props.match]] as const).map(([side, track]) => ({
    side,
    track,
    bars: track.waveform ?? [],
    played: state.track?.id === track.id ? state.time / state.duration : -1,
  })),
)

function playFrom(event: MouseEvent, track: Playable) {
  const box = (event.currentTarget as HTMLElement).getBoundingClientRect()
  play(track, { ratio: Math.min(0.96, Math.max(0, (event.clientX - box.left) / box.width)) })
}
</script>

<template>
  <div class="waves" aria-hidden="true">
    <div
      v-for="half in halves"
      :key="half.side"
      class="half"
      :class="[half.side, { current: half.played >= 0 }]"
      :title="`Écouter ${half.track.title} à partir d’ici`"
      @click="playFrom($event, half.track)"
    >
      <svg :viewBox="`0 0 ${Math.max(1, half.bars.length)} 100`" preserveAspectRatio="none">
        <rect
          v-for="(level, index) in half.bars"
          :key="index"
          :x="index + 0.17"
          :y="half.side === 'source' ? 100 - Math.max(3, level) : 0"
          width="0.66"
          :height="Math.max(3, level)"
          :class="{ played: index / half.bars.length < half.played }"
        />
      </svg>
    </div>
  </div>
</template>
