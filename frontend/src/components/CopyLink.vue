<script setup lang="ts">
import { ref } from 'vue'
import { useToast } from '../useToast'
import Icon from './Icon.vue'

const props = defineProps<{ link: string; label: string }>()
const field = ref<HTMLInputElement>()
const { show } = useToast()

async function copy() {
  try {
    await navigator.clipboard.writeText(props.link)
    show('Lien copié')
  } catch {
    field.value?.select()
    show('Copie refusée par le navigateur. Le lien est sélectionné : fais Ctrl + C.')
  }
}
defineExpose({ copy })
</script>

<template>
  <div class="copy-link">
    <input ref="field" type="text" readonly :value="link" :aria-label="label" @focus="field?.select()" />
    <button type="button" class="button" @click="copy"><Icon name="copy" :size="18" />Copier</button>
  </div>
</template>
