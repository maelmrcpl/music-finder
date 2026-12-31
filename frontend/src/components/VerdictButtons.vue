<script setup lang="ts">
import { useRadio } from '../useRadio'
import Icon from './Icon.vue'

/** `small` : les icônes seules. */
defineProps<{ small?: boolean }>()
const { verdict, judge, tire } = useRadio()
</script>

<template>
  <div class="verdicts" role="group" aria-label="Ton avis sur ce titre">
    <button type="button" :aria-pressed="verdict === 'adore'" title="J’adore (touche 1) : la suite part aussi de ce titre" :aria-label="small ? 'J’adore' : undefined" @click="judge('adore')">
      <Icon name="heart" :size="18" :filled="verdict === 'adore'" /><template v-if="!small">J’adore</template>
    </button>
    <button type="button" :aria-pressed="verdict === 'aime'" title="J’aime (touche 2)" :aria-label="small ? 'J’aime' : undefined" @click="judge('aime')">
      <Icon name="like" :size="18" :filled="verdict === 'aime'" /><template v-if="!small">J’aime</template>
    </button>
    <button type="button" title="Pas pour moi (touche 3) : écarte ce titre et ce qui lui ressemble" :aria-label="small ? 'Pas pour moi' : undefined" @click="judge('pas')">
      <Icon name="dislike" :size="18" /><template v-if="!small">Pas pour moi</template>
    </button>
    <button type="button" class="quiet" title="Trop entendue (touche 4) : de retour dans quatre semaines, sans pénaliser son style" :aria-label="small ? 'Trop entendue' : undefined" @click="tire">
      <Icon v-if="small" name="clock" :size="18" /><template v-else>Trop entendue</template>
    </button>
  </div>
</template>
