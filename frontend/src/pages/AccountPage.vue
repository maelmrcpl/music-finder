<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { fetchInvitation } from '../api'
import CopyLink from '../components/CopyLink.vue'
import GoogleButton from '../components/GoogleButton.vue'
import Icon from '../components/Icon.vue'
import { useAccount } from '../useAccount'
import { useLibrary } from '../useLibrary'

defineEmits<{ selection: [] }>()
const { available, user, state, sync, signOut, remove } = useAccount()
const { selection } = useLibrary()
const confirming = ref(false)
const busy = ref(false)
const invited = ref<{ code: string; count: number } | null>(null)
const inviteLink = computed(() => `${location.origin}/?parrain=${invited.value?.code}`)
watch(() => user.value?.id, async (id) => {
  invited.value = null
  if (id) invited.value = await fetchInvitation().catch(() => null) // sans réponse, le reste de la page suffit
}, { immediate: true })

async function run(action: () => Promise<void>) {
  busy.value = true
  await action()
  busy.value = confirming.value = false
}
</script>

<template>
  <section class="page account">
    <template v-if="user">
      <h1 tabindex="-1">Mon compte</h1>
      <p class="intro">{{ user.name }}<template v-if="user.email && user.email !== user.name">, {{ user.email }}</template></p>
      <div class="message">
        <p v-if="state === 'failed'" role="status">
          Tes derniers changements ne sont pas encore enregistrés : le serveur ne répond pas. Ils restent dans ce navigateur.
        </p>
        <p v-else role="status">
          {{ state === 'saving' ? 'Enregistrement en cours…' : 'Ta sélection, tes recherches récentes et tes profils sont enregistrés dans ton compte.' }}
          Tu les retrouves sur chaque appareil où tu te connectes.
        </p>
        <div class="actions">
          <button v-if="state === 'failed'" type="button" class="button" @click="sync()">
            <Icon name="refresh" :size="18" />Réessayer
          </button>
          <button type="button" class="button" @click="$emit('selection')">
            <Icon name="bookmark" :size="18" />Ma sélection ({{ selection.length }})
          </button>
          <button type="button" class="button" :disabled="busy" @click="run(signOut)">Me déconnecter</button>
        </div>
      </div>
      <div v-if="invited" class="message">
        <h2>Inviter</h2>
        <p>
          Donne ce lien à tes proches.
          {{ invited.count ? `${invited.count} compte${invited.count > 1 ? 's' : ''} créé${invited.count > 1 ? 's' : ''} avec lui.` : 'Aucun compte créé avec lui pour l’instant.' }}
        </p>
        <CopyLink :link="inviteLink" label="Ton lien d’invitation" />
      </div>
      <button v-if="!confirming" type="button" class="text-button danger" @click="confirming = true">
        <Icon name="trash" :size="16" />Supprimer mon compte
      </button>
      <div v-else class="notice" role="alert">
        <p>
          Ton nom, ton adresse e-mail, ta sélection et tes profils enregistrés seront effacés du serveur, sans retour possible. La
          copie gardée dans ce navigateur est conservée.
        </p>
        <div class="actions">
          <button type="button" class="button" :disabled="busy" @click="run(remove)">Supprimer définitivement</button>
          <button type="button" class="button" @click="confirming = false">Garder mon compte</button>
        </div>
      </div>
    </template>

    <template v-else-if="available">
      <h1 tabindex="-1">Se connecter</h1>
      <p class="intro">
        Un compte garde ta sélection, tes recherches récentes et tes profils du mode infini, pour les retrouver sur ton téléphone comme sur ton
        ordinateur. Tout le reste fonctionne sans compte.
      </p>
      <GoogleButton />
      <p class="hint">
        Google transmet seulement ton nom et ton adresse e-mail. Ce que tu as déjà ici sera ajouté à ton compte.
      </p>
    </template>

    <template v-else>
      <h1 tabindex="-1">Comptes indisponibles</h1>
      <p class="intro">
        La connexion n’est pas activée sur ce serveur, ou il ne répond pas. Ta sélection reste enregistrée dans ce navigateur.
      </p>
    </template>
  </section>
</template>
