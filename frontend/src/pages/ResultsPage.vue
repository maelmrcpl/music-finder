<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import Icon from '../components/Icon.vue'
import PlayButton from '../components/PlayButton.vue'
import ResultRow from '../components/ResultRow.vue'
import WeightControls from '../components/WeightControls.vue'
import type { Track } from '../types'
import { useFinder } from '../useFinder'
import { useLibrary } from '../useLibrary'
import { usePlayer } from '../usePlayer'

const PAGE = 20
const props = defineProps<{ id: number }>()
const emit = defineEmits<{ source: [track: Track]; explore: [id: number]; home: [] }>()

const { settings, source, ranked, filtering, clearFilters, status, progress, failure, warnings, stats, load } = useFinder()
const { remember, toggleSaved, selectedIds } = useLibrary()
const player = usePlayer()
const openRow = ref<number | null>(null)
const touched = ref(false)
const shown = ref(PAGE)
const controlsOpen = ref(window.matchMedia('(min-width: 960px)').matches)
const list = ref<HTMLElement>()

const visible = computed(() => ranked.value.slice(0, shown.value))
const busy = computed(() => status.value === 'loading' || status.value === 'refining')
const progressRatio = computed(() => (progress.value.total ? progress.value.done / progress.value.total : 0))
const savedSource = computed(() => !!source.value && selectedIds.value.has(source.value.id))

watch(source, (track, before) => {
  if (!track) return
  emit('source', track)
  if (track.id !== before?.id) remember(track)
})
// Le premier résultat s'ouvre seul une fois la recherche finie : il montre ce que contient le détail.
watch(status, (value) => {
  if (value === 'done' && !touched.value) openRow.value = ranked.value[0]?.track.id ?? null
})
load(props.id)

function toggleRow(id: number) {
  touched.value = true
  openRow.value = openRow.value === id ? null : id
}
// Une ligne sortante disparaît aussitôt : seuls les déplacements sont animés.
const leaveNow = (_: Element, done: () => void) => done()

/* Commandes au clavier, appelées par App */
const buttons = () => [...(list.value?.querySelectorAll<HTMLButtonElement>('.summary') ?? [])]
const focusedId = () => Number(document.activeElement?.closest<HTMLElement>('[data-track]')?.dataset.track) || null
const focused = () => ranked.value.find((r) => r.track.id === focusedId())?.track

async function move(step: 1 | -1) {
  const id = focusedId()
  const index = visible.value.findIndex((r) => r.track.id === id)
  const target = index < 0 ? 0 : index + step
  if (target >= shown.value && ranked.value.length > shown.value) {
    shown.value += PAGE
    await nextTick()
  }
  const button = buttons()[Math.max(0, target)]
  button?.focus()
  button?.scrollIntoView({ block: 'nearest' })
}
function listen() {
  const track = focused() ?? (player.state.track ? null : ranked.value[0]?.track)
  if (track) player.toggle(track)
  else if (player.state.track) player.toggle({ ...player.state.track } as Track)
}
function save() {
  const track = focused()
  if (track) toggleSaved(track)
}
const queue = () => ranked.value.map((r) => r.track)
defineExpose({ move, listen, save, queue })
</script>

