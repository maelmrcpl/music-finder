import { ref, watch } from 'vue'
import { ApiError, deleteAccount, fetchLibrary, fetchMe, logout, saveLibrary, type Library, type User } from './api'
import { merge } from './merge'
import { exchangeProfiles, leaveProfiles, profilesDirty, stamp } from './profileSync'
import { load, save } from './storage'
import { useLibrary } from './useLibrary'
import { useToast } from './useToast'

/** Dernier état commun à ce navigateur et au compte `owner`. */
interface Common {
  owner: string
  version: number
  selection: number[]
  recents: number[]
}
const isCommon = (v: unknown): v is Common => {
  const c = v as Common | null
  return !!c && typeof c.owner === 'string' && Number.isInteger(c.version) && Array.isArray(c.selection) && Array.isArray(c.recents)
}
const NOTHING: Common = { owner: '', version: 0, selection: [], recents: [] }
const MAX_RECENTS = 8

const available = ref(false)
const user = ref<User | null>(null)
const state = ref<'saved' | 'saving' | 'failed'>('saved')

const { selection, recents } = useLibrary()
const { show } = useToast()
const ids = (tracks: { id: number }[]) => tracks.map((t) => t.id)
// Relu à chaque fois : un autre onglet a pu enregistrer entre-temps.
const common = () => load('synchro', isCommon, NOTHING)
const listsDirty = () => {
  const { selection: s, recents: r } = common()
  return String(ids(selection.value)) !== String(s) || String(ids(recents.value)) !== String(r)
}

const dirty = () => listsDirty() || profilesDirty()

/** Applique ce que contient le compte, sans perdre ce qui a été fait ici depuis le dernier échange. */
function receive(owner: string, theirs: Library) {
  let before = common()
  if (before.owner !== owner) {
    // Sans compte jusqu'ici : les listes s'ajoutent. Celles d'une autre personne ne se mélangent pas.
    if (before.owner) selection.value = recents.value = []
    before = NOTHING
  }
  const mine = { selection: selection.value, recents: recents.value }
  save('synchro', { owner, version: theirs.version, selection: ids(theirs.selection), recents: ids(theirs.recents) })
  selection.value = merge(before.selection, mine.selection, theirs.selection)
  // Rôles inversés : les recherches de cet appareil viennent en premier.
  recents.value = merge(before.recents, theirs.recents, mine.recents).slice(0, MAX_RECENTS)
}

let timer: ReturnType<typeof setTimeout> | undefined
let running: Promise<void> | null = null

function later() {
  clearTimeout(timer)
  timer = setTimeout(() => void sync(), 800)
}

/** Échange avec le compte. `pull` : relire d'abord ce qu'il contient. */
function sync(pull = false): Promise<void> {
  clearTimeout(timer)
  running ??= exchange(pull).finally(() => {
    running = null
    if (user.value && state.value === 'saved' && dirty()) later() // modifié pendant l'échange
  })
  return running
}

async function exchange(pull: boolean) {
  const owner = user.value?.id
  if (!owner) return
  try {
    if (pull) receive(owner, await fetchLibrary())
    // Un autre appareil peut enregistrer au même moment : on réunit, puis on réessaie.
    for (let attempt = 0; attempt < 4 && listsDirty(); attempt++) {
      state.value = 'saving'
      const sent = { selection: selection.value, recents: recents.value }
      const { version } = common()
      const conflict = await saveLibrary({ version, ...sent })
      if (user.value?.id !== owner) return
      if (conflict) receive(owner, conflict)
      else save('synchro', { owner, version: version + 1, selection: ids(sent.selection), recents: ids(sent.recents) })
    }
    if (profilesDirty()) state.value = 'saving'
    await exchangeProfiles(owner, pull, () => user.value?.id === owner)
    if (user.value?.id !== owner) return
    state.value = 'saved'
  } catch (error) {
    state.value = 'failed'
    if (error instanceof ApiError && error.status === 401) {
      user.value = null
      show('Ta session a expiré. Reconnecte-toi pour retrouver ta sélection et tes profils sur tes appareils.')
    }
  }
}

watch([selection, recents, stamp], () => {
  if (!user.value || !dirty()) return
  state.value = 'saving'
  later()
})
const catchUp = () => {
  if (user.value && document.visibilityState === 'visible') void sync(true)
}

/** Au démarrage : qui est connecté, et qu'y a-t-il dans son compte ? */
async function start() {
  try {
    const me = await fetchMe()
    available.value = me.available
    user.value = me.user
  } catch {
    return // sans réponse, l'application fonctionne comme sans compte
  }
  await sync(true)
}

/** `empty` : effacer aussi d'ici ce que le compte garde. */
function forget(empty: boolean) {
  user.value = null // d'abord : les listes vidées ensuite ne doivent pas partir vers le compte
  clearTimeout(timer)
  save('synchro', null)
  leaveProfiles(empty)
}

async function signOut() {
  await running
  if (dirty()) await sync()
  if (!user.value) return // session déjà expirée : rien n'est vidé
  try {
    if (dirty()) throw new Error('derniers changements non enregistrés')
    await logout()
  } catch {
    show('Déconnexion impossible : le serveur ne répond pas. Ta sélection n’a pas été touchée.')
    return
  }
  forget(true)
  selection.value = []
  recents.value = []
  show('Déconnecté. Ta sélection et tes profils t’attendent dans ton compte.')
}

async function remove() {
  try {
    await deleteAccount()
  } catch {
    show('Suppression impossible : le serveur ne répond pas. Ton compte existe toujours.')
    return
  }
  forget(false)
  show('Compte supprimé. Ta sélection et tes profils restent dans ce navigateur.')
}

export const useAccount = () => ({ available, user, state, start, catchUp, sync, signOut, remove })
