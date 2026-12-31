<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { useFull } from '../useFull'
import { useMini } from '../useMini'
import { useRadio } from '../useRadio'
import Icon from './Icon.vue'
import VerdictButtons from './VerdictButtons.vue'

const { state, next, step, toggle, attach, detach, accept, retry } = useFull()
const { pane, small, shrink } = useMini()
const { current } = useRadio()
const body = pane.value!.document.body
const stage = ref<HTMLElement>()
watch(stage, (element, before) => (element ? attach(element) : before && detach(before)), { flush: 'post' })
onBeforeUnmount(() => stage.value && detach(stage.value))
</script>

<template>
  <Teleport :to="body">
    <section v-if="state.track && small" class="mini small" aria-label="Petit lecteur">
      <p class="now" role="status">
        <button v-if="state.phase === 'asking'" type="button" class="text-button" @click="accept">Écouter avec YouTube</button>
        <template v-else-if="state.phase === 'failed'">{{ state.message }}</template>
        <template v-else><strong>{{ state.track.title }}</strong> {{ state.track.artist }}</template>
      </p>
      <div class="line">
        <VerdictButtons v-if="current" small />
        <button v-if="state.phase === 'failed'" type="button" class="icon" aria-label="Réessayer" title="Réessayer" @click="retry"><Icon name="refresh" :size="18" /></button>
        <button v-else type="button" class="icon" :aria-label="state.playing ? 'Mettre en pause' : 'Lire'" @click="toggle"><Icon :name="state.playing ? 'pause' : 'play'" :size="18" /></button>
        <button type="button" class="icon" :disabled="!next" aria-label="Passer" title="Passer (touche N)" @click="step(1)"><Icon name="next" :size="18" /></button>
        <button type="button" class="icon" aria-label="Agrandir avec la vidéo" title="Agrandir avec la vidéo" @click="shrink(false)"><Icon name="window" :size="18" /></button>
      </div>
    </section>
    <section v-else-if="state.track" class="mini" aria-label="Petit lecteur">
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
        <button type="button" class="icon" aria-label="Boutons seulement" title="Boutons seulement, sans la vidéo" @click="shrink(true)"><Icon name="chevron" :size="20" /></button>
      </div>
      <VerdictButtons v-if="current" />
    </section>
  </Teleport>
</template>
