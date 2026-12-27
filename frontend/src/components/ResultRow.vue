<script setup lang="ts">
import { computed, ref } from 'vue'
import { mainReasons, total, verdict, type Ranked } from '../scoring'
import { CRITERIA, CRITERION_INFO, type Track, type Weights } from '../types'
import { useFull } from '../useFull'
import { useLibrary } from '../useLibrary'
import { usePlayer } from '../usePlayer'
import Icon from './Icon.vue'
import PlayButton from './PlayButton.vue'
import RadarChart from './RadarChart.vue'
import ScoreBar from './ScoreBar.vue'
import WaveCompare from './WaveCompare.vue'

const props = defineProps<{ entry: Ranked; sources: Track[]; weights: Weights; fresh?: boolean; open: boolean; refining: boolean; listening: boolean; unmeasured?: boolean; canAdd?: boolean }>()
defineEmits<{ toggle: []; explore: [id: number]; listen: [track: Track]; add: [id: number]; artist: [id: number] }>()

const { selectedIds, toggleSaved } = useLibrary()
const { state } = usePlayer()
const { state: full, withoutVideo } = useFull()
const track = computed(() => props.entry.track)
/* Avec plusieurs titres de départ, on compare à un seul à la fois : la moyenne ne s'explique pas. */
const against = ref(0)
const source = computed(() => props.sources[against.value] ?? props.sources[0])
const links = computed(() =>
  (track.value.versus ?? []).map((criteria, index) => ({
    title: props.sources[index]?.title ?? '',
    score: total(criteria, props.weights),
  })),
)
const criteria = computed(() => track.value.versus?.[against.value] ?? track.value.criteria)
const reasons = computed(() =>
  props.unmeasured
    ? ['Souvent réuni avec le titre de départ']
    : links.value.length
      ? links.value.map((link) => `${link.title} : ${verdict(link.score).toLowerCase()}`)
      : mainReasons(props.entry),
)
const saved = computed(() => selectedIds.value.has(track.value.id))
// En cours d'écoute, ou mis de côté le temps d'écouter le titre de départ.
const current = computed(
  () => full.track?.id === track.value.id || state.track?.id === track.value.id || (props.sources.some((s) => s.id === state.track?.id) && state.queued === track.value.id),
)
const percent = (value: number) => Math.round(value * 100)
const shown = computed(() => CRITERIA.filter((c) => props.listening || c !== 'texture'))
const elsewhere = computed(() => track.value.link.startsWith('https://www.youtube.com/'))
const fame = computed(() => {
  if (elsewhere.value) return 'Absent de Deezer'
  const p = track.value.popularity
  return p >= 0.8 ? 'Parmi les plus écoutés sur Deezer' : p >= 0.4 ? 'Bien écouté sur Deezer' : 'Moins écouté sur Deezer'
})
</script>

