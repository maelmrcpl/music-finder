<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import Icon from '../components/Icon.vue'
import PlayButton from '../components/PlayButton.vue'
import ShareButton from '../components/ShareButton.vue'
import { asCsv, asText, download } from '../exports'
import type { ExportRequest } from '../pendingExport'
import { useAccount } from '../useAccount'
import { useFull } from '../useFull'
import { useLibrary, type Saved } from '../useLibrary'
import { useToast } from '../useToast'

defineEmits<{ endless: [tracks: Saved[]]; explore: [id: number]; home: []; account: []; export: [request: ExportRequest] }>()
const { available, user } = useAccount()
const { selection, toggleSaved, clearSelection } = useLibrary()
const { show } = useToast()
const { listen, state: full } = useFull()

const menu = ref<HTMLDetailsElement>()
const shut = () => menu.value && (menu.value.open = false)
const outside = (event: PointerEvent) => !menu.value?.contains(event.target as Node) && shut()
onMounted(() => document.addEventListener('pointerdown', outside))
onBeforeUnmount(() => document.removeEventListener('pointerdown', outside))

async function copy() {
  try {
    await navigator.clipboard.writeText(asText(selection.value))
    show(`${selection.value.length} titre${selection.value.length > 1 ? 's' : ''} dans le presse-papiers`)
  } catch {
    show('Copie refusée par le navigateur. Utilise l’export texte.')
  }
}
</script>

<template>
  <section class="page">
    <div class="heading">
      <h1 tabindex="-1">Ma sélection</h1>
      <div v-if="selection.length" class="actions">
        <button type="button" class="button primary" @click="listen(selection[0], selection, 0, 1)">
          <Icon name="full" :size="18" />Tout écouter
        </button>
        <button type="button" class="button" title="Enchaîner sans fin des titres proches de ta sélection" @click="$emit('endless', selection)">
          <Icon name="infinite" :size="20" />Mode infini
        </button>
        <button type="button" class="button" @click="$emit('export', { name: 'Ma sélection Music Finder', tracks: selection })">
          <Icon name="playlist" :size="18" />Créer une playlist
        </button>
        <ShareButton kind="selection" name="Sélection partagée" :tracks="selection" />
        <details ref="menu" class="menu-more" @toggle="menu?.open && menu.lastElementChild?.scrollIntoView({ block: 'nearest' })" @click="($event.target as HTMLElement).closest('button') && shut()" @keydown.esc="shut">
          <summary class="button">Exporter ou vider<Icon name="chevron" :size="16" /></summary>
          <div>
        <button type="button" class="button" @click="copy"><Icon name="copy" :size="18" />Copier la liste</button>
        <button type="button" class="button" @click="download('selection.txt', asText(selection), 'text/plain')">
          <Icon name="download" :size="18" />Texte
        </button>
        <button type="button" class="button" @click="download('selection.csv', asCsv(selection), 'text/csv')">
          <Icon name="download" :size="18" />CSV
        </button>
        <button type="button" class="button apart" @click="clearSelection"><Icon name="trash" :size="18" />Vider</button>
          </div>
        </details>
      </div>
    </div>

    <template v-if="selection.length">
      <p class="intro">
        Écoute-la ici en entier, ou fais-en une playlist Spotify, YouTube, Deezer, Apple Music ou SoundCloud.
        <template v-if="user">Ta sélection est enregistrée dans ton compte.</template>
        <template v-else-if="available">
          Ta sélection est enregistrée dans ce navigateur.
          <button type="button" class="text-button" @click="$emit('account')">Connecte-toi pour la retrouver partout</button>
        </template>
        <template v-else>Ta sélection est enregistrée dans ce navigateur.</template>
      </p>
      <ol class="rows">
        <li v-for="track in selection" :key="track.id" class="row saved" :class="{ current: full.track?.id === track.id }">
          <PlayButton :track="track" :size="56" />
          <span class="names">
            <strong>{{ track.title }}</strong>
            <span>{{ track.artist }}</span>
          </span>
          <span class="facts">
            <span v-if="track.bpm">{{ Math.floor(track.bpm + 0.5) }} BPM</span>
            <span v-if="track.camelot" :title="track.key ?? undefined">{{ track.camelot }}</span>
          </span>
          <button
            type="button"
            class="icon"
            :aria-label="`Chercher à partir de ${track.title}`"
            title="Partir de ce titre"
            @click="$emit('explore', track.id)"
          >
            <Icon name="search" :size="18" />
          </button>
          <button
            type="button"
            class="icon"
            :aria-label="`Écouter ${track.title} en entier`"
            title="Écouter en entier"
            @click="listen(track, selection)"
          >
            <Icon name="full" :size="20" />
          </button>
          <button
            type="button"
            class="icon"
            :aria-label="`Retirer ${track.title} de ma sélection`"
            title="Retirer"
            @click="toggleSaved(track)"
          >
            <Icon name="close" :size="18" />
          </button>
        </li>
      </ol>
    </template>
    <div v-else class="message">
      <p>
        Garde ici les titres qui te plaisent : le marque-page <Icon name="bookmark" :size="18" /> est au bout de chaque
        résultat. Tu pourras ensuite les écouter à la suite, ou en faire une playlist sur ton service de musique.
      </p>
      <button type="button" class="button" @click="$emit('home')">
        <Icon name="search" :size="18" />Chercher un titre
      </button>
    </div>
  </section>
</template>
