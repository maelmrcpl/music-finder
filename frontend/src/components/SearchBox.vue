<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { suggest } from '../api'
import type { Suggestion } from '../types'
import Icon from './Icon.vue'

const props = defineProps<{ large?: boolean }>()
const emit = defineEmits<{ select: [track: Suggestion] }>()

const query = ref('')
const items = ref<Suggestion[]>([])
const active = ref(-1)
const open = ref(false)
const busy = ref(false)
const message = ref('')
const input = ref<HTMLInputElement>()
let timer: ReturnType<typeof setTimeout> | undefined
let request: AbortController | null = null

const isLink = computed(() => /^\s*(https?:\/\/|(www\.|open\.|link\.|m\.|music\.)?(deezer|spotify|youtube|youtu)\.)/i.test(query.value))
const activeId = computed(() => (open.value && active.value >= 0 ? `suggestion-${active.value}` : undefined))

watch(query, (value) => {
  clearTimeout(timer)
  request?.abort()
  message.value = ''
  if (value.trim().length < 2) {
    items.value = []
    open.value = busy.value = false
    return
  }
  busy.value = true
  timer = setTimeout(() => void search(value), isLink.value ? 0 : 220)
})

async function search(value: string) {
  const current = (request = new AbortController())
  try {
    const found = await suggest(value, current.signal)
    if (current.signal.aborted) return
    items.value = found
    active.value = found.length ? 0 : -1
    message.value = found.length ? '' : 'Aucun titre trouvé. Essaie avec le nom de l’artiste.'
  } catch (error) {
    if (current.signal.aborted) return
    items.value = []
    message.value = error instanceof TypeError ? 'Le serveur ne répond pas.' : (error as Error).message
  }
  busy.value = false
  open.value = document.activeElement === input.value
}

function choose(item: Suggestion | undefined) {
  if (!item) return
  emit('select', item)
  clearTimeout(timer)
  request?.abort()
  query.value = ''
  items.value = []
  open.value = false
  input.value?.blur()
}

function move(step: number) {
  if (!items.value.length) return
  open.value = true
  active.value = (active.value + step + items.value.length) % items.value.length
  void nextTick(() => document.getElementById(`suggestion-${active.value}`)?.scrollIntoView({ block: 'nearest' }))
}

function shortcut(event: KeyboardEvent) {
  const typing = (event.target as HTMLElement).closest('input, textarea, select')
  if (event.key === '/' && !typing) {
    event.preventDefault()
    input.value?.focus()
  }
}

document.addEventListener('keydown', shortcut)
onBeforeUnmount(() => {
  document.removeEventListener('keydown', shortcut)
  clearTimeout(timer)
  request?.abort()
})
defineExpose({ fill: (text: string) => { query.value = text; input.value?.focus() } })
</script>

<template>
  <div class="search" :class="{ large: props.large }">
    <Icon name="search" class="lens" />
    <input
      ref="input"
      v-model="query"
      type="text"
      role="combobox"
      autocomplete="off"
      spellcheck="false"
      aria-label="Rechercher un titre"
      aria-autocomplete="list"
      aria-controls="suggestions"
      :aria-expanded="open"
      :aria-activedescendant="activeId"
      placeholder="Artiste, titre ou lien"
      @focus="open = items.length > 0 || !!message"
      @blur="open = false"
      @keydown.down.prevent="move(1)"
      @keydown.up.prevent="move(-1)"
      @keydown.enter.prevent="choose(items[active])"
      @keydown.esc="open = false"
    />
    <span v-if="busy" class="spinner" role="status" aria-label="Recherche en cours" />
    <div v-show="open && (items.length || message)" class="menu">
      <ul v-if="items.length" id="suggestions" role="listbox" aria-label="Titres trouvés">
        <li
          v-for="(item, index) in items"
          :id="`suggestion-${index}`"
          :key="item.id"
          role="option"
          :aria-selected="index === active"
          @mousedown.prevent
          @mousemove="active = index"
          @click="choose(item)"
        >
          <img :src="item.cover" alt="" width="40" height="40" loading="lazy" />
          <span class="names">
            <strong>{{ item.title }}</strong>
            <span>{{ item.artist }}<template v-if="item.album"> · {{ item.album }}</template></span>
          </span>
        </li>
      </ul>
      <p v-else role="status">{{ message }}</p>
    </div>
  </div>
</template>
