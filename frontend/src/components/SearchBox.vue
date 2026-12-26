<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'
import { suggest } from '../api'
import type { Suggestion } from '../types'
import Icon from './Icon.vue'

const props = defineProps<{ large?: boolean; label?: string; focused?: boolean }>()
const emit = defineEmits<{ select: [track: Suggestion] }>()

const list = useId() // deux recherches peuvent coexister sur la page
const query = ref('')
const items = ref<Suggestion[]>([])
const active = ref(-1)
const open = ref(false)
const busy = ref(false)
const message = ref('')
// Les suggestions affichées répondent-elles à la saisie actuelle ? Et a-t-on déjà validé ?
let stale = false
let submitted = false
const input = ref<HTMLInputElement>()
let timer: ReturnType<typeof setTimeout> | undefined
let request: AbortController | null = null

const isLink = computed(() => /^\s*(https?:\/\/|(www\.|open\.|link\.|m\.|music\.)?(deezer|spotify|youtube|youtu)\.)/i.test(query.value))
const activeId = computed(() => (open.value && active.value >= 0 ? `${list}-${active.value}` : undefined))

watch(query, (value) => {
  clearTimeout(timer)
  request?.abort()
  message.value = ''
  stale = true
  submitted = false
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
    stale = false
    // Lien ambigu (même titre chez plusieurs artistes) : on laisse choisir.
    const ambiguous = isLink.value && new Set(found.map((t) => t.artist)).size > 1
    if (submitted && found.length && !ambiguous) {
      busy.value = false
      choose(found[0])
      return
    }
    message.value = found.length ? '' : 'Aucun titre trouvé. Essaie avec le nom de l’artiste.'
  } catch (error) {
    if (current.signal.aborted) return
    items.value = []
    message.value = error instanceof TypeError ? 'Le serveur ne répond pas.' : (error as Error).message
  }
  busy.value = false
  open.value = document.activeElement === input.value
}

/** Entrée : si les suggestions n'ont pas encore suivi la saisie, on attend les bonnes. */
function submit() {
  if (stale) submitted = query.value.trim().length >= 2
  else choose(items.value[active.value])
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

function leave() {
  open.value = false
  submitted = false // parti ailleurs : ne plus ouvrir de résultat à sa place
}

function move(step: number) {
  if (!items.value.length) return
  open.value = true
  active.value = (active.value + step + items.value.length) % items.value.length
  void nextTick(() => document.getElementById(`${list}-${active.value}`)?.scrollIntoView({ block: 'nearest' }))
}

onMounted(() => props.focused && input.value?.focus())
onBeforeUnmount(() => {
  clearTimeout(timer)
  request?.abort()
})
defineExpose({ focus: () => input.value?.focus() })
</script>

<template>
  <div class="search" :class="{ large: props.large }">
    <Icon name="search" class="lens" />
    <input
      ref="input"
      v-model="query"
      type="text"
      inputmode="search"
      enterkeyhint="search"
      maxlength="300"
      class="search-input"
      role="combobox"
      autocomplete="off"
      spellcheck="false"
      :aria-label="props.label ?? 'Rechercher un titre'"
      aria-autocomplete="list"
      :aria-controls="list"
      :aria-expanded="open"
      :aria-activedescendant="activeId"
      :placeholder="props.label ?? (props.large ? 'Artiste, titre ou lien' : 'Chercher un titre')"
      @focus="open = items.length > 0 || !!message"
      @blur="leave"
      @keydown.down.prevent="move(1)"
      @keydown.up.prevent="move(-1)"
      @keydown.enter.prevent="submit"
      @keydown.esc="open = false"
    />
    <span v-if="busy" class="spinner" role="status" aria-label="Recherche en cours" />
    <div v-show="open && (items.length || message)" class="menu">
      <ul v-if="items.length" :id="list" role="listbox" aria-label="Titres trouvés">
        <li
          v-for="(item, index) in items"
          :id="`${list}-${index}`"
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
