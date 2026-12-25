<script setup lang="ts">
import { computed } from 'vue'
import { PRESETS } from '../scoring'
import { CRITERIA, CRITERION_INFO, type Weights } from '../types'
import type { Settings } from '../useFinder'

const settings = defineModel<Settings>({ required: true })
defineProps<{ sourceArtist: string }>()

const sum = computed(() => CRITERIA.reduce((total, c) => total + settings.value.weights[c], 0))
const share = (c: keyof Weights) => (sum.value ? Math.round((settings.value.weights[c] / sum.value) * 100) : 0)
const preset = computed(
  () => PRESETS.find((p) => CRITERIA.every((c) => p.weights[c] === settings.value.weights[c]))?.id,
)
const apply = (weights: Weights) => Object.assign(settings.value.weights, weights)
</script>

<template>
  <div class="controls">
    <div class="presets" role="group" aria-label="Réglages prêts à l’emploi">
      <button
        v-for="p in PRESETS"
        :key="p.id"
        type="button"
        :aria-pressed="preset === p.id"
        @click="apply(p.weights)"
      >
        {{ p.label }}
      </button>
    </div>

    <div v-for="c in CRITERIA" :key="c" class="weight" :data-criterion="c">
      <label :for="`weight-${c}`"><span class="swatch" />{{ CRITERION_INFO[c].label }}</label>
      <output :for="`weight-${c}`">{{ share(c) }} %</output>
      <input
        :id="`weight-${c}`"
        v-model.number="settings.weights[c]"
        type="range"
        min="0"
        max="100"
        step="5"
        :aria-describedby="`hint-${c}`"
        :aria-valuetext="`${share(c)} % du score`"
        :style="{ '--fill': `${settings.weights[c]}%` }"
      />
      <p :id="`hint-${c}`" class="hint">{{ CRITERION_INFO[c].hint }}</p>
    </div>
    <p v-if="!sum" class="notice" role="status">Tous les critères sont à zéro : monte au moins un curseur.</p>

    <fieldset class="options">
      <legend>Filtrer</legend>
      <label class="field">
        Popularité
        <select v-model="settings.popularity">
          <option value="all">Tous les titres</option>
          <option value="no-hits">Sans les tubes</option>
          <option value="gems">Peu connus</option>
        </select>
      </label>
      <label class="field">
        Titres par artiste
        <select v-model.number="settings.perArtist">
          <option :value="1">1 maximum</option>
          <option :value="2">2 maximum</option>
          <option :value="3">3 maximum</option>
          <option :value="0">Sans limite</option>
        </select>
      </label>
      <label class="check"><input v-model="settings.nearTempo" type="checkbox" />Tempo calable à ±6 %</label>
      <label class="check"><input v-model="settings.nearKey" type="checkbox" />Tonalité compatible</label>
      <label class="check"><input v-model="settings.hideSource" type="checkbox" />Masquer {{ sourceArtist }}</label>
    </fieldset>
  </div>
</template>
