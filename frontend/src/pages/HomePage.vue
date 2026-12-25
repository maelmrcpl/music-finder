<script setup lang="ts">
import SearchBox from '../components/SearchBox.vue'
import PlayButton from '../components/PlayButton.vue'
import WaveCompare from '../components/WaveCompare.vue'
import example from '../example.json'
import { DEFAULT_WEIGHTS, total, verdict } from '../scoring'
import { CRITERIA, CRITERION_INFO, type Match, type Track } from '../types'
import { useLibrary } from '../useLibrary'

defineEmits<{ select: [id: number] }>()
const { recents, clearRecents } = useLibrary()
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
        Donne un titre. Music Finder écoute les extraits, compare tempo, tonalité, ambiance, texture et affinités, puis
        t’explique chaque rapprochement.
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
