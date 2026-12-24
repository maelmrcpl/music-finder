<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import Icon from './components/Icon.vue'
import PlayButton from './components/PlayButton.vue'
import PlayerBar from './components/PlayerBar.vue'
import ResultRow from './components/ResultRow.vue'
import SearchBox from './components/SearchBox.vue'
import WeightControls from './components/WeightControls.vue'
import { useFinder } from './useFinder'
import { usePlayer } from './usePlayer'

const PAGE = 20
const EXAMPLES = [
  { id: 3135556, artist: 'Daft Punk', title: 'Harder Better Faster Stronger' },
  { id: 653159322, artist: 'PNL', title: 'Au DD' },
  { id: 3129748, artist: 'Massive Attack', title: 'Teardrop' },
]

const finder = useFinder()
const { settings, trackId, source, ranked, status, progress, failure, warnings, stats } = finder
const { close: closePlayer } = usePlayer()
const openRow = ref<number | null>(null)
const touched = ref(false)
const shown = ref(PAGE)
const controlsOpen = ref(window.matchMedia('(min-width: 960px)').matches)

const visible = computed(() => ranked.value.slice(0, shown.value))
const busy = computed(() => status.value === 'loading' || status.value === 'refining')
const progressRatio = computed(() => (progress.value.total ? progress.value.done / progress.value.total : 0))

function go(id: number, push = true) {
  touched.value = false
  openRow.value = null
  shown.value = PAGE
  closePlayer()
  if (push) history.pushState({}, '', `?titre=${id}`)
  finder.load(id)
  window.scrollTo({ top: 0 })
}

function home(push = true) {
  closePlayer()
  finder.reset()
  document.title = 'Music Finder'
  if (push) history.pushState({}, '', location.pathname)
}

function readUrl() {
  const id = Number(new URLSearchParams(location.search).get('titre'))
  if (Number.isInteger(id) && id > 0) go(id, false)
  else home(false)
}

function toggleRow(id: number) {
  touched.value = true
  openRow.value = openRow.value === id ? null : id
}

// Une ligne sortante disparaît aussitôt : seuls les déplacements sont animés.
const leaveNow = (_: Element, done: () => void) => done()

// Le premier résultat s'ouvre seul une fois la recherche finie : il montre ce que contient le détail.
watch(status, (value) => {
  if (value === 'done' && !touched.value) openRow.value = ranked.value[0]?.track.id ?? null
})
watch(source, (track) => {
  if (track) document.title = `${track.title}, ${track.artist} · Music Finder`
})

onMounted(() => {
  window.addEventListener('popstate', readUrl)
  readUrl()
})
</script>

<template>
  <header v-if="trackId" class="topbar">
    <button type="button" class="brand" aria-label="Music Finder, retour à l’accueil" @click="home()">
      <img src="/favicon.svg" alt="" width="32" height="32" />
      <span>Music Finder</span>
    </button>
    <SearchBox @select="go($event.id)" />
  </header>

  <main v-if="!trackId" class="welcome">
    <h1>Trouve des morceaux qui sonnent vraiment pareil</h1>
    <p>
      Donne un titre. L’outil écoute les extraits, compare tempo, tonalité, ambiance, texture et affinités, puis
      explique chaque rapprochement.
    </p>
    <SearchBox large @select="go($event.id)" />
    <div class="examples">
      <span id="examples">Quelques exemples</span>
      <ul aria-labelledby="examples">
        <li v-for="example in EXAMPLES" :key="example.id">
          <button type="button" class="button" @click="go(example.id)">
            {{ example.title }}<span>{{ example.artist }}</span>
          </button>
        </li>
      </ul>
    </div>
    <p class="hint">Les liens Deezer, Spotify et YouTube fonctionnent aussi.</p>
  </main>

  <main v-else class="layout">
    <aside>
      <section class="source" aria-label="Titre de départ">
        <template v-if="source">
          <PlayButton :track="source" :size="88" />
          <div>
            <h1>{{ source.title }}</h1>
            <p>{{ source.artist }}</p>
            <p class="facts">
              <span v-if="source.bpm">{{ Math.round(source.bpm) }} BPM</span>
              <span v-if="source.key">{{ source.key }} ({{ source.camelot }})</span>
            </p>
          </div>
          <p v-if="source.tags.length" class="tags">{{ source.tags.slice(0, 6).join(', ') }}</p>
        </template>
        <template v-else-if="status !== 'failed'">
          <span class="skeleton" style="width: 88px; height: 88px" />
          <div>
            <span class="skeleton" style="width: 80%; height: 22px" />
            <span class="skeleton" style="width: 55%; height: 16px" />
          </div>
        </template>
      </section>

      <details class="tuning" :open="controlsOpen" @toggle="controlsOpen = ($event.target as HTMLDetailsElement).open">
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
          {{ stats.compared }} titres comparés en détail sur {{ stats.candidates }} candidats
          <button type="button" class="icon" aria-label="Relancer la recherche" title="Relancer la recherche" @click="finder.load(trackId, true)">
            <Icon name="refresh" :size="18" />
          </button>
        </p>
        <span v-if="busy" class="track" :class="{ waiting: !progress.total }" aria-hidden="true">
          <span :style="{ transform: `scaleX(${progress.total ? progressRatio : 0.3})` }" />
        </span>
      </div>

      <div v-if="failure" class="message" role="alert">
        <p>{{ failure }}</p>
        <button type="button" class="button" @click="finder.load(trackId)">Réessayer</button>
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
      <TransitionGroup v-else-if="source && visible.length" tag="ol" name="rank" class="rows" @leave="leaveNow">
        <ResultRow
          v-for="entry in visible"
          :key="entry.track.id"
          :entry="entry"
          :source="source"
          :open="openRow === entry.track.id"
          :refining="status === 'refining'"
          @toggle="toggleRow(entry.track.id)"
          @explore="go"
        />
      </TransitionGroup>
      <div v-else-if="status === 'done'" class="message">
        <p v-if="stats?.compared">Tous les résultats sont masqués par tes réglages.</p>
        <p v-else>Aucun morceau proche trouvé : ce titre est trop peu écouté pour être relié à d’autres. Essaie un titre plus connu du même artiste.</p>
      </div>

      <button v-if="status !== 'loading' && ranked.length > shown" type="button" class="button more" @click="shown += PAGE">
        Afficher {{ Math.min(PAGE, ranked.length - shown) }} titres de plus
      </button>
    </section>
  </main>

  <PlayerBar :source="source" />
</template>
