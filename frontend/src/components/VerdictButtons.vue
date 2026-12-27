<script setup lang="ts">
import { useRadio } from '../useRadio'
import Icon from './Icon.vue'

const { verdict, judge, tire } = useRadio()
</script>

<template>
  <div class="verdicts" role="group" aria-label="Ton avis sur ce titre">
    <button type="button" :aria-pressed="verdict === 'adore'" title="J’adore (touche 1) : la suite part aussi de ce titre" @click="judge('adore')">
      <Icon name="heart" :size="18" :filled="verdict === 'adore'" />J’adore
    </button>
    <button type="button" :aria-pressed="verdict === 'aime'" title="J’aime (touche 2)" @click="judge('aime')">
      <Icon name="like" :size="18" :filled="verdict === 'aime'" />J’aime
    </button>
    <button type="button" title="Pas pour moi (touche 3) : écarte ce titre et ce qui lui ressemble" @click="judge('pas')">
      <Icon name="dislike" :size="18" />Pas pour moi
    </button>
    <button type="button" class="quiet" title="Trop entendue (touche 4) : de retour dans quatre semaines, sans pénaliser son style" @click="tire">
      Trop entendue
    </button>
  </div>
</template>
