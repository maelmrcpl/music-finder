<script setup lang="ts">
import { computed } from 'vue'
import SearchBox from '../components/SearchBox.vue'
import PlayButton from '../components/PlayButton.vue'
import WaveCompare from '../components/WaveCompare.vue'
import example from '../example.json'
import { DEFAULT_WEIGHTS, total, verdict } from '../scoring'
import Icon from '../components/Icon.vue'
import { useFull } from '../useFull'
import { useToast } from '../useToast'
import { CRITERIA, CRITERION_INFO, type Match, type Track } from '../types'
import { useLibrary } from '../useLibrary'

defineEmits<{ select: [id: number] }>()
const { recents, clearRecents } = useLibrary()
const { history, listen, forgetHistory } = useFull()
const { show } = useToast()
const heard = computed(() => history.value.slice(0, 4))
const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`
// La suite de l'écoute : les autres titres de l'historique.
const again = (index: number) => {
  const entry = history.value[index]
  void listen(entry.track, history.value.map((e) => e.track), entry.time)
}
const forget = () => show('Historique d’écoute effacé', forgetHistory())
const source = example.source as Track
const match = example.match as unknown as Match
const score = total(match.criteria, DEFAULT_WEIGHTS)
const percent = (value: number) => Math.round(value * 100)
</script>

<template>
  <div class="home">
    <section class="pitch">
      <h1 tabindex="-1">Trouve les morceaux les plus proches de celui que tu aimes</h1>
      <p>
        Donne un titre. Music Finder compare le son et les habitudes d’écoute de centaines d’autres, t’explique chaque
        rapprochement et te les fait écouter ici, en entier quand une vidéo existe.
      </p>
      <SearchBox large @select="$emit('select', $event.id)" />
      <div v-if="recents.length" class="recents">
        <div class="bar">
          <h2>Recherches récentes</h2>
          <button type="button" class="text-button" @click="clearRecents">Effacer</button>
        </div>
        <ul>
          <li v-for="track in recents" :key="track.id">
            <button type="button" @click="$emit('select', track.id)">
              <img :src="track.cover" alt="" width="40" height="40" />
              <span class="names">
                <strong>{{ track.title }}</strong>
                <span>{{ track.artist }}</span>
              </span>
            </button>
          </li>
        </ul>
      </div>
      <p v-else class="hint">Un lien Deezer, Spotify ou YouTube fonctionne aussi. Gratuit, sans compte.</p>
    </section>

    <section v-if="heard.length" class="resume" aria-labelledby="resume-title">
      <div class="bar">
        <h2 id="resume-title">Reprendre l’écoute</h2>
        <button type="button" class="text-button" @click="forget">Effacer</button>
      </div>
      <ul>
        <li v-for="(entry, index) in heard" :key="entry.track.id">
          <button type="button" @click="again(index)">
            <span class="thumb">
              <img v-if="entry.track.cover" :src="entry.track.cover" alt="" width="64" height="64" />
              <Icon name="play" :size="22" />
            </span>
            <span class="names">
              <strong>{{ entry.track.title }}</strong>
              <span>{{ entry.track.artist }}</span>
              <span>{{ entry.time > 5 ? `Reprendre à ${clock(entry.time)}` : 'Réécouter' }}</span>
            </span>
            <span v-if="entry.time > 5 && entry.duration" class="heard" aria-hidden="true"><span :style="{ width: `${Math.min(100, (entry.time / entry.duration) * 100)}%` }" /></span>
          </button>
        </li>
      </ul>
    </section>

    <section class="example" aria-labelledby="example-title">
      <div class="bar">
        <h2 id="example-title">Un exemple réel</h2>
        <button type="button" class="button" @click="$emit('select', source.id)">Voir les morceaux proches de {{ source.title }}</button>
      </div>
      <div class="pair">
        <PlayButton :track="source" :size="72" />
        <div class="names">
          <strong>{{ source.title }}</strong>
          <span>{{ source.artist }}</span>
          <span>{{ Math.floor((source.bpm ?? 0) + 0.5) }} BPM</span>
        </div>
        <WaveCompare :source="source" :match="match" />
        <PlayButton :track="match" :size="72" />
        <div class="names">
          <strong>{{ match.title }}</strong>
          <span>{{ match.artist }}</span>
          <span>{{ Math.floor((match.bpm ?? 0) + 0.5) }} BPM</span>
        </div>
        <p class="total"><strong>{{ percent(score) }}</strong>{{ verdict(score) }}</p>
      </div>
      <ul class="why">
        <li v-for="c in CRITERIA" :key="c" :data-criterion="c">
          <span class="meter"><span :style="{ width: `${percent(match.criteria[c].score)}%` }" /></span>
          <strong>{{ CRITERION_INFO[c].label }} {{ percent(match.criteria[c].score) }}</strong>
          <span>{{ match.criteria[c].text }}</span>
        </li>
      </ul>
    </section>
  </div>
</template>
