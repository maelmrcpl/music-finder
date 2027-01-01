<script setup lang="ts">
import { SLOWED, type Settings } from '../useProfiles'

const slowed = defineModel<Settings['slowed']>({ required: true })
const explained = {
  pareil: 'Des titres ralentis seulement si tu pars d’un titre ralenti.',
  oui: 'Toutes les versions sont permises, une seule par chanson.',
  non: 'Un titre ralenti ou accéléré laisse sa place à la version normale.',
}
</script>

<template>
  <fieldset class="options">
    <legend><h3>Slowed et sped up</h3></legend>
    <div class="presets">
      <button v-for="(label, name) in SLOWED" :key="name" type="button" :aria-pressed="slowed === name" @click="slowed = name">{{ label }}</button>
    </div>
    <p class="hint">{{ explained[slowed] }}</p>
  </fieldset>
</template>
