<script setup lang="ts">
import { computed } from 'vue'
import { mainReasons, type Ranked } from '../scoring'
import { CRITERIA, CRITERION_INFO, type Track } from '../types'
import Icon from './Icon.vue'
import PlayButton from './PlayButton.vue'
import RadarChart from './RadarChart.vue'
import ScoreBar from './ScoreBar.vue'

const props = defineProps<{ entry: Ranked; source: Track; open: boolean; refining: boolean }>()
defineEmits<{ toggle: []; explore: [id: number] }>()

const track = computed(() => props.entry.track)
const reasons = computed(() => mainReasons(props.entry))
const percent = (value: number) => Math.round(value * 100)
</script>

<template>
  <li class="row" :class="{ open }">
    <div class="line">
      <PlayButton :track="track" :size="56" />
      <button
        type="button"
        class="summary"
        :aria-expanded="open"
        :aria-controls="`detail-${track.id}`"
        @click="$emit('toggle')"
      >
        <span class="names">
          <strong>{{ track.title }}</strong>
          <span>{{ track.artist }}</span>
          <span class="reason">
            <span v-for="reason in reasons" :key="reason">{{ reason }}</span>
            <span v-if="!reasons.length">Peu de points communs avec ces réglages</span>
          </span>
        </span>
        <span class="facts">
          <span v-if="track.bpm">{{ Math.round(track.bpm) }} <abbr title="battements par minute">BPM</abbr></span>
          <span v-if="track.camelot" :title="track.key ?? undefined">{{ track.camelot }}</span>
        </span>
        <span class="score">
          <span class="number">{{ percent(entry.score) }}<span class="visually-hidden"> sur 100</span></span>
          <ScoreBar :entry="entry" />
        </span>
        <Icon name="chevron" class="chevron" />
      </button>
    </div>

    <div v-if="open" :id="`detail-${track.id}`" class="detail">
      <dl class="criteria">
        <div v-for="c in CRITERIA" :key="c" :data-criterion="c">
          <dt><span class="swatch" />{{ CRITERION_INFO[c].label }}</dt>
          <dd class="text">
            <template v-if="c === 'texture' && !track.analysed && refining">Écoute de l’extrait en cours</template>
            <template v-else>{{ track.criteria[c].text }}</template>
            <span
              v-if="track.criteria[c].confidence > 0 && track.criteria[c].confidence < 0.65"
              class="hint"
            >
              estimation, pèse moins dans le score
            </span>
          </dd>
          <dd class="points">{{ track.criteria[c].confidence > 0 ? percent(track.criteria[c].score) : '–' }}</dd>
        </div>
      </dl>
      <RadarChart
        v-if="track.mood && source.mood"
        :source="source.mood"
        :match="track.mood"
        :source-name="source.title"
        :match-name="track.title"
      />
      <p v-else class="hint">Ambiance non mesurée pour ce titre : la comparaison n’est pas disponible.</p>
      <div class="actions">
        <button type="button" class="button" @click="$emit('explore', track.id)">
          <Icon name="search" :size="18" />Partir de ce titre
        </button>
        <a class="button" :href="track.link" target="_blank" rel="noopener noreferrer">
          <Icon name="external" :size="18" />Ouvrir dans Deezer
        </a>
      </div>
    </div>
  </li>
</template>
