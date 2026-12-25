<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import Icon from '../components/Icon.vue'
import PlayButton from '../components/PlayButton.vue'
import ResultRow from '../components/ResultRow.vue'
import WeightControls from '../components/WeightControls.vue'
import { CRITERIA, type Track } from '../types'
import { DEFAULT_WEIGHTS } from '../scoring'
import type { ExportRequest } from '../pendingExport'
import { positionToRestore } from '../route'
import { useFinder, views } from '../useFinder'
import { useLibrary } from '../useLibrary'
import { usePlayer } from '../usePlayer'

const PAGE = 20
const props = defineProps<{ id: number }>()
const emit = defineEmits<{ source: [track: Track]; explore: [id: number]; home: []; export: [request: ExportRequest] }>()

const { settings, source, ranked, filters, clearFilters, status, progress, failure, warnings, stats, load } = useFinder()
const { remember, toggleSaved, selectedIds } = useLibrary()
const player = usePlayer()
const position = positionToRestore()
const view = position ? views.get(props.id) : undefined
const openRow = ref<number | null>(view?.open ?? null)
const touched = ref(!!view)
const shown = ref(view?.shown ?? PAGE)
const controlsOpen = ref(window.matchMedia('(min-width: 960px)').matches)
const list = ref<HTMLElement>()
const settling = ref(false) // déplacements immédiats, sans animation

const visible = computed(() => ranked.value.slice(0, shown.value))
const busy = computed(() => status.value === 'loading' || status.value === 'refining')
const progressRatio = computed(() => (progress.value.total ? progress.value.done / progress.value.total : 0))
const savedSource = computed(() => !!source.value && selectedIds.value.has(source.value.id))
const silent = computed(() => CRITERIA.every((c) => settings.weights[c] === 0))
const tally = computed(() => {
  const compared = stats.value?.compared ?? 0
  const base = `${compared} titres comparés parmi ${stats.value?.candidates} candidats`
  if (!settings.perArtist || ranked.value.length >= compared) return base
  return `${base}, ${ranked.value.length} affichés (${settings.perArtist} par artiste au plus)`
})
const passing = computed(() => {
  const n = ranked.value.length
  return n > 1 ? `${n} titres passent tes filtres` : `${n} titre passe tes filtres`
})

watch(source, (track, before) => {
  if (!track) return
  emit('source', track)
  if (track.id !== before?.id) remember(track)
})

const row = (id: number | null) => (id ? list.value?.querySelector<HTMLElement>(`[data-track="${id}"]`) : null)
const focusedId = () => Number(document.activeElement?.closest<HTMLElement>('[data-track]')?.dataset.track) || null
const focused = () => ranked.value.find((r) => r.track.id === focusedId())?.track

/* À la fin de l'écoute, la liste se reclasse une fois. La ligne que l'on suit reste sous les yeux ;
   si l'on n'a encore touché à rien, le premier résultat s'ouvre pour montrer ce que contient le détail. */
watch(status, async (value) => {
  if (value !== 'done') return
  const playing = ranked.value.find((r) => r.track.id === player.state.track?.id)?.track
  if (playing) player.complete(playing)
  settling.value = true
  const hadFocus = focusedId()
  const followed = hadFocus ?? player.state.track?.id ?? openRow.value
  const before = row(followed)?.getBoundingClientRect().top
  const pristine = !touched.value && !followed && window.scrollY < 40
  if (pristine) openRow.value = ranked.value[0]?.track.id ?? null
  await nextTick()
  const after = row(followed)?.getBoundingClientRect().top
  if (before !== undefined && after !== undefined && window.scrollY > 0) window.scrollBy(0, after - before)
  // Déplacer une ligne dans la page peut lui faire perdre le focus : on le lui rend.
  if (hadFocus && focusedId() !== hadFocus) row(hadFocus)?.querySelector<HTMLElement>('.summary')?.focus({ preventScroll: true })
  await nextTick()
  settling.value = false
})
// Au retour en arrière, la position est rétablie une seule fois, dès que les lignes sont là.
if (view) {
  const unwatch = watch(
    () => visible.value.length,
    async (count) => {
      if (!count) return
      unwatch()
      await nextTick()
      window.scrollTo({ top: position })
    },
  )
}
load(props.id)
onBeforeUnmount(() => views.set(props.id, { shown: shown.value, open: openRow.value }))

