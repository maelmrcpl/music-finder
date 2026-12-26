<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ApiError, fetchArticle, type Article } from '../api'
import Icon from '../components/Icon.vue'
import { positionToRestore } from '../route'

const props = defineProps<{ id: number }>()
const emit = defineEmits<{ explore: [id: number]; home: []; title: [name: string] }>()

const article = ref<Article | null>(null)
const problem = ref<{ message: string; retry: boolean; unknown: boolean } | null>(null)
const position = positionToRestore()
const read = ref(0) // part de l'article déjà parcourue, de 0 à 1
const body = ref<HTMLElement>()

const chapters = computed(() =>
  (article.value?.sections ?? []).map((s, index) => ({ ...s, anchor: `partie-${index}` })).filter((s) => s.title && s.level === 2),
)
const minutes = computed(() => {
  const words = (article.value?.sections ?? []).reduce((n, s) => n + s.paragraphs.join(' ').split(/\s+/).length, 0)
  return Math.max(1, Math.round(words / 220))
})

async function load() {
  problem.value = null
  try {
    article.value = await fetchArticle(props.id)
    emit('title', article.value.title)
    requestAnimationFrame(() => {
      if (position) window.scrollTo({ top: position })
      measure()
    })
  } catch (error) {
    const known = error instanceof ApiError
    const message = known ? error.message : 'Le serveur ne répond pas.'
    problem.value = { message, retry: !known || error.status !== 404, unknown: message === 'Titre introuvable.' }
  }
}
function measure() {
  const box = body.value?.getBoundingClientRect()
  if (!box) return
  read.value = Math.min(1, Math.max(0, (window.innerHeight - box.top) / box.height))
}
const go = (anchor: string) => {
  const target = document.getElementById(anchor)
  target?.scrollIntoView({ block: 'start' })
  target?.focus({ preventScroll: true })
}
onMounted(() => {
  void load()
  window.addEventListener('scroll', measure, { passive: true })
})
onBeforeUnmount(() => window.removeEventListener('scroll', measure))
</script>

<template>
  <section v-if="problem" class="page">
    <h1 tabindex="-1">Pas d’article à lire</h1>
    <p class="intro" role="alert">{{ problem.message }}</p>
    <div class="actions">
      <button v-if="problem.retry" type="button" class="button" @click="load"><Icon name="refresh" :size="18" />Réessayer</button>
      <button v-if="problem.unknown" type="button" class="button" @click="emit('home')"><Icon name="search" :size="18" />Chercher un titre</button>
      <button v-else type="button" class="button" @click="emit('explore', id)"><Icon name="search" :size="18" />Voir les titres proches</button>
    </div>
  </section>
  <div v-else class="page reading">
    <span class="read" aria-hidden="true"><span :style="{ transform: `scaleX(${read})` }" /></span>
    <aside v-if="chapters.length > 1">
      <nav aria-label="Sommaire">
        <h2>Sommaire</h2>
        <ol>
          <li v-for="c in chapters" :key="c.anchor"><a :href="`#${c.anchor}`" @click.prevent="go(c.anchor)">{{ c.title }}</a></li>
        </ol>
      </nav>
    </aside>
    <article>
      <template v-if="article">
        <h1 tabindex="-1">{{ article.title }}</h1>
        <p class="intro">
          {{ minutes }} min de lecture<template v-if="article.lang !== 'fr'">, en anglais : Wikipédia n’a pas d’article en français</template>
        </p>
        <button type="button" class="button" @click="emit('explore', id)">
          <Icon name="search" :size="18" />Voir les titres proches
        </button>
        <div ref="body" class="text" :lang="article.lang">
          <template v-for="(s, index) in article.sections" :key="index">
            <component :is="`h${s.level}`" v-if="s.title" :id="`partie-${index}`" tabindex="-1">{{ s.title }}</component>
            <p v-for="(paragraph, n) in s.paragraphs" :key="n">{{ paragraph }}</p>
          </template>
        </div>
        <p class="hint">
          Texte de <a :href="article.url" target="_blank" rel="noopener noreferrer">Wikipédia</a> et de ses contributeurs, sous
          licence <a href="https://creativecommons.org/licenses/by-sa/4.0/deed.fr" target="_blank" rel="noopener noreferrer">CC BY-SA 4.0</a>.
          Les listes, tableaux et notes n’y sont pas repris.
        </p>
      </template>
      <div v-else role="status" aria-label="Chargement de l’article">
        <h1 tabindex="-1" class="visually-hidden">Article en cours de chargement</h1>
        <span class="skeleton" style="width: 45%; height: 40px" />
        <span v-for="n in 9" :key="n" class="skeleton" :style="{ width: `${70 + ((n * 13) % 30)}%`, height: '18px' }" />
      </div>
    </article>
  </div>
</template>
