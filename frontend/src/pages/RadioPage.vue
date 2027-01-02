<script setup lang="ts">
import { computed, watch } from 'vue'
import AddToProfile from '../components/AddToProfile.vue'
import Icon from '../components/Icon.vue'
import PlaylistImport from '../components/PlaylistImport.vue'
import ProfileTabs from '../components/ProfileTabs.vue'
import SearchBox from '../components/SearchBox.vue'
import ServiceChoice from '../components/ServiceChoice.vue'
import ShareButton from '../components/ShareButton.vue'
import SlowedChoice from '../components/SlowedChoice.vue'
import SpotifyLink from '../components/SpotifyLink.vue'
import VerdictButtons from '../components/VerdictButtons.vue'
import { useFull } from '../useFull'
import { DISCOVERY, INTENSITY, MAX_SEEDS, useProfiles, VERDICTS } from '../useProfiles'
import { useRadio } from '../useRadio'

const { profile, unsaved, tired, wake } = useProfiles()
const { station, state, isSeed, current, coming, start, set, addSeeds, removeSeed, bringBack, skipSeeds, forget, restart, retry } = useRadio()
const full = useFull()
const given = computed(() => station.value.opinions.filter((o) => o.verdict !== 'fini' && o.verdict !== 'passe').reverse())
// Avec Spotify, on dit d'avance quels titres de départ il n'a pas.
watch(
  () => (full.main.value === 'spotify' ? station.value.seeds.map((t) => t.id) : []),
  (ids) => full.identify(ids).catch(() => undefined),
  { immediate: true },
)
const explained = {
  proche: 'Toujours au plus près de ce que tu aimes.',
  equilibre: 'Un titre sur sept va voir un peu plus loin.',
  decouverte: 'Un titre sur trois va voir un peu plus loin.',
}
const day = (time: number) => new Date(time).toLocaleDateString('fr', { day: 'numeric', month: 'long' })
</script>

