<script setup lang="ts">
import Icon from '../components/Icon.vue'
import PlayButton from '../components/PlayButton.vue'
import { asCsv, asText, download } from '../exports'
import type { ExportRequest } from '../pendingExport'
import { useAccount } from '../useAccount'
import { useLibrary } from '../useLibrary'
import { useToast } from '../useToast'

defineEmits<{ explore: [id: number]; home: []; account: []; export: [request: ExportRequest] }>()
const { available, user } = useAccount()
const { selection, toggleSaved, clearSelection } = useLibrary()
const { show } = useToast()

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
        <button type="button" class="button primary" @click="$emit('export', { name: 'Ma sélection Music Finder', tracks: selection })">
          <Icon name="playlist" :size="18" />Créer une playlist
        </button>
        <button type="button" class="button" @click="copy"><Icon name="copy" :size="18" />Copier la liste</button>
        <button type="button" class="button" @click="download('selection.txt', asText(selection), 'text/plain')">
          <Icon name="download" :size="18" />Texte
        </button>
        <button type="button" class="button" @click="download('selection.csv', asCsv(selection), 'text/csv')">
          <Icon name="download" :size="18" />CSV
        </button>
        <button type="button" class="button" @click="clearSelection"><Icon name="trash" :size="18" />Vider</button>
      </div>
    </div>

    <template v-if="selection.length">
      <p class="intro">
        Fais-en une playlist Spotify, YouTube, Deezer, Apple Music ou SoundCloud.
        <template v-if="user">Ta sélection est enregistrée dans ton compte.</template>
        <template v-else-if="available">
          Ta sélection est enregistrée dans ce navigateur.
          <button type="button" class="text-button" @click="$emit('account')">Connecte-toi pour la retrouver partout</button>
        </template>
        <template v-else>Ta sélection est enregistrée dans ce navigateur.</template>
      </p>
      <ol class="rows">
        <li v-for="track in selection" :key="track.id" class="row saved">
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
          <a
            class="icon"
            :href="track.link"
            target="_blank"
            rel="noopener noreferrer"
            :aria-label="`Ouvrir ${track.title} dans Deezer`"
            title="Ouvrir dans Deezer"
          >
            <Icon name="external" :size="18" />
          </a>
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
        résultat. Tu pourras ensuite en faire une playlist sur ton service de musique.
      </p>
      <button type="button" class="button" @click="$emit('home')">
        <Icon name="search" :size="18" />Chercher un titre
      </button>
    </div>
  </section>
</template>