<template>
  <div class="layout">
    <aside>
      <section class="origin" aria-label="Titre de départ">
        <template v-if="source">
          <PlayButton :track="source" :size="88" />
          <div>
            <h1 tabindex="-1">{{ source.title }}</h1>
            <p>{{ source.artist }}</p>
            <p class="facts">
              <span v-if="source.bpm">{{ Math.round(source.bpm) }} BPM</span>
              <span v-if="source.key">{{ source.key }} ({{ source.camelot }})</span>
            </p>
          </div>
          <p v-if="source.tags.length" class="tags">{{ source.tags.slice(0, 6).join(', ') }}</p>
          <div class="source-actions">
            <button type="button" class="text-button" :aria-pressed="savedSource" @click="toggleSaved(source)">
              <Icon name="bookmark" :size="16" :filled="savedSource" />{{ savedSource ? 'Dans ma sélection' : 'Ajouter à ma sélection' }}
            </button>
            <a class="text-button" :href="source.link" target="_blank" rel="noopener noreferrer">
              <Icon name="external" :size="16" />Deezer
            </a>
          </div>
        </template>
        <template v-else-if="status !== 'failed'">
          <span class="skeleton" style="width: 88px; height: 88px" />
          <div>
            <h1 tabindex="-1" class="visually-hidden">Recherche en cours</h1>
            <span class="skeleton" style="width: 80%; height: 22px" />
            <span class="skeleton" style="width: 55%; height: 16px" />
          </div>
        </template>
        <h1 v-else tabindex="-1" class="visually-hidden">Recherche interrompue</h1>
      </section>

      <details
        v-if="status !== 'failed'"
        class="tuning"
        :open="controlsOpen"
        @toggle="controlsOpen = ($event.target as HTMLDetailsElement).open"
      >
        <summary>
          <Icon name="sliders" :size="18" />Ce qui compte pour toi
          <Icon name="chevron" class="chevron" :size="18" />
        </summary>
        <WeightControls :model-value="settings" :source-artist="source?.artist ?? 'l’artiste de départ'" />
      </details>
    </aside>

    <section class="results" aria-label="Résultats">
      <div class="heading">
        <h2>Morceaux proches</h2>
        <p v-if="busy" class="progress" role="status">
          {{ progress.total ? `${progress.message} ${progress.done}/${progress.total}` : progress.message }}
        </p>
        <p v-else-if="stats?.compared" class="progress">
          <template v-if="filtering">{{ ranked.length }} affichables sur {{ stats.compared }}</template>
          <template v-else>{{ stats.compared }} titres comparés en détail sur {{ stats.candidates }} candidats</template>
          <button type="button" class="icon" aria-label="Relancer la recherche" title="Relancer la recherche" @click="load(id, true)">
            <Icon name="refresh" :size="18" />
          </button>
        </p>
        <span v-if="busy" class="track" :class="{ waiting: !progress.total }" aria-hidden="true">
          <span :style="{ transform: `scaleX(${progress.total ? progressRatio : 0.3})` }" />
        </span>
      </div>

      <div v-if="failure" class="message" role="alert">
        <p>{{ failure.message }}</p>
        <div class="actions">
          <button v-if="failure.retry" type="button" class="button" @click="load(id)">
            <Icon name="refresh" :size="18" />Réessayer
          </button>
          <button type="button" class="button" @click="emit('home')">
            <Icon name="search" :size="18" />Chercher un autre titre
          </button>
        </div>
      </div>
      <p v-for="warning in warnings" :key="warning" class="notice">{{ warning }}</p>

      <ol v-if="status === 'loading'" class="rows" aria-hidden="true">
        <li v-for="n in 8" :key="n" class="row ghost">
          <span class="skeleton" style="width: 56px; height: 56px" />
          <span>
            <span class="skeleton" :style="{ width: `${38 + ((n * 17) % 30)}%`, height: '16px' }" />
            <span class="skeleton" :style="{ width: `${22 + ((n * 11) % 20)}%`, height: '13px' }" />
          </span>
        </li>
      </ol>
      <div v-else-if="source && visible.length" ref="list">
        <TransitionGroup tag="ol" name="rank" class="rows" @leave="leaveNow">
          <ResultRow
            v-for="entry in visible"
            :key="entry.track.id"
            :entry="entry"
            :source="source"
            :open="openRow === entry.track.id"
            :refining="status === 'refining'"
            @toggle="toggleRow(entry.track.id)"
            @explore="emit('explore', $event)"
          />
        </TransitionGroup>
      </div>
      <div v-else-if="status === 'done' || (status === 'refining' && filtering)" class="message">
        <template v-if="filtering && (stats?.compared || busy)">
          <p>Aucun résultat ne passe tes filtres.</p>
          <button type="button" class="button" @click="clearFilters">Retirer les filtres</button>
        </template>
        <p v-else>
          Aucun morceau proche trouvé : ce titre est trop peu écouté pour être relié à d’autres. Essaie un titre plus
          connu du même artiste.
        </p>
      </div>

      <button v-if="ranked.length > shown" type="button" class="button more" @click="shown += PAGE">
        Afficher {{ Math.min(PAGE, ranked.length - shown) }} titres de plus
      </button>
    </section>
  </div>
</template>
