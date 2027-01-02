<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { fetchHealth, type Health } from '../api'
import { href, navigate } from '../route'
import { CRITERIA, CRITERION_INFO, type Criterion } from '../types'

const SOURCES = [
  { id: 'radios', name: 'YouTube Music', url: 'https://music.youtube.com', use: 'Titres écoutés par les mêmes personnes, vidéo de chacun' },
  { id: 'deezer', name: 'Deezer', url: 'https://www.deezer.com', use: 'Recherche, extraits de 30 secondes, titres entiers ; playlists et artistes proches en relais' },
  { id: 'reccobeats', name: 'ReccoBeats', url: 'https://reccobeats.com', use: 'BPM, tonalité, énergie, humeur' },
  { id: 'listenbrainz', name: 'ListenBrainz', url: 'https://listenbrainz.org', use: 'Tags de la communauté ; écoutes communes en relais' },
  { id: 'musicbrainz', name: 'MusicBrainz', url: 'https://musicbrainz.org', use: 'Identification des titres rares' },
  { id: 'itunes', name: 'iTunes', url: 'https://www.apple.com/itunes', use: 'Extrait de secours' },
  { id: 'youtube', name: 'YouTube', url: 'https://www.youtube.com', use: 'Titres entiers, liens que tu colles, création de playlists' },
  { id: 'spotify', name: 'Spotify', url: 'https://open.spotify.com', use: 'Titres entiers, liens que tu colles, création de playlists' },
  { id: 'wikidata', name: 'Wikidata', url: 'https://www.wikidata.org', use: 'Vidéo officielle de chaque titre' },
  { id: 'wikipedia', name: 'Wikipédia', url: 'https://fr.wikipedia.org', use: 'Articles sur les artistes' },
  { id: 'lastfm', name: 'Last.fm', url: 'https://www.last.fm', use: 'Tags et titres proches' },
]
const DETAILS: Record<Criterion, string> = {
  tempo:
    'La vitesse, en battements par minute (BPM). Un titre deux fois plus lent ou plus rapide reste compatible : on bat la mesure au même endroit.',
  harmony:
    'Les notes sur lesquelles repose le morceau. Le code, comme 10A, vient de la roue de Camelot des DJ : deux codes identiques ou voisins (10A et 11A, 10A et 10B) s’enchaînent sans fausse note.',
  mood: 'L’énergie, l’humeur, l’envie de danser, la part d’instruments acoustiques, de chant et de texte parlé.',
  texture:
    'Le grain du son lui-même : instruments, voix, production. Il est mesuré en écoutant les extraits, si le serveur est réglé pour le faire.',
  culture: 'Ce que font les auditeurs : titres écoutés par les mêmes personnes, sinon rangés dans les mêmes playlists ou décrits par les mêmes tags.',
}
const SHORTCUTS = [
  ['/', 'Aller à la recherche'],
  ['J, K', 'Résultat suivant, précédent'],
  ['Entrée', 'Ouvrir ou fermer le détail'],
  ['P', 'Écouter l’extrait du résultat ciblé, ou mettre en pause'],
  ['E', 'Écouter le résultat ciblé en entier, ou mettre en pause'],
  ['C', 'Comparer avec le titre de départ'],
  ['S', 'Ajouter à ma sélection, ou retirer'],
  ['1', 'Mode infini : j’adore'],
  ['2', 'Mode infini : j’aime'],
  ['3', 'Mode infini : pas pour moi'],
  ['4', 'Mode infini : trop entendue'],
  ['N', 'Mode infini : passer'],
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

const services = computed(() => SOURCES.filter((s) => s.id !== 'lastfm' || health.value?.lastfm))

function status(id: string): { label: string; state: 'ok' | 'down' | 'idle' } {
  const entry = health.value?.sources[id]
  if (!entry) return { label: 'Pas encore utilisé', state: 'idle' }
  return entry.ok ? { label: 'Répond', state: 'ok' } : { label: 'En panne au dernier appel', state: 'down' }
}
</script>

<template>
  <article class="page prose">
    <h1 tabindex="-1">Comment ça marche</h1>
    <p>
      YouTube Music sait quels titres les gens enchaînent après le tien. Music Finder lit cette suite, puis celle de
      45 titres voisins, et les compare : plus deux suites se ressemblent, plus les deux titres ont le même public. Il
      garde les 30 plus proches et note jusqu’à cinq critères sur 100. Tes curseurs décident du poids de chacun.
    </p>
    <p>
      Au départ, les affinités font presque tout le score : c’est le critère qui retrouve le mieux les titres que les gens
      écoutent vraiment ensemble. Le tempo et la tonalité n’y aident pas, mais comptent beaucoup pour mixer : le
      préréglage « Mix DJ » les met en avant.
    </p>
    <p>
      Tu peux partir de deux ou trois titres à la fois : l’outil cherche alors ce qui les relie. Un titre
      proche d’un seul d’entre eux passe souvent après un titre assez proche de chacun.
    </p>

    <h2>Extraits et titres entiers</h2>
    <p>
      Le bouton posé sur une pochette joue un extrait de 30 secondes, pratique pour comparer. « Écouter en entier » ouvre le
      lecteur officiel de YouTube, sans compte, sauf si tu as choisi Spotify. Si aucune vidéo n’est connue, Spotify ou Deezer prend le relais, en entier
      si tu es connecté chez eux dans ce navigateur, sinon pour 30 secondes. Tu peux aussi coller toi-même le lien de la
      bonne vidéo. Un titre que Deezer n’a pas s’affiche sans pochette ni extrait, mais s’écoute en entier.
    </p>
    <p>
      Tu préfères Spotify ? Choisis-le au-dessus de « Lancer » dans le mode infini, ou en bas du lecteur : toute l’écoute passe
      alors par lui. Sur ordinateur, « Ouvrir Spotify » relie ton compte au lecteur : connecte-toi si besoin, clique une fois
      dans la page de Spotify, puis reviens. Sinon, sur téléphone et dans Safari, chaque titre s’arrête à 30 secondes. Les
      titres que l’on ne trouve pas sur Spotify sont passés : si tu y as le bon, colle son lien, il est retenu.
    </p>
    <p>
      La vidéo reste visible pendant l’écoute : c’est une règle de YouTube. La réduire met la musique en pause.
    </p>

    <h2>Lire le score</h2>
    <p>
      Le score est la moyenne des cinq critères, selon leur poids. Une donnée incertaine y compte moins, et une donnée
      absente le baisse un peu. À partir de 52, deux titres sont proches ; à partir de 65, très proches. 100 voudrait dire
      le même enregistrement.
    </p>

    <h2>Les cinq critères</h2>
    <dl class="glossary">
      <div v-for="c in CRITERIA" :key="c" :data-criterion="c">
        <dt><span class="swatch" />{{ CRITERION_INFO[c].label }}</dt>
        <dd>{{ DETAILS[c] }}</dd>
      </div>
    </dl>
    <p>
      Le radar compare six aspects de l’ambiance, de 0 à 100 : le titre trouvé en vert, le titre de départ en gris.
    </p>

    <h2>Services utilisés</h2>
    <p v-if="failed" class="notice">Le serveur ne répond pas : l’état des services est inconnu.</p>
    <div class="scroll">
      <table class="services">
        <thead>
          <tr><th scope="col">Service</th><th scope="col">Usage</th><th scope="col">État</th></tr>
        </thead>
        <tbody>
          <tr v-for="s in services" :key="s.id">
            <th scope="row"><a :href="s.url" target="_blank" rel="noopener noreferrer">{{ s.name }}</a></th>
            <td>{{ s.use }}</td>
            <td><span class="state" :class="status(s.id).state">{{ status(s.id).label }}</span></td>
          </tr>
        </tbody>
      </table>
    </div>

    <section class="keyboard">
    <h2 id="raccourcis">Raccourcis clavier</h2>
    <table class="keys">
      <tbody>
        <tr v-for="[key, action] in SHORTCUTS" :key="key">
          <th scope="row"><kbd>{{ key }}</kbd></th>
          <td>{{ action }}</td>
        </tr>
      </tbody>
    </table>
    </section>

    <h2>Tes données et les droits</h2>
    <p>
      Pas de publicité, pas de mesure d’audience, et le compte est facultatif. Le détail est dans
      <a :href="href({ name: 'privacy' })" @click.prevent="navigate({ name: 'privacy' })">Confidentialité</a>. Les licences et les
      ayants droit sont dans <a :href="href({ name: 'legal' })" @click.prevent="navigate({ name: 'legal' })">Mentions légales</a>.
    </p>
  </article>
</template>
