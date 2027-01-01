<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onErrorCaptured, onMounted, ref, watch } from 'vue'
import ExportDialog from './components/ExportDialog.vue'
import FullPlayer from './components/FullPlayer.vue'
import Icon from './components/Icon.vue'
import PlayerBar from './components/PlayerBar.vue'
import SearchBox from './components/SearchBox.vue'
import example from './example.json'
import AboutPage from './pages/AboutPage.vue'
import AccountPage from './pages/AccountPage.vue'
import ArtistPage from './pages/ArtistPage.vue'
import HomePage from './pages/HomePage.vue'
import LegalPage from './pages/LegalPage.vue'
import PrivacyPage from './pages/PrivacyPage.vue'
import SharedPage from './pages/SharedPage.vue'
import RadioPage from './pages/RadioPage.vue'
import ResultsPage from './pages/ResultsPage.vue'
import SelectionPage from './pages/SelectionPage.vue'
import { takePending } from './pendingExport'
import { href, navigate, route, takeInvitation, takeNews, forgetInvitation, type Route } from './route'
import type { Playable, Track } from './types'
import { useAccount } from './useAccount'
import { useFull } from './useFull'
import { useLibrary } from './useLibrary'
import { usePlayer } from './usePlayer'
import { useProfiles } from './useProfiles'
import { useRadio } from './useRadio'
import { useToast } from './useToast'

const { selection } = useLibrary()
const { toast, show, dismiss } = useToast()
const { available, user, start, catchUp } = useAccount()
const { state: playing, resume, setQueue } = usePlayer()
const full = useFull()
const radio = useRadio()
const { slowed } = useProfiles()
const source = ref<Track | null>(null)
const player = ref<InstanceType<typeof PlayerBar>>()
const results = ref<InstanceType<typeof ResultsPage>>()
const playlist = ref<InstanceType<typeof ExportDialog>>()
const main = ref<HTMLElement>()
const offline = ref(!navigator.onLine)
const crashed = ref(false)

const explore = (...ids: number[]) => navigate({ name: 'results', ids })
/** Écoute sans fin à partir de ces titres. */
function endless(tracks: Parameters<typeof radio.begin>[0]) {
  // Depuis une recherche, son réglage slowed suit.
  const settings = route.value.name === 'results' ? { slowed: slowed.value } : {}
  navigate({ name: 'radio' })
  void radio.listenFree(tracks, settings)
}
const readArtist = (id: number) => navigate({ name: 'artist', id })
const go = (event: MouseEvent, to: Route) => {
  if (event.metaKey || event.ctrlKey || event.shiftKey) return // nouvel onglet : on laisse faire
  event.preventDefault()
  navigate(to)
}
const key = computed(() => {
  const to = route.value
  return to.name === 'results' ? `results-${to.ids}` : to.name === 'artist' ? `artist-${to.id}` : to.name
})
const TITLES = { missing: 'Page introuvable · Music Finder', home: 'Music Finder', results: 'Music Finder', selection: 'Ma sélection · Music Finder', radio: 'Mode infini · Music Finder', shared: 'Partage · Music Finder', about: 'Comment ça marche · Music Finder', account: 'Mon compte · Music Finder', artist: 'Music Finder', privacy: 'Confidentialité · Music Finder', legal: 'Mentions légales · Music Finder' }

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

function onSource(tracks: Track[]) {
  source.value = tracks[0]
  const [{ title, artist }] = tracks
  document.title = `${tracks.length > 1 ? tracks.map((t) => t.title).join(' + ') : `${title}, ${artist}`} · Music Finder`
}
const onArtist = (name: string) => (document.title = `${name} · Music Finder`)

function shortcuts(event: KeyboardEvent) {
  if (event.metaKey || event.ctrlKey || event.altKey) return
  const target = event.target as HTMLElement
  if (target.closest('dialog')) return
  if (target.closest('input:not([type=checkbox], [type=range]), textarea, select')) return
  const actions: Record<string, () => void> = {
    '/': () => document.querySelector<HTMLInputElement>('.search-input')?.focus(),
    '?': () => navigate({ name: 'about' }),
    j: () => results.value?.move(1),
    k: () => results.value?.move(-1),
    p: () => (results.value ? results.value.listen() : resume()),
    e: () => (results.value ? results.value.whole() : full.toggle()),
    s: () => results.value?.save(),
    c: () => player.value?.compare(),
  }
  // Avis du mode infini : la position des touches compte, pas leur signe (sur un clavier français, 1 s'écrit avec Maj).
  const verdicts: Record<string, () => void> = {
    Digit1: () => radio.judge('adore'), Digit2: () => radio.judge('aime'), Digit3: () => radio.judge('pas'), Digit4: radio.tire,
    Numpad1: () => radio.judge('adore'), Numpad2: () => radio.judge('aime'), Numpad3: () => radio.judge('pas'), Numpad4: radio.tire,
    KeyN: () => full.step(1),
  }
  const action = (radio.current.value && verdicts[event.code]) || actions[event.key.toLowerCase()]
  if (!action) return
  event.preventDefault()
  action()
}
// Le lecteur recouvre le bas de la page : la colonne de réglages en tient compte.
watch(() => !!playing.track, (open) => document.documentElement.classList.toggle('listening', open), { immediate: true })
watch(
  () => (full.state.track ? (full.state.folded ? 'folded' : 'open') : ''),
  (value) => {
    document.documentElement.classList.toggle('watching', value === 'open')
    document.documentElement.classList.toggle('watching-folded', value === 'folded')
  },
  { immediate: true },
)
const setOffline = () => {
  offline.value = !navigator.onLine
  if (!offline.value) void start()
}

