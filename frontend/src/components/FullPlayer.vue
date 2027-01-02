<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { checkVideo } from '../api'
import { excerptsOnly } from '../device'
import { searchOn, spotifyId } from '../links'
import { SERVICES, useFull, type Service } from '../useFull'
import { useMini } from '../useMini'
import { useProfiles } from '../useProfiles'
import { useRadio } from '../useRadio'
import { useToast } from '../useToast'
import AddToProfile from './AddToProfile.vue'
import Icon from './Icon.vue'
import MiniPlayer from './MiniPlayer.vue'
import VerdictButtons from './VerdictButtons.vue'

const { state, onlyWhole, main, preview, prefer, next, previous, upcoming, ownVideos, forgetVideo, available, accept, choose, useVideo, useSpotify, ownSpotify, step, fold, unfold, close, attach, detach, retry, listenExcerpts, chainExcerpts, openSpotify } = useFull()

const { current: endless, state: radio, choose: switchProfile } = useRadio()
const { show } = useToast()
const { profiles, profile, unsaved } = useProfiles()
// Un profil sans titre de départ n'a rien à jouer : le choisir ici couperait le mode infini.
const switchable = computed(() => [...(unsaved.value ? [profile.value] : []), ...profiles.value.filter((p) => p.id === profile.value.id || p.station.seeds.length)])
const stage = ref<HTMLElement>()
const { pane, small, supported, open: openMini, close: closeMini } = useMini()
// Hauteur réelle du lecteur : la page réserve la même place, pour que rien ne reste caché dessous.
const card = ref<HTMLElement>()
const reserve = (height: number) => document.documentElement.style.setProperty('--player', `${Math.ceil(height)}px`)
const sizes = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(([entry]) => reserve((entry.target as HTMLElement).offsetHeight))
watch(card, (element) => {
  sizes?.disconnect()
  if (element) sizes?.observe(element)
  else reserve(0)
}, { flush: 'post' })
// La scène n'existe que pendant une écoute.
watch(stage, (element, before) => (element ? attach(element) : before && detach(before)), { flush: 'post' })
onBeforeUnmount(() => {
  sizes?.disconnect()
  if (stage.value) detach(stage.value)
  closeMini()
})

const advice = excerptsOnly
  ? 'Pour des titres entiers, choisis YouTube.'
  : 'Pour les titres entiers, ouvre Spotify, connecte-toi si besoin, clique une fois dans sa page, puis reviens ici.'
const service = computed(() => (state.service ? SERVICES[state.service] : null))
/* Vidéo ou titre Spotify indiqué par l'utilisateur */
const pasteLabel = computed(() => {
  if (state.service === 'spotify') return 'Mauvais titre ?'
  if (main.value === 'spotify' && !available.value.includes('spotify')) return 'J’ai son lien Spotify'
  return available.value.includes('youtube') ? 'Mauvaise vidéo ?' : 'Ajouter un lien'
})
const pasting = ref(false)
const link = ref('')
const problem = ref('')
const checking = ref(false)
watch(() => state.track?.id, () => {
  pasting.value = false
  link.value = problem.value = ''
})
async function submit() {
  const id = state.track?.id
  const spotify = spotifyId(link.value)
  if (id && spotify) {
    pasting.value = false
    link.value = problem.value = ''
    return useSpotify(id, spotify)
  }
  checking.value = true
  problem.value = ''
  try {
    const video = await checkVideo(link.value.trim())
    if (state.track?.id !== id) return
    pasting.value = false
    link.value = ''
    useVideo(video.id)
  } catch (error) {
    problem.value = error instanceof TypeError ? 'Le serveur ne répond pas.' : (error as Error).message
  } finally {
    checking.value = false
  }
}
const options = ref(false) // sur mobile, la place manque : les réglages se déplient
function pick(id: Service) {
  if (state.service === id && state.phase !== 'failed') return
  void act(() => choose(id))
  if (state.queue.length > 1 || endless.value) show(id === 'deezer' ? 'Deezer pour ce titre seulement' : `${SERVICES[id].name} pour toute l’écoute`)
}
/** Autre service avant d'avoir donné son accord : le bouton change de sens, le clavier reste dessus. */
async function switchOffer(id: Service) {
  choose(id)
  await nextTick()
  card.value?.querySelector<HTMLElement>('.ask .primary')?.focus()
}
/** Le bouton cliqué disparaît avec son message : le clavier reste dans le lecteur. */
async function act(action: () => void) {
  action()
  await nextTick()
  if (document.activeElement === document.body) card.value?.focus({ preventScroll: true })
}
// Plus rien chez Spotify dans la liste, mais le mode infini cherche déjà d'autres titres : ce n'est pas une panne.
const replacing = computed(() => state.exhausted && !!endless.value && radio.loading)
</script>

