<script setup lang="ts">
import Icon from '../components/Icon.vue'
import PlayButton from '../components/PlayButton.vue'
import { asCsv, asText, download } from '../exports'
import { useLibrary } from '../useLibrary'
import { useToast } from '../useToast'

defineEmits<{ explore: [id: number]; home: [] }>()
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
        Pour en faire une playlist, importe la liste ou le CSV dans un service de transfert comme TuneMyMusic ou
        Soundiiz. Ta sélection reste enregistrée dans ce navigateur.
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
        résultat. Tu pourras ensuite copier la liste ou l’exporter pour en faire une playlist.
      </p>
      <button type="button" class="button" @click="$emit('home')">
        <Icon name="search" :size="18" />Chercher un titre
      </button>
    </div>
  </section>
</template>
