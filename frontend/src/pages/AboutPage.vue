<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { fetchHealth, type Health } from '../api'

const SOURCES = [
  { id: 'deezer', name: 'Deezer', url: 'https://www.deezer.com', use: 'Recherche, extraits de 30 secondes, playlists publiques, artistes proches' },
  { id: 'reccobeats', name: 'ReccoBeats', url: 'https://reccobeats.com', use: 'BPM, tonalité, énergie, humeur' },
  { id: 'listenbrainz', name: 'ListenBrainz', url: 'https://listenbrainz.org', use: 'Écoutes communes et tags de la communauté' },
  { id: 'musicbrainz', name: 'MusicBrainz', url: 'https://musicbrainz.org', use: 'Identification des titres rares' },
  { id: 'itunes', name: 'iTunes', url: 'https://www.apple.com/itunes', use: 'Extrait de secours' },
  { id: 'youtube', name: 'YouTube', url: 'https://www.youtube.com', use: 'Lecture du titre d’une vidéo dont tu colles le lien' },
  { id: 'lastfm', name: 'Last.fm', url: 'https://www.last.fm', use: 'Tags et titres proches, si une clé est configurée' },
]
const SHORTCUTS = [
  ['/', 'Aller à la recherche'],
  ['J, K', 'Résultat suivant, précédent'],
  ['Entrée', 'Ouvrir ou fermer le détail'],
  ['P', 'Écouter le résultat ciblé, ou mettre en pause'],
  ['C', 'Comparer avec le titre de départ'],
  ['S', 'Ajouter à ma sélection, ou retirer'],
  ['?', 'Afficher cette page'],
]

const health = ref<Health | null>(null)
const failed = ref(false)
onMounted(async () => {
  try {
    health.value = await fetchHealth()
  } catch {
    failed.value = true
  }
})

function status(id: string): { label: string; state: 'ok' | 'down' | 'idle' } {
  if (id === 'lastfm' && health.value && !health.value.lastfm) return { label: 'Pas de clé', state: 'idle' }
  const entry = health.value?.sources[id]
  if (!entry) return { label: 'Pas encore sollicité', state: 'idle' }
  return entry.ok ? { label: 'Répond', state: 'ok' } : { label: 'En panne au dernier appel', state: 'down' }
}
</script>

<template>
  <article class="page prose">
    <h1 tabindex="-1">Comment ça marche</h1>
    <p>
      Music Finder rassemble entre 200 et 400 candidats : titres écoutés dans les mêmes sessions, présents dans les
      mêmes playlists, ou joués par des artistes proches. Il en retient 60, écoute leurs extraits, puis note cinq
      critères. Tes curseurs décident du poids de chacun.
    </p>
    <p>
      Le score est une moyenne pondérée. Une donnée incertaine compte moins, et une donnée absente ne compte pas. Un
      score de 70 est déjà une forte proximité : 100 voudrait dire le même enregistrement.
    </p>

    <h2 id="raccourcis">Raccourcis clavier</h2>
    <table class="keys">
      <tbody>
        <tr v-for="[key, action] in SHORTCUTS" :key="key">
          <th scope="row"><kbd>{{ key }}</kbd></th>
          <td>{{ action }}</td>
        </tr>
      </tbody>
    </table>

    <h2>Services utilisés</h2>
    <p v-if="failed" class="notice">Le serveur ne répond pas : l’état des services est inconnu.</p>
    <div class="scroll">
      <table>
        <thead>
          <tr><th scope="col">Service</th><th scope="col">Usage</th><th scope="col">État</th></tr>
        </thead>
        <tbody>
          <tr v-for="s in SOURCES" :key="s.id">
            <th scope="row"><a :href="s.url" target="_blank" rel="noopener noreferrer">{{ s.name }}</a></th>
            <td>{{ s.use }}</td>
            <td><span class="state" :class="status(s.id).state">{{ status(s.id).label }}</span></td>
          </tr>
        </tbody>
      </table>
    </div>

    <h2>Tes données</h2>
    <p>
      Il n’y a ni compte, ni publicité, ni mesure d’audience. Tes réglages, tes recherches récentes et ta sélection
      restent dans ce navigateur. Les services ci-dessus reçoivent seulement le titre recherché et l’adresse IP de
      l’ordinateur qui fait tourner l’application. Les pochettes et les extraits viennent directement de Deezer.
    </p>
    <p>
      Les analyses sont gardées dans un fichier local pour accélérer les recherches suivantes. Les extraits audio, eux,
      ne sont jamais enregistrés.
    </p>

    <h2>Droits et licences</h2>
    <p>
      Les extraits, pochettes et titres appartiennent à leurs ayants droit. L’analyse de texture repose sur le modèle
      Discogs-EffNet du Music Technology Group (Universitat Pompeu Fabra), sous licence CC BY-NC-SA 4.0 : l’application
      est donc réservée à un usage non commercial. La police est Archivo, d’Omnibus-Type, sous licence SIL OFL 1.1.
    </p>
  </article>
</template>
