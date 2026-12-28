<script setup lang="ts">
import { SLOWED } from '../useProfiles'
import { useRadio } from '../useRadio'

// Le même réglage pour la recherche et le mode infini.
const { station, set } = useRadio()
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
      <button v-for="(label, name) in SLOWED" :key="name" type="button" :aria-pressed="station.settings.slowed === name" @click="set({ slowed: name })">{{ label }}</button>
    </div>
    <p class="hint">{{ explained[station.settings.slowed] }}</p>
  </fieldset>
</template>