<template>
  <section v-if="state.track" ref="card" tabindex="-1" class="full" :class="[state.service, state.phase, { folded: state.folded }]" aria-label="Lecteur de titres entiers">
    <header>
      <button v-if="state.folded" type="button" class="round small" :aria-label="`Reprendre ${state.track.title} en entier`" @click="unfold()">
        <Icon name="play" :size="18" />
      </button>
      <p class="now">
        <strong>{{ state.track.title }}</strong>
        <span>{{ state.folded ? 'Titre entier en pause' : state.track.artist }}</span>
      </p>
      <button v-if="supported && !state.folded && !pane && state.service === 'youtube'" type="button" class="icon" aria-label="Petite fenêtre au premier plan" title="Petite fenêtre au premier plan" @click="openMini">
        <Icon name="window" :size="18" />
      </button>
      <button v-if="!state.folded" type="button" class="icon" aria-label="Mettre en pause et réduire" title="Mettre en pause et réduire" @click="fold">
        <Icon name="chevron" :size="18" />
      </button>
      <button type="button" class="icon" aria-label="Fermer le lecteur entier" title="Fermer" @click="close">
        <Icon name="close" :size="18" />
      </button>
    </header>

    <div v-show="!state.folded" class="screen">
      <!-- Rien ne se pose sur le lecteur du service : les messages le remplacent ou se placent dessous. -->
      <div v-if="!pane || small" v-show="state.phase === 'playing'" ref="stage" class="stage" />
      <div v-else class="cover-stage">
        <p>La vidéo joue dans la petite fenêtre.</p>
        <button type="button" class="button" @click="closeMini">La remettre ici</button>
      </div>
      <MiniPlayer v-if="pane" />
      <div v-if="state.phase === 'searching' || replacing" class="cover-stage" role="status">
        <img v-if="state.track.cover" :src="state.track.cover" alt="" width="96" height="96" />
        <p><span class="spinner" />{{ replacing ? (main === 'spotify' ? `« ${state.track.title} » est introuvable sur Spotify. Recherche d’un titre proche.` : 'Recherche d’un titre proche') : state.message || 'Recherche du titre entier' }}</p>
      </div>
      <div v-else-if="state.phase === 'asking' && service" class="cover-stage ask">
        <img v-if="state.track.cover" :src="state.track.cover" alt="" width="96" height="96" />
        <p v-if="state.message" role="status">{{ state.message }}</p>
        <p v-if="state.service !== 'youtube'">
          {{ state.message || available.includes('youtube') ? '' : 'Pas de vidéo entière connue pour ce titre.' }}
          Avec {{ service.name }} : en entier si tu y es connecté, sinon 30 secondes.
        </p>
        <button type="button" class="button primary" @click="accept"><Icon name="play" :size="18" />Écouter avec {{ service.name }}</button>
        <button v-if="state.service === 'youtube' && available.includes('spotify')" type="button" class="text-button" @click="switchOffer('spotify')">Plutôt avec Spotify</button>
        <button v-else-if="state.service === 'spotify' && available.includes('youtube')" type="button" class="text-button" @click="switchOffer('youtube')">Plutôt avec YouTube</button>
        <p class="hint">
          Le lecteur vient de {{ service.name }}, qui peut déposer des cookies. Ton accord est retenu, et se retire dans
          « Confidentialité ».
        </p>
      </div>
      <div v-else-if="state.phase === 'failed'" class="cover-stage" role="alert">
        <p>{{ state.message }}</p>
        <button v-if="state.exhausted && main === 'spotify'" type="button" class="button primary" @click="act(() => prefer('youtube'))">
          <Icon name="play" :size="18" />Continuer avec YouTube
        </button>
        <button v-else-if="state.exhausted" type="button" class="button primary" @click="listenExcerpts">
          <Icon name="play" :size="18" />Écouter les extraits
        </button>
        <template v-else>
          <button type="button" class="button" @click="act(retry)"><Icon name="refresh" :size="18" />Réessayer</button>
          <button v-if="main === 'spotify' && available.includes('youtube')" type="button" class="button" @click="act(() => prefer('youtube'))">Écouter avec YouTube</button>
        </template>
      </div>
    </div>

    <footer v-show="!state.folded">
      <p v-if="state.message && state.phase === 'playing'" class="hint" role="status">{{ state.message }}</p>
      <p v-if="state.waking && state.phase === 'playing' && service" class="hint waking" role="status"><span class="spinner" />Chargement de {{ service.name }}</p>
      <div v-if="state.cut" class="advice" role="status">
        <p>Extrait terminé. {{ advice }}</p>
        <button v-if="!excerptsOnly" type="button" class="button primary" @click="openSpotify">Ouvrir Spotify</button>
        <button type="button" class="button" :class="{ primary: excerptsOnly }" @click="act(() => prefer('youtube'))">Continuer avec YouTube</button>
        <button v-if="next || endless" type="button" class="button" @click="act(chainExcerpts)">Enchaîner les extraits</button>
      </div>
      <div v-else-if="preview" class="advice" role="status">
        <p>Extrait de 30 secondes. {{ advice }}</p>
        <button v-if="!excerptsOnly" type="button" class="button primary" @click="openSpotify">Ouvrir Spotify</button>
        <button v-if="available.includes('youtube')" type="button" class="button" @click="act(() => choose('youtube'))">Revenir à YouTube</button>
      </div>
      <div v-else-if="state.stalled" class="advice" role="status">
        <p>Spotify attend : appuie sur lecture dans son lecteur.</p>
        <button v-if="available.includes('youtube')" type="button" class="button" @click="act(() => choose('youtube'))">Revenir à YouTube</button>
      </div>
      <p v-else-if="state.service === 'deezer' && state.phase === 'playing'" class="hint">
        Titre entier si tu es connecté à Deezer dans ce navigateur, sinon 30 secondes.
      </p>
      <VerdictButtons v-if="endless" />
      <AddToProfile :tracks="[state.track]" />
      <label v-if="endless && switchable.length > 1" class="field">
        Profil écouté
        <select :value="profile.id" @change="switchProfile(($event.target as HTMLSelectElement).value)">
          <option v-for="p in switchable" :key="p.id" :value="p.id">{{ p.name }}</option>
        </select>
      </label>
      <div class="row-of-tools">
        <button type="button" class="icon" :disabled="!previous" aria-label="Titre entier précédent" title="Titre précédent" @click="step(-1)">
          <Icon name="previous" :size="18" />
        </button>
        <button type="button" class="icon" :disabled="!next" aria-label="Titre entier suivant" title="Titre suivant" @click="step(1)">
          <Icon name="next" :size="18" />
        </button>
        <p class="upcoming">
          <template v-if="upcoming">Ensuite : {{ upcoming.title }}</template>
          <template v-else>Dernier titre de la liste</template>
        </p>
        <button type="button" class="text-button more-options" :aria-expanded="options" @click="options = !options">Options</button>
      </div>
      <label v-if="state.queue.length > 1 && main === 'youtube'" class="check" :class="{ tucked: !options }"><input v-model="onlyWhole" type="checkbox" />Titres entiers seulement</label>
      <div v-if="state.sources" class="services" :class="{ tucked: !options }">
        <div v-if="state.phase !== 'asking'" class="presets" role="group" aria-label="Écouter avec">
          <button v-for="id in available" :key="id" type="button" :aria-pressed="state.service === id" @click="pick(id)">
            {{ SERVICES[id].name }}
          </button>
        </div>
        <button type="button" class="text-button" :aria-expanded="pasting" @click="pasting = !pasting">{{ pasteLabel }}</button>
      </div>
      <form v-if="pasting" class="paste" @submit.prevent="submit">
        <label>
          <span>
            Lien YouTube ou Spotify du bon titre. Le chercher sur
            <a :href="searchOn('youtube', state.track)" target="_blank" rel="noopener noreferrer">YouTube</a> ou
            <a :href="searchOn('spotify', state.track)" target="_blank" rel="noopener noreferrer">Spotify</a>
          </span>
          <input v-model="link" type="text" inputmode="url" maxlength="300" required autocomplete="off" :placeholder="main === 'spotify' ? 'https://open.spotify.com/track/…' : 'https://youtu.be/…'" />
        </label>
        <button type="submit" class="button" :disabled="checking">{{ checking ? 'Vérification' : 'Utiliser' }}</button>
        <button v-if="ownVideos.has(state.track.id)" type="button" class="text-button" @click="pasting = false, forgetVideo()">Revenir à la vidéo d’origine</button>
        <button v-if="ownSpotify.has(state.track.id)" type="button" class="text-button" @click="pasting = false, useSpotify(state.track!.id, null), retry()">Oublier mon lien Spotify</button>
        <p v-if="problem" class="error" role="alert">{{ problem }}</p>
      </form>
    </footer>
  </section>
</template>
