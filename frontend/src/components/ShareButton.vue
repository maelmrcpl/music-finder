<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { ApiError, createShare, type Share } from '../api'
import { href } from '../route'
import type { Settings } from '../useProfiles'
import { useToast } from '../useToast'
import CopyLink from './CopyLink.vue'
import Icon from './Icon.vue'

type Shareable = { id: number; title: string; artist: string; cover?: string; duration?: number; has_preview?: boolean; video?: string }
const props = defineProps<{ kind: Share['kind']; name: string; tracks: readonly Shareable[]; settings?: Settings }>()
const { show } = useToast()
const link = ref('')
const busy = ref(false)
const copier = ref<InstanceType<typeof CopyLink>>()
const MOST = 200
// Un lien montre ce qu'il y avait à sa création : changé depuis, il en faut un autre.
watch(() => JSON.stringify([props.name, props.settings, props.tracks.map((t) => t.id)]), () => (link.value = ''))

async function share() {
  busy.value = true
  try {
    const id = await createShare({
      kind: props.kind, name: props.name, settings: props.settings ?? null,
      tracks: props.tracks.slice(0, MOST).map(({ id, title, artist, cover, duration, has_preview, video }) => ({
        id, title: title.slice(0, 300), artist: artist.slice(0, 300), cover: cover ?? '', duration: duration ?? 0, has_preview: !!has_preview, video,
      })),
    })
    link.value = location.origin + href({ name: 'shared', id })
    await nextTick()
    await copier.value?.copy()
  } catch (error) {
    show(error instanceof ApiError ? error.message : 'Le serveur ne répond pas.')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="sharing">
    <button v-if="!link" type="button" class="button" :disabled="busy" @click="share"><Icon name="share" :size="18" />Partager</button>
    <template v-else>
      <CopyLink ref="copier" :link="link" label="Lien de partage" />
      <p class="hint">Qui a ce lien peut voir ces titres et les écouter, sans compte, pendant un an.</p>
    </template>
  </div>
</template>
