<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onErrorCaptured, onMounted, ref, watch } from 'vue'
import Icon from './components/Icon.vue'
import PlayerBar from './components/PlayerBar.vue'
import SearchBox from './components/SearchBox.vue'
import example from './example.json'
import AboutPage from './pages/AboutPage.vue'
import HomePage from './pages/HomePage.vue'
import ResultsPage from './pages/ResultsPage.vue'
import SelectionPage from './pages/SelectionPage.vue'
import { href, navigate, route, type Route } from './route'
import type { Playable, Track } from './types'
import { useLibrary } from './useLibrary'
import { usePlayer } from './usePlayer'
import { useToast } from './useToast'

const { selection } = useLibrary()
const { toast, dismiss } = useToast()
const { state: playing, resume, setQueue } = usePlayer()
const source = ref<Track | null>(null)
const player = ref<InstanceType<typeof PlayerBar>>()
const results = ref<InstanceType<typeof ResultsPage>>()
const main = ref<HTMLElement>()
const offline = ref(!navigator.onLine)
const crashed = ref(false)

const explore = (id: number) => navigate({ name: 'results', id })
const go = (event: MouseEvent, to: Route) => {
  if (event.metaKey || event.ctrlKey || event.shiftKey) return // nouvel onglet : on laisse faire
  event.preventDefault()
  navigate(to)
}
const key = computed(() => (route.value.name === 'results' ? `results-${route.value.id}` : route.value.name))
const TITLES = { missing: 'Page introuvable · Music Finder', home: 'Music Finder', results: 'Music Finder', selection: 'Ma sélection · Music Finder', about: 'Comment ça marche · Music Finder' }

watch(
  key,
  async (_, before) => {
    crashed.value = false
    // À l'accueil, la comparaison porte sur l'exemple affiché.
    source.value = route.value.name === 'home' ? (example.source as Track) : null
    document.title = TITLES[route.value.name]
    setQueue(() => (route.value.name === 'selection' ? (selection.value as Playable[]) : (results.value?.queue() ?? [])))
    if (before === undefined) return
    await nextTick()
    // Annonce la nouvelle page aux lecteurs d'écran.
    main.value?.querySelector<HTMLElement>('h1')?.focus({ preventScroll: true })
  },
  { immediate: true },
)

function onSource(track: Track) {
  source.value = track
  document.title = `${track.title}, ${track.artist} · Music Finder`
}

function shortcuts(event: KeyboardEvent) {
  if (event.metaKey || event.ctrlKey || event.altKey) return
  const target = event.target as HTMLElement
  if (target.closest('input:not([type=checkbox], [type=range]), textarea, select')) return
  const actions: Record<string, () => void> = {
    '/': () => document.querySelector<HTMLInputElement>('.search-input')?.focus(),
    '?': () => navigate({ name: 'about' }),
    j: () => results.value?.move(1),
    k: () => results.value?.move(-1),
    p: () => (results.value ? results.value.listen() : resume()),
    s: () => results.value?.save(),
    c: () => player.value?.compare(),
  }
  const action = actions[event.key.toLowerCase()]
  if (!action) return
  event.preventDefault()
  action()
}
// Le lecteur recouvre le bas de la page : la colonne de réglages en tient compte.
watch(() => !!playing.track, (open) => document.documentElement.classList.toggle('listening', open), { immediate: true })
const setOffline = () => (offline.value = !navigator.onLine)

onErrorCaptured((error) => {
  console.error(error)
  crashed.value = true
  return false
})
onMounted(() => {
  document.addEventListener('keydown', shortcuts)
  window.addEventListener('online', setOffline)
  window.addEventListener('offline', setOffline)
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', shortcuts)
  window.removeEventListener('online', setOffline)
  window.removeEventListener('offline', setOffline)
})
const reload = () => location.reload()
</script>

<template>
  <a class="skip" href="#contenu">Aller au contenu</a>
  <header class="topbar">
    <a class="brand" :href="href({ name: 'home' })" @click="go($event, { name: 'home' })">
      <img src="/favicon.svg" alt="" width="32" height="32" />
      <span>Music Finder</span>
    </a>
    <SearchBox v-if="route.name !== 'home'" @select="explore($event.id)" />
    <nav aria-label="Pages">
      <a
        :href="href({ name: 'selection' })"
        :aria-current="route.name === 'selection' ? 'page' : undefined"
        @click="go($event, { name: 'selection' })"
      >
        <Icon name="bookmark" :size="18" :filled="route.name === 'selection'" />
        <span class="label">Ma sélection</span>
        <span v-if="selection.length" class="count">{{ selection.length }}</span>
      </a>
      <a
        :href="href({ name: 'about' })"
        :aria-current="route.name === 'about' ? 'page' : undefined"
        @click="go($event, { name: 'about' })"
      >
        <span class="label">Comment ça marche</span><span class="mark" aria-hidden="true">?</span>
      </a>
    </nav>
  </header>
  <p v-if="offline" class="notice wide" role="status">
    Tu es hors ligne : seules les recherches déjà faites restent disponibles, sans les extraits.
  </p>

  <main id="contenu" ref="main" tabindex="-1">
    <div v-if="crashed" class="page">
      <div class="message" role="alert">
        <p>Cette page a rencontré un problème. Tes réglages et ta sélection sont conservés.</p>
        <button type="button" class="button" @click="reload">Recharger la page</button>
      </div>
    </div>
    <HomePage v-else-if="route.name === 'home'" @select="explore" />
    <SelectionPage v-else-if="route.name === 'selection'" @explore="explore" @home="navigate({ name: 'home' })" />
    <AboutPage v-else-if="route.name === 'about'" />
    <section v-else-if="route.name === 'missing'" class="page">
      <h1 tabindex="-1">Page introuvable</h1>
      <p class="intro">Cette adresse ne mène à aucun titre ni à aucune page. Le lien est peut-être incomplet.</p>
      <button type="button" class="button" @click="navigate({ name: 'home' })">
        <Icon name="search" :size="18" />Chercher un titre
      </button>
    </section>
    <ResultsPage v-else :id="route.id" :key="key" ref="results" @source="onSource" @explore="explore" @home="navigate({ name: 'home' })" />
  </main>

  <div class="dock">
    <div class="toasts" role="status" aria-live="polite">
      <p v-if="toast" class="toast">
        {{ toast.message }}
        <button v-if="toast.undo" type="button" @click="toast.undo(), dismiss()">Annuler</button>
      </p>
    </div>
    <PlayerBar ref="player" :source="source" />
  </div>
</template>
