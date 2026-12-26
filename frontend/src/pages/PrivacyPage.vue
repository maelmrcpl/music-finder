<script setup lang="ts">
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
      Tes réglages, tes recherches récentes, ta sélection, ton historique d’écoute et les vidéos que tu as corrigées. Ils
      ne quittent pas ce navigateur, sauf si tu te connectes : ta sélection et tes recherches récentes rejoignent alors ton compte.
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
      L’usage du lecteur YouTube est aussi soumis aux
      <a href="https://www.youtube.com/t/terms?hl=fr" target="_blank" rel="noopener noreferrer">conditions de YouTube</a>.
    </p>
    <template v-if="accepted.length">
      <p>Tu as accepté : {{ accepted.map((s) => SERVICES[s].name).join(', ') }}.</p>
      <button type="button" class="button" @click="refuse">Retirer mon accord</button>
    </template>
    <p v-else>Tu n’as donné ton accord à aucun lecteur pour l’instant.</p>

    <h2>Extraits et pochettes</h2>
    <p>Ils viennent directement des serveurs de Deezer, ou d’Apple en secours, qui voient ton adresse IP. Ils ne servent qu’à les afficher et à les jouer.</p>

    <h2>Sur le serveur</h2>
    <p>
      Sans compte, le serveur ne garde rien sur toi : il mémorise les analyses de titres, pas qui les a demandées. Avec un
      compte, il garde ton nom, ton adresse e-mail, ta sélection et tes recherches récentes, transmis par Google ou par
      toi. Une session dure 60 jours. Supprimer ton compte, depuis « Mon compte », efface tout aussitôt.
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
      Tu peux consulter, corriger ou effacer tes données depuis le site, et saisir la
      <a href="https://www.cnil.fr/fr/plaintes" target="_blank" rel="noopener noreferrer">CNIL</a> si une réponse ne te convient pas.
    </p>
  </article>
</template>
