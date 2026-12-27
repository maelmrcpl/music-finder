import { computed } from 'vue'
import { fetchProfiles, saveProfiles, type Profiles } from './api'
import { load, save } from './storage'
import { useProfiles } from './useProfiles'

/** Échange des profils du mode infini avec le compte. */

interface Common {
  owner: string
  version: number
  /** Ce que le compte contenait au dernier échange : la date de chaque profil et de chaque repos. */
  stamp: string
}
const isCommon = (v: unknown): v is Common => {
  const c = v as Common | null
  return !!c && typeof c.owner === 'string' && Number.isInteger(c.version) && typeof c.stamp === 'string'
}
const NOTHING: Common = { owner: '', version: 0, stamp: '' }
const common = () => load('synchro-profils', isCommon, NOTHING)

const { shelf, receive, clear } = useProfiles()
export const stamp = computed(() => {
  const { profiles, tired } = shelf()
  return [...profiles.map((p) => `${p.id}:${p.changed}`), ...tired.map((t) => `${t.track.id}:${t.changed}`)].sort().join(' ')
})
export const profilesDirty = () => stamp.value !== common().stamp

function take(owner: string, theirs: Profiles) {
  const before = common()
  // Les profils d'une autre personne ne se mélangent pas aux siens.
  if (before.owner && before.owner !== owner) clear()
  receive({ profiles: theirs.profiles, tired: theirs.tired }, before.owner !== owner)
  const seen = [...theirs.profiles.map((p) => `${p.id}:${p.changed}`), ...theirs.tired.map((t) => `${t.track.id}:${t.changed}`)]
  save('synchro-profils', { owner, version: theirs.version, stamp: seen.sort().join(' ') })
}

/** `still` : la même personne est toujours connectée. */
export async function exchangeProfiles(owner: string, pull: boolean, still: () => boolean) {
  if (pull || common().owner !== owner) take(owner, await fetchProfiles())
  for (let attempt = 0; attempt < 4 && profilesDirty(); attempt++) {
    const { version } = common()
    const sent = stamp.value
    const conflict = await saveProfiles({ version, ...shelf() })
    if (!still()) return
    if (conflict) take(owner, conflict)
    else save('synchro-profils', { owner, version: version + 1, stamp: sent })
  }
}

/** `empty` : ordinateur partagé, rien ne doit rester. */
export function leaveProfiles(empty: boolean) {
  save('synchro-profils', null)
  if (empty) clear()
}
