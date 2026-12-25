import { ref } from 'vue'

export type Route =
  | { name: 'home' }
  | { name: 'results'; id: number }
  | { name: 'selection' }
  | { name: 'about' }
  | { name: 'account' }
  | { name: 'missing' }

function read(): Route {
  if (!['/', '/index.html'].includes(location.pathname)) return { name: 'missing' }
  const params = new URLSearchParams(location.search)
  const id = Number(params.get('titre'))
  if (Number.isSafeInteger(id) && id > 0 && id < 1e15) return { name: 'results', id }
  const page = params.get('page')
  if (page === 'selection') return { name: 'selection' }
  if (page === 'a-propos') return { name: 'about' }
  if (page === 'compte') return { name: 'account' }
  return params.has('titre') || page ? { name: 'missing' } : { name: 'home' }
}

export function href(route: Route): string {
  if (route.name === 'results') return `/?titre=${route.id}`
  if (route.name === 'selection') return '/?page=selection'
  if (route.name === 'about') return '/?page=a-propos'
  if (route.name === 'account') return '/?page=compte'
  if (route.name === 'missing') return location.pathname + location.search
  return '/'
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