<template>
  <li class="row" :class="{ open, current }" :data-track="track.id">
    <div class="line">
      <PlayButton :track="track" :size="56" />
      <h3>
        <button
        type="button"
        class="summary"
        :aria-label="`${track.title}, ${track.artist}${unmeasured ? '' : `, ${percent(entry.score)} sur 100`}${refining ? ', score provisoire' : ''}`"
        :aria-describedby="`reasons-${track.id}`"
        :aria-expanded="open"
        :aria-controls="open ? `detail-${track.id}` : undefined"
        @click="$emit('toggle')"
      >
        <span class="names">
          <strong :title="track.title">{{ track.title }}</strong>
          <span :title="track.artist"><span v-if="fresh" class="new">Nouveau</span>{{ track.artist }}</span>
          <span :id="`reasons-${track.id}`" class="reason">
            <span v-for="reason in reasons" :key="reason">{{ reason }}<span class="visually-hidden">. </span></span>
            <span v-if="!reasons.length">Peu de points communs avec ces réglages</span>
          </span>
        </span>
        <span class="facts">
          <span v-if="track.bpm">{{ Math.floor(track.bpm + 0.5) }} <abbr title="battements par minute">BPM</abbr></span>
          <span v-if="track.camelot" :title="track.key ?? undefined">{{ track.camelot }}</span>
        </span>
        <span class="score">
          <span class="number" :class="{ provisional: refining }" :title="refining ? 'Score provisoire, mesures en cours' : undefined">
            {{ unmeasured ? '…' : percent(entry.score) }}
          </span>
          <span class="gauge">
            <ScoreBar :entry="entry" />
            <span class="verdict">{{ unmeasured ? 'À mesurer' : refining ? 'Provisoire' : links.length ? 'Lien commun' : verdict(entry.score) }}</span>
          </span>
        </span>
        <Icon name="chevron" class="chevron" />
      </button>
      </h3>
      <div class="quick">
      <button
        type="button"
        class="icon whole"
        :class="{ lacking: withoutVideo.has(track.id) }"
        :aria-label="`Écouter ${track.title} en entier`"
        :title="withoutVideo.has(track.id) ? 'Pas de vidéo entière : Spotify ou Deezer, 30 secondes sans compte' : 'Écouter en entier'"
        @click="$emit('listen', track)"
      >
        <Icon name="full" /><span class="word" aria-hidden="true">Entier</span>
      </button>
      <button
        type="button"
        class="icon"
        :aria-pressed="saved"
        :aria-label="`${saved ? 'Retirer' : 'Ajouter'} ${track.title} ${saved ? 'de' : 'à'} ma sélection`"
        :title="saved ? 'Retirer de ma sélection' : 'Ajouter à ma sélection'"
        @click="toggleSaved(track)"
      >
        <Icon name="bookmark" :filled="saved" />
      </button>
      </div>
    </div>

    <div v-if="open" :id="`detail-${track.id}`" class="detail">
      <div v-if="links.length" class="against">
        <p class="hint">Le score commun retient surtout le lien le plus faible. Détail face à :</p>
        <div class="presets" role="group" aria-label="Titre de départ à comparer">
          <button v-for="(link, index) in links" :key="index" type="button" :aria-pressed="against === index" @click="against = index">
            {{ link.title }}, {{ percent(link.score) }}
          </button>
        </div>
      </div>
      <div v-if="track.waveform && source.waveform" class="duel">
        <p class="key source"><span>{{ source.title }}</span></p>
        <WaveCompare :source="source" :match="track" />
        <p class="key match"><span>{{ track.title }}</span></p>
      </div>
      <dl class="criteria">
        <div v-for="c in shown" :key="c" :data-criterion="c">
          <dt><span class="swatch" />{{ CRITERION_INFO[c].label }}</dt>
          <dd class="text">
            <template v-if="c === 'texture' && !track.analysed && refining">Écoute de l’extrait en cours</template>
            <template v-else>{{ criteria[c].text }}</template>
            <span v-if="criteria[c].confidence > 0 && criteria[c].confidence < 0.75" class="hint">
              Estimation, qui pèse moins dans le score
            </span>
          </dd>
          <dd class="points">{{ criteria[c].confidence > 0 ? percent(criteria[c].score) : '–' }}</dd>
        </div>
      </dl>
      <RadarChart
        v-if="track.mood && source.mood"
        :source="source.mood"
        :match="track.mood"
        :source-name="source.title"
        :match-name="track.title"
      />
      <p v-else class="hint">Ambiance non mesurée pour ce titre : la comparaison n’est pas disponible.</p>
      <div class="actions">
        <button type="button" class="button primary" @click="$emit('listen', track)">
          <Icon name="full" :size="18" />Écouter en entier
        </button>
        <button type="button" class="button" @click="$emit('explore', track.id)">
          <Icon name="search" :size="18" />Partir de ce titre
        </button>
        <button v-if="canAdd" type="button" class="text-button" title="Chercher ce qui est proche des deux à la fois" @click="$emit('add', track.id)">
          <Icon name="plus" :size="18" />Ajouter au départ
        </button>
        <button type="button" class="text-button" @click="$emit('artist', track.id)">
          <Icon name="book" :size="18" />Lire sur l’artiste
        </button>
        <a class="hint" :href="track.link" target="_blank" rel="noopener noreferrer">{{ fame }} (ouvre {{ elsewhere ? 'YouTube' : 'Deezer' }})</a>
      </div>
    </div>
  </li>
</template>
