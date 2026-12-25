<script setup lang="ts">
import { computed, ref } from 'vue'
import { MOODS, type Mood } from '../types'

const props = defineProps<{ source: Mood; match: Mood; sourceName: string; matchName: string }>()

const LABELS: Record<(typeof MOODS)[number], string> = {
  energy: 'Énergie',
  danceability: 'Danse',
  valence: 'Joie',
  acousticness: 'Acoustique',
  instrumentalness: 'Instrumental',
  speechiness: 'Parlé',
}
const RADIUS = 86
const CENTRE = { x: 170, y: 128 }
const hovered = ref<number | null>(null)

const point = (index: number, value: number) => {
  const angle = (index / MOODS.length) * 2 * Math.PI - Math.PI / 2
  return { x: CENTRE.x + Math.cos(angle) * RADIUS * value, y: CENTRE.y + Math.sin(angle) * RADIUS * value }
}
const polygon = (values: number[]) => values.map((v, i) => point(i, v)).map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')
const percent = (value: number) => Math.round(value * 100)

const axes = computed(() =>
  MOODS.map((id, index) => {
    const label = point(index, 1.19)
    const side = Math.sign(Math.round(label.x - CENTRE.x))
    return {
      id,
      name: LABELS[id],
      source: percent(props.source[id]),
      match: percent(props.match[id]),
      end: point(index, 1),
      a: point(index, props.source[id]),
      b: point(index, props.match[id]),
      label,
      anchor: (['end', 'middle', 'start'] as const)[side + 1],
    }
  }),
)
const summary = computed(() => axes.value.map((a) => `${a.name} : ${a.match} contre ${a.source}`).join(' ; '))
</script>

<template>
  <figure class="radar">
    <svg viewBox="0 0 340 256" role="img" :aria-label="`${matchName} comparé à ${sourceName}. ${summary}`">
      <g class="grid">
        <polygon v-for="level in [0.25, 0.5, 0.75, 1]" :key="level" :points="polygon(MOODS.map(() => level))" />
        <line v-for="a in axes" :key="a.id" :x1="CENTRE.x" :y1="CENTRE.y" :x2="a.end.x" :y2="a.end.y" />
      </g>
      <polygon class="source" :points="polygon(MOODS.map((m) => props.source[m]))" />
      <polygon class="match" :points="polygon(MOODS.map((m) => props.match[m]))" />
      <g v-for="(a, index) in axes" :key="a.id" @mouseenter="hovered = index" @mouseleave="hovered = null">
        <circle class="dot source" :cx="a.a.x" :cy="a.a.y" :r="hovered === index ? 5 : 3.5" />
        <circle class="dot match" :cx="a.b.x" :cy="a.b.y" :r="hovered === index ? 5.5 : 4" />
        <text :x="a.label.x" :y="a.label.y - 3" :text-anchor="a.anchor" class="axis">{{ a.name }}</text>
        <text :x="a.label.x" :y="a.label.y + 12" :text-anchor="a.anchor" class="value">
          <tspan class="strong">{{ a.match }}</tspan>
          <tspan dx="4">/ {{ a.source }}</tspan>
        </text>
        <circle class="target" :cx="a.label.x" :cy="a.label.y" r="24" />
      </g>
    </svg>
    <figcaption>
      <span class="key match"><span>{{ matchName }}</span></span>
      <span class="key source"><span>{{ sourceName }}</span></span>
    </figcaption>
  </figure>
</template>
