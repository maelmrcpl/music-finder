<script setup lang="ts">
import { excerptsOnly } from '../device'
import { SERVICES, useFull, type MainService } from '../useFull'

const { main, prefer, openSpotify } = useFull()
const CHOICES: MainService[] = ['youtube', 'spotify']
</script>

<template>
  <fieldset class="options">
    <legend><h3>Écouter avec</h3></legend>
    <div class="presets">
      <button v-for="id in CHOICES" :key="id" type="button" :aria-pressed="main === id" @click="prefer(id)">{{ SERVICES[id].name }}</button>
    </div>
    <p class="hint" aria-live="polite">
      <template v-if="main === 'youtube'">Avec la vidéo, en entier et sans compte.</template>
      <template v-else-if="excerptsOnly">
        Dans ce navigateur, Spotify s’arrête à 30 secondes par titre. Pour des titres entiers, choisis YouTube.
      </template>
      <template v-else>
        Pour les titres entiers, ouvre Spotify, connecte-toi si besoin, clique une fois dans sa page, puis reviens ici.
        Sinon, 30 secondes par titre. Les titres introuvables sur Spotify sont passés.
      </template>
    </p>
    <button v-if="main === 'spotify' && !excerptsOnly" type="button" class="button" @click="openSpotify">Ouvrir Spotify</button>
  </fieldset>
</template>