/* Retour d'une page d'autorisation */
const PROBLEMS: Record<string, string> = {
  refus: 'Autorisation non donnée : rien n’a été changé.',
  expire: 'La demande de connexion a expiré. Recommence.',
}
const news = takeNews()
takeInvitation()
if (news.problem) {
  takePending() // l'export en attente n'a pas été autorisé
  show(PROBLEMS[news.problem] ?? 'La connexion n’a pas abouti. Réessaie dans un instant.')
}
void start().then(() => {
  if (user.value) forgetInvitation() // ne sert qu'à créer un compte
  if (news.connected === 'google' && user.value) show('Connecté. Ta sélection et tes profils sont enregistrés dans ton compte.')
})

onErrorCaptured((error) => {
  console.error(error)
  crashed.value = true
  return false
})
onMounted(() => {
  document.addEventListener('keydown', shortcuts)
  window.addEventListener('online', setOffline)
  window.addEventListener('offline', setOffline)
  document.addEventListener('visibilitychange', catchUp)
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', shortcuts)
  window.removeEventListener('online', setOffline)
  window.removeEventListener('offline', setOffline)
  document.removeEventListener('visibilitychange', catchUp)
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
        :href="href({ name: 'radio' })"
        :aria-current="route.name === 'radio' ? 'page' : undefined"
        @click="go($event, { name: 'radio' })"
      >
        <Icon name="infinite" :size="20" />
        <span class="label">Mode infini</span>
      </a>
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
        class="help"
        :href="href({ name: 'about' })"
        :aria-current="route.name === 'about' ? 'page' : undefined"
        @click="go($event, { name: 'about' })"
      >
        <span class="label">Comment ça marche</span><span class="mark" aria-hidden="true">?</span>
      </a>
      <a
        v-if="available"
        :href="href({ name: 'account' })"
        :aria-current="route.name === 'account' ? 'page' : undefined"
        @click="go($event, { name: 'account' })"
      >
        <span v-if="user" class="initial" aria-hidden="true">{{ [...user.name][0]?.toUpperCase() }}</span>
        <Icon v-else name="user" :size="18" />
        <span class="label">{{ user ? 'Mon compte' : 'Se connecter' }}</span>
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
    <RadioPage v-else-if="route.name === 'radio'" />
    <SharedPage v-else-if="route.name === 'shared'" :key="route.id" :id="route.id" @radio="navigate({ name: 'radio' })" @home="navigate({ name: 'home' })" />
    <SelectionPage v-else-if="route.name === 'selection'" @endless="endless" @explore="explore" @home="navigate({ name: 'home' })" @account="navigate({ name: 'account' })" @export="playlist?.open($event)" />
    <AboutPage v-else-if="route.name === 'about'" />
    <PrivacyPage v-else-if="route.name === 'privacy'" />
    <LegalPage v-else-if="route.name === 'legal'" />
    <ArtistPage v-else-if="route.name === 'artist'" :id="route.id" :key="key" @explore="explore" @home="navigate({ name: 'home' })" @title="onArtist" />
    <AccountPage v-else-if="route.name === 'account'" @selection="navigate({ name: 'selection' })" />
    <section v-else-if="route.name === 'missing'" class="page">
      <h1 tabindex="-1">Page introuvable</h1>
      <p class="intro">Cette adresse ne mène à aucun titre ni à aucune page. Le lien est peut-être incomplet.</p>
      <button type="button" class="button" @click="navigate({ name: 'home' })">
        <Icon name="search" :size="18" />Chercher un titre
      </button>
    </section>
    <ResultsPage v-else :ids="route.ids" :key="key" ref="results" @endless="endless" @source="onSource" @explore="explore" @artist="readArtist" @home="navigate({ name: 'home' })" @export="playlist?.open($event)" />
  </main>
  <footer class="site">
    <a :href="href({ name: 'about' })" @click="go($event, { name: 'about' })">Comment ça marche</a>
    <a :href="href({ name: 'privacy' })" @click="go($event, { name: 'privacy' })">Confidentialité</a>
    <a :href="href({ name: 'legal' })" @click="go($event, { name: 'legal' })">Mentions légales</a>
  </footer>
  <ExportDialog ref="playlist" />

  <div class="dock">
    <div class="toasts" role="status" aria-live="polite">
      <p v-if="toast" class="toast">
        {{ toast.message }}
        <button v-if="toast.undo" type="button" @click="toast.undo(), dismiss()">Annuler</button>
      </p>
    </div>
    <FullPlayer />
    <PlayerBar ref="player" :source="source" />
  </div>
</template>