<template>
  <section class="page radio">
    <h1 tabindex="-1">Mode infini</h1>
    <p class="intro">
      Pars d’un ou plusieurs titres : ils passent d’abord, puis la musique s’enchaîne sans s’arrêter. Tes avis changent la suite, sans couper le titre en cours.
    </p>

    <ProfileTabs />

    <section v-if="current" class="onair" aria-label="Titre en cours">
      <img v-if="current.cover" :src="current.cover" alt="" width="96" height="96" /><span v-else class="blank" />
      <div>
        <h2>{{ current.title }}</h2>
        <p>{{ current.artist }}</p>
        <p v-if="isSeed(current.id)" class="hint">Titre de départ</p>
        <button v-if="isSeed(current.id)" type="button" class="text-button" @click="skipSeeds"><Icon name="infinite" :size="16" />Aller aux nouveautés</button>
        <p v-if="!isSeed(current.id) && current.near" class="hint"><span v-if="current.discovery" class="further">Découverte</span>Proche de {{ current.near }}</p>
      </div>
      <button type="button" class="button" :disabled="!coming.length" @click="full.step(1)"><Icon name="next" :size="18" />Passer</button>
      <!-- Déplié, le lecteur les montre déjà. -->
      <VerdictButtons v-if="full.state.folded" />
    </section>

    <div v-if="state.problem" class="notice" role="alert">
      <p>{{ state.problem }}</p>
      <button v-if="station.seeds.length" type="button" class="text-button" @click="state.on ? retry() : start()"><Icon name="refresh" :size="16" />Réessayer</button>
    </div>

    <div class="columns">
      <section aria-labelledby="departs">
        <div class="heading"><h2 id="departs">Titres de départ</h2></div>
        <ul v-if="station.seeds.length" class="songs long">
          <li v-for="track in station.seeds" :key="track.id">
            <img v-if="track.cover" :src="track.cover" alt="" width="40" height="40" /><span v-else class="blank" />
            <span class="names"><strong>{{ track.title }}</strong><span>{{ track.artist }}<template v-if="full.main.value === 'spotify' && full.lacking(track.id)">, introuvable sur Spotify</template></span></span>
            <button type="button" class="icon" :aria-label="`Retirer ${track.title} du départ`" title="Retirer" @click="removeSeed(track.id)"><Icon name="close" :size="16" /></button>
            <SpotifyLink v-if="full.main.value === 'spotify' && full.lacking(track.id)" :track="track" @found="bringBack" />
          </li>
        </ul>
        <SearchBox v-if="station.seeds.length < MAX_SEEDS" :label="station.seeds.length ? 'Ajouter un titre de départ' : 'Choisir un titre de départ'" @select="addSeeds([$event])" />
        <ServiceChoice />
        <button v-if="!state.on" type="button" class="button primary" :disabled="!station.seeds.length || state.loading" @click="start">
          <span v-if="state.loading" class="spinner" /><Icon v-else name="infinite" :size="20" />{{ state.loading ? 'Recherche des premiers titres' : 'Lancer' }}
        </button>
        <PlaylistImport />
        <div v-if="station.seeds.length" class="keep">
          <AddToProfile v-if="unsaved" :tracks="station.seeds" label="Garder dans un profil" />
          <ShareButton kind="radio" :name="unsaved ? 'Mode infini' : profile.name" :tracks="station.seeds" :settings="station.settings" />
        </div>
      </section>

      <section v-if="state.on" aria-labelledby="suite">
        <div class="heading">
          <h2 id="suite">Ensuite</h2>
          <p v-if="state.loading" class="progress" role="status">Mise à jour de la suite</p>
        </div>
        <ol class="songs" :class="{ waiting: state.loading }">
          <li v-for="track in coming" :key="track.id">
            <img v-if="track.cover" :src="track.cover" alt="" width="40" height="40" /><span v-else class="blank" />
            <span class="names"><strong>{{ track.title }}</strong><span>{{ track.artist }}</span></span>
            <span v-if="track.discovery" class="further">Découverte</span>
          </li>
        </ol>
      </section>

      <section aria-labelledby="reglages">
        <div class="heading"><h2 id="reglages">{{ unsaved ? 'Réglages' : 'Réglages du profil' }}</h2></div>
        <fieldset class="options">
          <legend><h3>Découverte</h3></legend>
          <div class="presets">
            <button v-for="(label, name) in DISCOVERY" :key="name" type="button" :aria-pressed="station.settings.discovery === name" @click="set({ discovery: name })">{{ label }}</button>
          </div>
          <p class="hint">{{ explained[station.settings.discovery] }}</p>
          <label class="check">
            <input type="checkbox" :checked="station.settings.fresh" @change="set({ fresh: ($event.target as HTMLInputElement).checked })" />
            Surtout du nouveau
          </label>
          <label class="check">
            <input type="checkbox" :checked="station.settings.straight" @change="set({ straight: ($event.target as HTMLInputElement).checked })" />
            Ne pas jouer mes titres de départ
          </label>
        </fieldset>
        <fieldset class="options">
          <legend><h3>Intensité</h3></legend>
          <div class="presets">
            <button v-for="(label, name) in INTENSITY" :key="name" type="button" :aria-pressed="station.settings.intensity === name" @click="set({ intensity: name })">{{ label }}</button>
          </div>
        </fieldset>
        <SlowedChoice :model-value="station.settings.slowed" @update:model-value="set({ slowed: $event })" />
      </section>

      <section v-if="given.length" aria-labelledby="avis">
        <div class="heading">
          <h2 id="avis">Tes avis</h2>
          <button type="button" class="text-button" @click="restart">Tout effacer</button>
        </div>
        <ul class="songs">
          <li v-for="{ track, verdict } in given" :key="track.id">
            <Icon :name="verdict === 'adore' ? 'heart' : verdict === 'aime' ? 'like' : 'dislike'" :size="20" :filled="verdict === 'adore'" />
            <span class="names"><strong>{{ track.title }}</strong><span>{{ VERDICTS[verdict] }}, {{ track.artist }}</span></span>
            <button type="button" class="icon" :aria-label="`Retirer mon avis sur ${track.title}`" title="Retirer cet avis" @click="forget(track.id)"><Icon name="close" :size="16" /></button>
          </li>
        </ul>
      </section>

      <section v-if="tired.length" aria-labelledby="repos">
        <div class="heading"><h2 id="repos">Trop entendues</h2></div>
        <ul class="songs">
          <li v-for="{ track, until } in tired" :key="track.id">
            <Icon name="clock" :size="20" />
            <span class="names"><strong>{{ track.title }}</strong><span>De retour le {{ day(until) }}</span></span>
            <button type="button" class="icon" :aria-label="`Laisser revenir ${track.title}`" title="La laisser revenir" @click="wake(track.id)"><Icon name="close" :size="16" /></button>
          </li>
        </ul>
      </section>
    </div>
  </section>
</template>
