<script setup lang="ts">
import { computed } from 'vue'
import { PRESETS, sameWeights, shares } from '../scoring'
import { CRITERIA, CRITERION_INFO, type Weights } from '../types'
import type { Settings } from '../useFinder'
import SlowedChoice from './SlowedChoice.vue'
import { useProfiles } from '../useProfiles'

// `settings` est l'objet réactif partagé de useFinder : le modifier ici met le classement à jour.
// `weights` : les mêmes, sans la texture quand le serveur n'écoute pas les extraits (`listening`).
const props = defineProps<{ settings: Settings; weights: Weights; listening: boolean; balanced: Weights; sourceArtist: string }>()
const settings = props.settings

const share = computed(() => shares(props.weights))
const presets = computed(() =>
  PRESETS.filter((p) => props.listening || p.id !== 'texture').map((p) => (p.id === 'balanced' ? { ...p, weights: props.balanced } : p)),
)
const criteria = computed(() => CRITERIA.filter((c) => props.listening || c !== 'texture'))
const { slowed } = useProfiles()
const preset = computed(() => presets.value.find((p) => sameWeights(p.weights, settings.weights))?.id)
const apply = (weights: Weights) => Object.assign(settings.weights, weights)
</script>

<template>
  <div class="controls">
    <div class="presets" role="group" aria-label="Réglages prêts à l’emploi">
      <button
        v-for="p in presets"
        :key="p.id"
        type="button"
        :aria-pressed="preset === p.id"
        @click="apply(p.weights)"
      >
        {{ p.label }}
      </button>
    </div>

    <p class="hint caption">Part de chaque critère dans le score</p>
    <div v-for="c in criteria" :key="c" class="weight" :data-criterion="c">
      <label :for="`weight-${c}`"><span class="swatch" />{{ CRITERION_INFO[c].label }}</label>
      <output :for="`weight-${c}`">{{ share[c] }} %</output>
      <input
        :id="`weight-${c}`"
        v-model.number="settings.weights[c]"
        type="range"
        min="0"
        max="100"
        step="5"
        :aria-describedby="`hint-${c}`"
        :aria-valuetext="`${share[c]} % du score`"
        :style="{ '--fill': `${settings.weights[c]}%` }"
      />
      <p :id="`hint-${c}`" class="hint">{{ CRITERION_INFO[c].hint }}</p>
    </div>

    <fieldset class="options">
      <legend><h3>Filtrer</h3></legend>
      <label class="field">
        Popularité
        <select v-model="settings.popularity">
          <option value="all">Tous les titres</option>
          <option value="no-hits">Sans les tubes</option>
          <option value="gems">Les moins écoutés</option>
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
      <label class="check"><input v-model="settings.nearTempo" type="checkbox" />Tempo assez proche pour mixer</label>
      <label class="check"><input v-model="settings.nearKey" type="checkbox" />Tonalité compatible</label>
      <label class="check"><input v-model="settings.hideSource" type="checkbox" />Masquer {{ sourceArtist }}</label>
    </fieldset>
    <SlowedChoice v-model="slowed" />
  </div>
</template>
