<script setup lang="ts">
import { nextTick, ref } from 'vue'
import { FREE, MAX_PROFILES, useProfiles } from '../useProfiles'
import { useRadio } from '../useRadio'
import { useToast } from '../useToast'
import Icon from './Icon.vue'

const { profiles, profile, unsaved, create, rename, remove } = useProfiles()
const { choose, stop } = useRadio()
const { show } = useToast()
const editing = ref<'' | 'new' | 'rename'>('')
const name = ref('')
const field = ref<HTMLInputElement>()

async function edit(what: 'new' | 'rename') {
  editing.value = what
  name.value = what === 'new' ? '' : profile.value.name
  await nextTick()
  field.value?.select()
  field.value?.focus()
}
function save() {
  if (!name.value.trim()) return
  if (editing.value === 'rename') rename(profile.value.id, name.value)
  else {
    const made = create(name.value)
    if (made) choose(made.id)
  }
  editing.value = ''
}
function erase() {
  const { id, name: label } = profile.value
  stop()
  choose(FREE)
  const undo = remove(id)
  if (undo) show(`Profil « ${label} » supprimé`, () => { undo(); choose(id) })
}
</script>

<template>
  <div class="profiles">
    <div class="presets" role="group" aria-label="Profil">
      <button type="button" :aria-pressed="unsaved" @click="choose(FREE)">Sans profil</button>
      <button v-for="p in profiles" :key="p.id" type="button" :aria-pressed="p.id === profile.id" @click="choose(p.id)">{{ p.name }}</button>
      <button v-if="profiles.length < MAX_PROFILES" type="button" @click="edit('new')">Nouveau profil</button>
    </div>
    <form v-if="editing" class="paste" @submit.prevent="save" @keydown.esc="editing = ''">
      <label>{{ editing === 'new' ? 'Nom du nouveau profil' : 'Nouveau nom' }}<input ref="field" v-model="name" maxlength="40" autocomplete="off" /></label>
      <button type="submit" class="button" :disabled="!name.trim()">{{ editing === 'new' ? 'Créer' : 'Renommer' }}</button>
    </form>
    <p class="hint">
      {{ unsaved ? 'Rien n’est enregistré : tes titres et tes avis guident cette écoute, puis sont oubliés.' : `« ${profile.name} » retient ses titres de départ, tes avis et ses réglages pour la prochaine fois.` }}
    </p>
    <div v-if="!editing && !unsaved" class="tools">
      <button type="button" class="text-button" @click="edit('rename')">Renommer</button>
      <button type="button" class="text-button" @click="erase"><Icon name="trash" :size="16" />Supprimer ce profil</button>
    </div>
  </div>
</template>
