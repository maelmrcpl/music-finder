import { ref } from 'vue'
import { load, save } from './storage'

export type Route =
  | { name: 'home' }
  | { name: 'results'; ids: number[] }
  | { name: 'artist'; id: number }
  | { name: 'selection' }
  | { name: 'radio' }
  | { name: 'shared'; id: string }
  | { name: 'about' }
  | { name: 'account' }
  | { name: 'privacy' }
  | { name: 'legal' }
  | { name: 'missing' }

export const MAX_SOURCES = 3
/** Pages sans paramètre, par leur nom dans l'adresse. */
const PAGES = {
  selection: 'selection', infini: 'radio', 'a-propos': 'about', compte: 'account', confidentialite: 'privacy', 'mentions-legales': 'legal',
} as const
const isId = (id: number) => Number.isSafeInteger(id) && id > 0 && id < 1e15

function read(): Route {
  if (!['/', '/index.html'].includes(location.pathname)) return { name: 'missing' }
  const params = new URLSearchParams(location.search)
  // « titre=1,2 » : plusieurs titres de départ.
  const ids = [...new Set((params.get('titre') ?? '').split(',').map(Number))]
  if (ids.length <= MAX_SOURCES && ids.every(isId)) return { name: 'results', ids }
  const artist = Number(params.get('artiste'))
  if (isId(artist)) return { name: 'artist', id: artist }
  const shared = params.get('partage')
  if (shared && /^[\w-]{12}$/.test(shared)) return { name: 'shared', id: shared }
  const page = params.get('page') as keyof typeof PAGES | null
  if (page && Object.hasOwn(PAGES, page)) return { name: PAGES[page] }
  return params.has('titre') || params.has('artiste') || shared !== null || page ? { name: 'missing' } : { name: 'home' }
}

export function href(route: Route): string {
  if (route.name === 'home') return '/'
  if (route.name === 'results') return `/?titre=${route.ids.join(',')}`
  if (route.name === 'artist') return `/?artiste=${route.id}`
  if (route.name === 'shared') return `/?partage=${route.id}`
  if (route.name === 'missing') return location.pathname + location.search
  return `/?page=${Object.entries(PAGES).find(([, name]) => name === route.name)![0]}`
}

export const route = ref<Route>(read())

/** Retour d'une page d'autorisation : service connecté ou problème rencontré. Lu une seule fois. */
export function takeNews(): { connected: string | null; problem: string | null } {
  const params = new URLSearchParams(location.search)
  const news = { connected: params.get('connexion'), problem: params.get('probleme') }
  if (news.connected || news.problem) {
    params.delete('connexion')
    params.delete('probleme')
    history.replaceState(history.state, '', location.pathname + (params.size ? `?${params}` : ''))
  }
  return news
}

/** Code de parrainage reçu : gardé un mois dans ce navigateur, jusqu'à la création d'un compte. */
const MONTH = 30 * 86_400_000
const isInvitation = (v: unknown): v is { code: string; until: number } =>
  typeof (v as { code?: unknown } | null)?.code === 'string' && typeof (v as { until?: unknown }).until === 'number'
export function takeInvitation() {
  const params = new URLSearchParams(location.search)
  const code = params.get('parrain')
  if (code === null) return
  if (/^[\w-]{8}$/.test(code)) save('parrain', { code, until: Date.now() + MONTH })
  params.delete('parrain')
  history.replaceState(history.state, '', location.pathname + (params.size ? `?${params}` : ''))
}
export const invitation = () => {
  const kept = load('parrain', isInvitation, { code: '', until: 0 })
  return kept.until > Date.now() ? kept.code : ''
}
export const forgetInvitation = () => localStorage.removeItem('music-finder:parrain')

/** Position de défilement de chaque page quittée, pour la retrouver au retour. */
const positions = new Map<string, number>()
let current = href(route.value)
let comingBack = false

/** Position à rétablir après un retour en arrière, sinon 0. */
export const positionToRestore = () => (comingBack ? (positions.get(current) ?? 0) : 0)

function leave(next: string, back: boolean) {
  positions.set(current, window.scrollY)
  current = next
  comingBack = back
}

export function navigate(to: Route) {
  leave(href(to), false)
  if (href(to) !== location.pathname + location.search) history.pushState({}, '', href(to))
  route.value = to
  window.scrollTo({ top: 0 })
}

history.scrollRestoration = 'manual'
window.addEventListener('popstate', () => {
  const next = read()
  leave(href(next), true)
  route.value = next
  if (next.name !== 'results') window.scrollTo({ top: positionToRestore() })
})
