<script setup lang="ts">
// Adresse de contact, facultative : VITE_CONTACT au moment de la construction.
const contact = import.meta.env.VITE_CONTACT as string | undefined
import { SERVICES, useFull } from '../useFull'
import { useToast } from '../useToast'

const { accepted, history, withdraw, forgetHistory } = useFull()
const { show } = useToast()
function refuse() {
  withdraw()
  show('Accord retiré : aucun lecteur externe ne se chargera sans te le redemander.')
}
function forget() {
  show('Historique d’écoute effacé', forgetHistory())
}
</script>

<template>
  <article class="page prose">
    <h1 tabindex="-1">Confidentialité</h1>
    <p>Music Finder ne mesure pas ton audience, n’affiche pas de publicité et ne revend rien. Voici ce qui circule, et où.</p>

    <h2>Dans ce navigateur</h2>
    <p>
      Tes réglages, tes recherches récentes, ta sélection, tes profils du mode infini, ton historique d’écoute et les liens YouTube et Spotify que tu as corrigés. Ils
      ne quittent pas ce navigateur, sauf si tu te connectes : ta sélection, tes recherches récentes et tes profils (titres de départ, avis, réglages et titres joués) rejoignent alors ton compte.
    </p>
    <button v-if="history.length" type="button" class="button" @click="forget">Effacer mon historique d’écoute</button>

    <h2>Lecteurs de titres entiers</h2>
    <p>
      Les titres entiers sont joués par YouTube, Spotify ou Deezer, dans leur propre lecteur. Rien n’est chargé chez eux
      avant ton accord. Ensuite, le service choisi connaît ton adresse IP et le titre écouté, et peut déposer des cookies
      selon ses propres règles :
      <a href="https://policies.google.com/privacy?hl=fr" target="_blank" rel="noopener noreferrer">Google et YouTube</a>,
      <a href="https://www.spotify.com/fr/legal/privacy-policy/" target="_blank" rel="noopener noreferrer">Spotify</a>,
      <a href="https://www.deezer.com/legal/personal-datas" target="_blank" rel="noopener noreferrer">Deezer</a>.
      Music Finder utilise les services API de YouTube. En écoutant une vidéo ou en créant une playlist YouTube, tu acceptes les
      <a href="https://www.youtube.com/t/terms?hl=fr" target="_blank" rel="noopener noreferrer">conditions de YouTube</a>.
    </p>
    <p>
      « Ouvrir Spotify » permet à son lecteur de reconnaître ton compte sur ce site. Firefox garde cette permission 30 jours ;
      elle s’efface depuis le cadenas de la barre d’adresse. Music Finder ne voit ni ton compte ni ta connexion.
    </p>
    <template v-if="accepted.length">
      <p>Tu as accepté : {{ accepted.map((s) => SERVICES[s].name).join(', ') }}.</p>
      <button type="button" class="button" @click="refuse">Retirer mon accord</button>
    </template>
    <p v-else>Tu n’as donné ton accord à aucun lecteur pour l’instant.</p>

    <h2>Extraits et pochettes</h2>
    <p>Si le serveur est réglé pour écouter les extraits, il les efface aussitôt comparés. Dans ton navigateur, ils viennent directement des serveurs de Deezer, ou d’Apple en secours, qui voient ton adresse IP.</p>

    <h2>Sur le serveur</h2>
    <p>
      Sans compte, le serveur ne garde rien sur toi : il mémorise les analyses de titres, pas qui les a demandées. Avec un
      compte, il garde ton nom, ton adresse e-mail, ta sélection, tes recherches récentes et tes profils, transmis par Google ou par
      toi. Une session dure 60 jours. Supprimer ton compte, depuis « Mon compte », efface tout aussitôt.
    </p>
    <p>
      Un lien de partage contient les titres, le nom que tu lui donnes et les réglages du mode infini. Il ne dit pas qui
      l’a créé et ne contient pas tes avis. Toute personne qui a le lien peut l’ouvrir ; il disparaît au bout d’un an.
    </p>
    <p>
      Lien d’invitation : le serveur garde ton code et la liste des comptes créés avec lui, pour les compter. Tu vois
      leur nombre, jamais leur nom. Si tu arrives par un tel lien, son code reste un mois au plus dans ton navigateur, et
      ne sert que si tu crées un compte.
    </p>
    <p>
      Le site est hébergé par Vercel et les comptes sont enregistrés dans une base Neon. Ces deux sociétés traitent ces
      données pour faire fonctionner le site. Vercel voit ton adresse IP, qui sert aussi à limiter les demandes trop
      nombreuses, sans être enregistrée par Music Finder.
    </p>
    <p>
      Quand tu crées une playlist, l’autorisation donnée au service reste dans un cookie de ton navigateur une heure au
      plus. Tu peux retirer celle de Google à tout moment sur
      <a href="https://security.google.com/settings/security/permissions" target="_blank" rel="noopener noreferrer">la page des autorisations de Google</a>.
    </p>

    <h2>Cookies du site</h2>
    <p>
      Seulement ceux qui font marcher la connexion et la création de playlists. Ils sont indispensables à ces fonctions et
      ne servent à rien d’autre.
    </p>

    <h2>Tes droits</h2>
    <p>
      Tu peux consulter ou effacer tes données depuis le site<template v-if="contact">, ou écrire à <a :href="`mailto:${contact}`">{{ contact }}</a></template>. Tu
      peux aussi saisir la
      <a href="https://www.cnil.fr/fr/plaintes" target="_blank" rel="noopener noreferrer">CNIL</a> si tu penses que tes droits ne sont pas respectés.
    </p>
  </article>
</template>
