<script setup lang="ts">
import { SERVICES, useFull, type MainService } from '../useFull'

const { main, prefer } = useFull()
const CHOICES: MainService[] = ['youtube', 'spotify']
const phone = window.matchMedia?.('(hover: none) and (pointer: coarse)').matches
</script>

<template>
  <fieldset class="options">
    <legend><h3>Écouter avec</h3></legend>
    <div class="presets">
      <button v-for="id in CHOICES" :key="id" type="button" :aria-pressed="main === id" @click="prefer(id)">{{ SERVICES[id].name }}</button>
    </div>
    <p class="hint" aria-live="polite">
      <template v-if="main === 'youtube'">Avec la vidéo, en entier et sans compte.</template>
      <template v-else-if="phone">
        Sur téléphone, Spotify s’arrête souvent à 30 secondes par titre. Pour des titres entiers, choisis YouTube.
      </template>
      <template v-else>
        <a href="https://open.spotify.com/" target="_blank" rel="noopener noreferrer">Connecte-toi d’abord à Spotify</a> dans ce navigateur. Sinon,
        30 secondes par titre. Les titres absents de Spotify sont passés.
      </template>
    </p>
  </fieldset>
</template>
