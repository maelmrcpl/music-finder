<script setup lang="ts">
import { computed } from 'vue'
import type { Ranked } from '../scoring'
import { CRITERIA, CRITERION_INFO } from '../types'

const props = defineProps<{ entry: Ranked }>()
const segments = computed(() =>
  CRITERIA.map((c) => ({ id: c, share: props.entry.parts[c] * 100 })).filter((s) => s.share >= 0.5),
)
const title = computed(() =>
  segments.value.map((s) => `${CRITERION_INFO[s.id].label} ${Math.round(s.share)}`).join(', '),
)
</script>

<template>
  <span class="score-bar" :title="`Points par critère : ${title}`" aria-hidden="true">
    <span v-for="s in segments" :key="s.id" :data-criterion="s.id" :style="{ flexBasis: `${s.share}%` }" />
  </span>
</template>