async function toggleRow(id: number) {
  touched.value = true
  settling.value = true // ouvrir un détail n'est pas un reclassement : pas d'animation
  openRow.value = openRow.value === id ? null : id
  await nextTick()
  await nextTick()
  settling.value = false
}
// Une ligne sortante disparaît aussitôt : seuls les déplacements sont animés.
const leaveNow = (_: Element, done: () => void) => done()

/* Commandes au clavier, appelées par App */
async function move(step: 1 | -1) {
  touched.value = true
  const id = focusedId()
  const index = visible.value.findIndex((r) => r.track.id === id)
  const target = Math.max(0, index < 0 ? 0 : index + step)
  if (target >= shown.value && ranked.value.length > shown.value) {
    shown.value += PAGE
    await nextTick()
  }
  const button = row(ranked.value[target]?.track.id ?? null)?.querySelector<HTMLElement>('.summary')
  button?.focus()
  button?.scrollIntoView({ block: 'nearest' })
}
function listen() {
  const track = focused() ?? (player.state.track ? null : ranked.value[0]?.track)
  if (track) player.toggle(track)
  else player.resume()
}
function save() {
  const track = focused()
  if (track) toggleSaved(track)
}
/** Les titres dans l'ordre affiché, après celui de départ, sauf si son artiste est masqué. */
function makePlaylist() {
  if (!source.value) return
  const tracks = ranked.value.map((r) => r.track)
  emit('export', {
    name: `Proche de ${source.value.title}`,
    tracks: settings.hideSource ? tracks : [source.value, ...tracks],
    pick: true,
  })
}
const queue = () => ranked.value.map((r) => r.track)
defineExpose({ move, listen, save, queue })
</script>

