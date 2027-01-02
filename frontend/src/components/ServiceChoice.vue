<script setup lang="ts">
import { SERVICES, useFull, type MainService } from '../useFull'

const { main, prefer } = useFull()
const CHOICES: MainService[] = ['youtube', 'spotify']
</script>

<template>
  <fieldset class="options">
    <legend><h3>Écouter avec</h3></legend>
    <div class="presets">
      <button v-for="id in CHOICES" :key="id" type="button" :aria-pressed="main === id" @click="prefer(id)">{{ SERVICES[id].name }}</button>
    </div>
    <p v-if="main === 'youtube'" class="hint">Avec la vidéo, en entier et sans compte.</p>
    <p v-else class="hint">
      <a href="https://open.spotify.com/" target="_blank" rel="noopener noreferrer">Connecte-toi d’abord à Spotify</a> dans ce navigateur,
      sur ordinateur. Sinon, 30 secondes par titre. Les titres absents de Spotify sont passés.
    </p>
  </fieldset>
</template>
