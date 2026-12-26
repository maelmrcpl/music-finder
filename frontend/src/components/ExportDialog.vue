<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ApiError, connectUrl, exportPlaylist, fetchExportServices, type ExportEvent } from '../api'
import { asText } from '../exports'
import { useFull } from '../useFull'
import { keepPending, takePending, type ExportRequest, type ExportTrack } from '../pendingExport'
import Icon from './Icon.vue'

const SERVICES = [
  { id: 'spotify', name: 'Spotify' },
  { id: 'youtube', name: 'YouTube' },
  { id: 'deezer', name: 'Deezer' },
  { id: 'apple', name: 'Apple Music' },
  { id: 'soundcloud', name: 'SoundCloud' },
] as const
type Service = (typeof SERVICES)[number]
const MAX = 200
const SIZES = [10, 20, 30, 50]
const DEFAULT_SIZE = 20 // chaque titre compte dans la limite quotidienne de YouTube

const full = useFull()
let folded = false // lecteur réduit par cette fenêtre : elle le rouvre en partant
let wasPlaying = false
function closed() {
  if (folded && full.state.folded) full.unfold(wasPlaying)
  folded = false
}
const dialog = ref<HTMLDialogElement>()
const direct = ref<Record<string, { connected: boolean }>>({})
const service = ref<Service>(SERVICES[0])
const name = ref('')
const tracks = ref<ExportTrack[]>([])
const pick = ref(false)
const size = ref(0) // nombre de titres choisi, 0 pour tous
const progress = ref<Extract<ExportEvent, { type: 'progress' }> | null>(null)
const result = ref<Extract<ExportEvent, { type: 'done' }> | null>(null)
const failure = ref<{ message: string; reconnect: boolean } | null>(null)
const copied = ref<'no' | 'yes' | 'refused'>('no')

const chosen = computed(() => (size.value ? tracks.value.slice(0, size.value) : tracks.value))
const sent = computed(() => chosen.value.slice(0, MAX))
const sizes = computed(() => SIZES.filter((n) => n < tracks.value.length))
const isDirect = computed(() => service.value.id in direct.value)
const connected = computed(() => !!direct.value[service.value.id]?.connected)
const ratio = computed(() => (progress.value?.total ? progress.value.done / progress.value.total : 0))
const missing = computed(() => {
  const ids = new Set(result.value?.missing)
  return sent.value.filter((t) => ids.has(t.id))
})
const count = (n: number) => `${n} titre${n > 1 ? 's' : ''}`

function clear() {
  progress.value = result.value = failure.value = null
  copied.value = 'no'
}
function choose(item: Service) {
  clear()
  service.value = item
}

async function refresh() {
  try {
    direct.value = await fetchExportServices()
  } catch {
    direct.value = {} // sans réponse, il reste le service de transfert
  }
}
async function open(request: ExportRequest) {
  // Fenêtre refermée pendant un export : on retrouve celui en cours, sans en commencer un autre.
  if (!progress.value) {
    clear()
    name.value = request.name.slice(0, 100)
    tracks.value = request.tracks.map(({ id, title, artist, isrc }) => ({ id, title, artist, isrc }))
    pick.value = !!request.pick
    size.value = request.pick && request.tracks.length > DEFAULT_SIZE ? DEFAULT_SIZE : 0
  }
  // La fenêtre passerait devant la vidéo, ce que YouTube interdit.
  folded = !!full.state.track && !full.state.folded
  wasPlaying = full.state.playing || full.state.phase === 'searching'
  if (folded) full.fold()
  dialog.value?.showModal()
  if (!progress.value) await refresh()
}
defineExpose({ open })

/** Quitte la page pour demander l'autorisation ; l'export reprend au retour. */
function authorize() {
  keepPending({ service: service.value.id, name: name.value, tracks: sent.value })
  location.assign(connectUrl(service.value.id))
}

async function create() {
  if (progress.value || !name.value.trim()) return
  if (!connected.value) return authorize()
  clear()
  progress.value = { type: 'progress', stage: 'match', done: 0, total: sent.value.length }
  try {
    await exportPlaylist(service.value.id, name.value, sent.value, (event) => {
      if (event.type === 'progress') progress.value = event
      else if (event.type === 'done') result.value = event
      else failure.value = event
    })
    if (!result.value && !failure.value) throw new Error('interrompu')
  } catch (error) {
    failure.value =
      error instanceof ApiError
        ? { message: error.message, reconnect: error.status === 401 }
        : { message: `La connexion a été coupée. Regarde sur ${service.value.name} si la playlist existe avant de réessayer.`, reconnect: false }
  }
  progress.value = null
}

watch(size, () => (copied.value = 'no'))
async function copy() {
  try {
    await navigator.clipboard.writeText(asText(chosen.value))
    copied.value = 'yes'
  } catch {
    copied.value = 'refused'
  }
}