<template>
  <section v-if="failure && !ranked.length" class="page">
    <h1 tabindex="-1">{{ failure.retry ? 'Recherche interrompue' : 'Titre introuvable' }}</h1>
    <div role="alert">
      <p class="intro">{{ failure.message }}</p>
    </div>
    <div class="actions">
      <button v-if="failure.retry" type="button" class="button" @click="load(id)">
        <Icon name="refresh" :size="18" />Réessayer
      </button>
      <button type="button" class="button" @click="emit('home')">
        <Icon name="search" :size="18" />Chercher un autre titre
      </button>
    </div>
  </section>

  <div v-else class="layout">
    <aside>
      <section class="origin" aria-label="Titre de départ">
        <template v-if="source">
          <PlayButton :track="source" :size="88" />
          <div>
            <h1 tabindex="-1">{{ source.title }}</h1>
            <p>{{ source.artist }}</p>
            <p class="facts">
              <span v-if="source.bpm">{{ Math.floor(source.bpm + 0.5) }} BPM</span>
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
        <template v-else>
          <span class="skeleton" style="width: 88px; height: 88px" />
          <div>
            <h1 tabindex="-1" class="visually-hidden">Recherche en cours</h1>
            <span class="skeleton" style="width: 80%; height: 22px" />
            <span class="skeleton" style="width: 55%; height: 16px" />
          </div>
        </template>
      </section>

      <details
        class="tuning"
        :open="controlsOpen"
        @toggle="controlsOpen = ($event.target as HTMLDetailsElement).open"
      >
        <summary>
          <Icon name="sliders" :size="18" />
          <h2>Ce qui compte pour toi</h2>
          <span v-if="filters" class="count">{{ filters }} filtre{{ filters > 1 ? 's' : '' }}</span>
          <Icon name="chevron" class="chevron" :size="18" />
        </summary>
        <WeightControls :settings="settings" :source-artist="source?.artist ?? 'l’artiste de départ'" />
      </details>
    </aside>

    <section class="results" aria-label="Résultats">
      <div class="heading">
        <h2>Morceaux proches</h2>
        <p v-if="busy" class="progress" role="status">
          {{ progress.total ? `${progress.message} ${progress.done}/${progress.total}` : progress.message }}
        </p>
        <p v-else-if="stats?.compared && !filters" class="progress">
          {{ tally }}
        </p>
        <button v-if="!busy && !silent && ranked.length" type="button" class="button make" aria-label="Créer une playlist" @click="makePlaylist">
          <Icon name="playlist" :size="18" /><span class="long">Créer une playlist</span><span class="short">Playlist</span>
        </button>
        <span v-if="busy" class="track" :class="{ waiting: !progress.total }" aria-hidden="true">
          <span :style="{ transform: `scaleX(${progress.total ? progressRatio : 0.3})` }" />
        </span>
      </div>
      <p v-if="filters && ranked.length" class="filtered">
        {{ passing }}, sur {{ stats?.compared ?? 'ceux trouvés' }}.
        <button type="button" class="text-button" @click="clearFilters">Retirer les filtres</button>
      </p>

      <div v-if="failure" class="notice" role="alert">
        <p>{{ failure.message }} Les résultats affichés sont incomplets.</p>
        <button type="button" class="text-button" @click="load(id)"><Icon name="refresh" :size="16" />Réessayer</button>
      </div>
      <div v-if="warnings.length" class="notice">
        <p v-for="warning in warnings" :key="warning">{{ warning }}</p>
        <button type="button" class="text-button" @click="load(id, true)">
          <Icon name="refresh" :size="16" />Relancer la recherche
        </button>
      </div>

      <ol v-if="status === 'loading'" class="rows" aria-hidden="true">
        <li v-for="n in 8" :key="n" class="row ghost">
          <span class="skeleton" style="width: 56px; height: 56px" />
          <span>
            <span class="skeleton" :style="{ width: `${38 + ((n * 17) % 30)}%`, height: '16px' }" />
            <span class="skeleton" :style="{ width: `${22 + ((n * 11) % 20)}%`, height: '13px' }" />
          </span>
        </li>
      </ol>
      <div v-else-if="silent" class="message" role="status">
        <p>Tous les critères sont à zéro : rien ne permet de classer les titres.</p>
        <button type="button" class="button" @click="Object.assign(settings.weights, DEFAULT_WEIGHTS)">
          Revenir au réglage équilibré
        </button>
      </div>
      <div v-else-if="source && visible.length" ref="list">
        <TransitionGroup tag="ol" :name="settling ? 'still' : 'rank'" class="rows" @leave="leaveNow">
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
      <div v-else class="message">
        <template v-if="filters && (stats?.compared || busy)">
          <p>Aucun résultat ne passe tes filtres.</p>
          <button type="button" class="button" @click="clearFilters">Retirer les filtres</button>
        </template>
        <p v-else-if="status === 'done'">
          Aucun morceau proche trouvé : ce titre est trop peu écouté pour être relié à d’autres. Essaie un titre plus
          connu du même artiste.
        </p>
        <p v-else>Recherche des titres sur Deezer…</p>
      </div>

      <button v-if="!silent && ranked.length > shown" type="button" class="button more" @click="shown += PAGE">
        Afficher {{ Math.min(PAGE, ranked.length - shown) }} titres de plus
      </button>
      <p v-else-if="filters && ranked.length > 5" class="filtered">
        Fin des titres filtrés.
        <button type="button" class="text-button" @click="clearFilters">Retirer les filtres</button>
      </p>
    </section>
  </div>
</template>
