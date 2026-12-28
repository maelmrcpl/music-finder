<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useFull } from '../useFull'
import { useMini } from '../useMini'
import { useRadio } from '../useRadio'
import Icon from './Icon.vue'
import VerdictButtons from './VerdictButtons.vue'

const { state, next, step, toggle, attach, detach, accept, retry } = useFull()
const { pane } = useMini()
const { current } = useRadio()
const body = pane.value!.document.body
const stage = ref<HTMLElement>()
let mine: HTMLElement
onMounted(() => attach((mine = stage.value!)))
onBeforeUnmount(() => detach(mine))
</script>

<template>
  <Teleport :to="body">
    <section v-if="state.track" class="mini" aria-label="Petit lecteur">
      <div v-show="state.phase === 'playing'" ref="stage" class="stage" />
      <div v-if="state.phase !== 'playing'" class="cover-stage" role="status">
        <p v-if="state.phase === 'searching'"><span class="spinner" />Recherche du titre entier</p>
        <button v-else-if="state.phase === 'asking'" type="button" class="button primary" @click="accept">Écouter avec YouTube</button>
        <template v-else>
          <p>{{ state.message }}</p>
          <button type="button" class="button" @click="retry">Réessayer</button>
        </template>
      </div>
      <div class="line">
        <p class="now"><strong>{{ state.track.title }}</strong><span>{{ state.track.artist }}</span></p>
        <button type="button" class="icon" :aria-label="state.playing ? 'Mettre en pause' : 'Lire'" @click="toggle"><Icon :name="state.playing ? 'pause' : 'play'" :size="20" /></button>
        <button type="button" class="icon" :disabled="!next" aria-label="Passer" title="Passer (touche N)" @click="step(1)"><Icon name="next" :size="20" /></button>
      </div>
      <VerdictButtons v-if="current" />
    </section>
  </Teleport>
</template>