// Retour de la page d'autorisation : on reprend là où l'on en était.
onMounted(async () => {
  const pending = takePending()
  const wanted = SERVICES.find((s) => s.id === pending?.service)
  if (!pending || !wanted || !pending.tracks.length) return
  await open(pending)
  service.value = wanted
  if (connected.value) await create()
})
</script>

<template>
  <dialog ref="dialog" class="export" @close="closed" aria-labelledby="export-title" @click.self="dialog?.close()">
    <div class="sheet">
      <header>
        <h2 id="export-title">Créer une playlist</h2>
        <button type="button" class="icon" aria-label="Fermer" title="Fermer" @click="dialog?.close()">
          <Icon name="close" :size="18" />
        </button>
      </header>

      <div class="presets services-list" role="group" aria-label="Service de musique">
        <button
          v-for="item in SERVICES"
          :key="item.id"
          type="button"
          :aria-pressed="service.id === item.id"
          :disabled="!!progress"
          @click="choose(item)"
        >
          {{ item.name }}
        </button>
      </div>

      <label v-if="pick && sizes.length && !result && !progress" class="field amount">
        Titres à envoyer
        <select v-model.number="size">
          <option v-for="n in sizes" :key="n" :value="n">Les {{ n }} premiers</option>
          <option :value="0">Tous ({{ tracks.length }})</option>
        </select>
      </label>

      <div v-if="result" class="outcome" role="status">
        <p>
          <strong>{{ result.added ? `Playlist créée avec ${count(result.added)}.` : 'Playlist créée, mais encore vide.' }}</strong>
          Elle est privée : toi seul peux la voir.
        </p>
        <p v-if="result.note" class="notice">{{ result.note }}</p>
        <div class="actions">
          <a class="button primary" :href="result.url" target="_blank" rel="noopener noreferrer">
            <Icon name="external" :size="18" />Ouvrir dans {{ service.name }}
          </a>
        </div>
        <template v-if="missing.length">
          <p>{{ count(missing.length) }} {{ missing.length > 1 ? 'n’y sont pas' : 'n’y est pas' }} :</p>
          <ul class="missing">
            <li v-for="track in missing" :key="track.id">{{ track.title }}, {{ track.artist }}</li>
          </ul>
        </template>
      </div>

      <div v-else-if="progress" class="outcome" role="status">
        <p>
          {{ progress.stage === 'match' ? `Recherche des titres sur ${service.name}` : 'Ajout à la playlist' }}
          {{ progress.done }}/{{ progress.total }}
        </p>
        <span class="track" aria-hidden="true"><span :style="{ transform: `scaleX(${ratio})` }" /></span>
        <p class="hint">Garde cette page ouverte jusqu’à la fin.</p>
      </div>

      <form v-else-if="isDirect" class="outcome" @submit.prevent="create">
        <div v-if="failure" class="notice" role="alert">
          <p>{{ failure.message }}</p>
          <button v-if="failure.reconnect" type="button" class="text-button" @click="authorize">
            <Icon name="refresh" :size="16" />Autoriser à nouveau
          </button>
        </div>
        <label class="named">
          Nom de la playlist
          <input v-model="name" type="text" maxlength="100" required autocomplete="off" />
        </label>
        <button type="submit" class="button primary">
          <Icon name="playlist" :size="18" />Créer sur {{ service.name }} ({{ count(sent.length) }})
        </button>
        <p class="hint">
          <template v-if="!connected">{{ service.name }} te demandera d’abord ton accord. </template>
          <template v-if="chosen.length > MAX">Seuls les {{ MAX }} premiers titres seront envoyés. </template>
          La playlist sera privée.
        </p>
      </form>

      <div v-else class="outcome">
        <p>
          Pour {{ service.name }}, la playlist se crée avec TuneMyMusic, un service de transfert gratuit jusqu’à 500 titres.
        </p>
        <ol class="steps">
          <li>
            <button type="button" class="button" @click="copy">
              <Icon :name="copied === 'yes' ? 'check' : 'copy'" :size="18" />{{ copied === 'yes' ? 'Liste copiée' : `Copier la liste (${count(chosen.length)})` }}
            </button>
          </li>
          <li>
            <a class="button" href="https://www.tunemymusic.com/fr/transfer" target="_blank" rel="noopener noreferrer">
              <Icon name="external" :size="18" />Ouvrir TuneMyMusic
            </a>
          </li>
          <li>Choisis « Texte » comme source, tout en bas de la liste, puis colle.</li>
          <li>Choisis {{ service.name }} comme destination et lance le transfert.</li>
        </ol>
        <p v-if="copied === 'refused'" class="notice" role="alert">
          Copie refusée par le navigateur. Tu peux aussi exporter tes titres en fichier depuis « Ma sélection ».
        </p>
        <span class="visually-hidden" role="status">{{ copied === 'yes' ? 'Liste copiée' : '' }}</span>
      </div>
    </div>
  </dialog>
</template>
