<script setup lang="ts">
// Adresse de contact, facultative : VITE_CONTACT au moment de la construction.
const contact = import.meta.env.VITE_CONTACT as string | undefined
</script>

<template>
  <article class="page prose">
    <h1 tabindex="-1">Mentions légales</h1>

    <h2>Éditeur</h2>
    <p>
      Music Finder est édité par un particulier, à titre non professionnel. Comme la loi pour la confiance dans l’économie
      numérique le permet, son identité est connue de l’hébergeur et n’est pas publiée ici.
      <template v-if="contact">Contact : <a :href="`mailto:${contact}`">{{ contact }}</a>.</template>
    </p>

    <h2>Hébergeur</h2>
    <p>Vercel Inc., 440 N Barranca Avenue #4133, Covina, CA 91723, États-Unis. <a href="https://vercel.com" target="_blank" rel="noopener noreferrer">vercel.com</a></p>

    <h2>Musique et images</h2>
    <p>
      Music Finder n’héberge et ne relaie aucun titre. Les titres entiers sont joués par les lecteurs officiels de
      YouTube, Spotify et Deezer, qui rémunèrent les ayants droit. Les extraits de 30 secondes et les pochettes viennent
      de Deezer, ou d’Apple en secours ; s’il les analyse, le serveur ne les conserve pas. Titres, pochettes et marques appartiennent à leurs propriétaires.
    </p>
    <p>
      Music Finder n’est ni affilié à ces services, ni approuvé par eux. Pour signaler une vidéo mise en ligne sans droit,
      utilise le signalement de YouTube : la vidéo retirée disparaît aussi d’ici.
    </p>

    <h2>Données et logiciels réutilisés</h2>
    <p>
      Liens vers les vidéos : YouTube Music, <a href="https://www.wikidata.org" target="_blank" rel="noopener noreferrer">Wikidata</a> et
      <a href="https://musicbrainz.org" target="_blank" rel="noopener noreferrer">MusicBrainz</a>, sous licence CC0. Articles
      sur les artistes : Wikipédia, sous licence CC BY-SA 4.0. Texture sonore : modèle Discogs-EffNet du Music Technology
      Group (Universitat Pompeu Fabra), sous licence CC BY-NC-SA 4.0, réservée à un usage non commercial. Police :
      Archivo, d’Omnibus-Type, sous licence SIL OFL 1.1.
    </p>

    <h2>Conditions d’utilisation</h2>
    <p>
      En utilisant le lecteur YouTube, tu acceptes les
      <a href="https://www.youtube.com/t/terms?hl=fr" target="_blank" rel="noopener noreferrer">conditions d’utilisation de YouTube</a>.
      Le service est gratuit et fourni tel quel, sans garantie de disponibilité. Les scores sont des estimations. Il est
      interdit de l’interroger de façon automatisée au point de gêner les autres, ou de s’en servir pour copier de la musique.
    </p>
  </article>
</template>
