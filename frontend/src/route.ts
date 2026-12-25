import { ref } from 'vue'

export type Route =
  | { name: 'home' }
  | { name: 'results'; id: number }
  | { name: 'selection' }
  | { name: 'about' }
  | { name: 'missing' }
  | { name: 'missing' }

function read(): Route {
  if (location.pathname !== '/') return { name: 'missing' }
  const params = new URLSearchParams(location.search)
  const id = Number(params.get('titre'))
  if (Number.isSafeInteger(id) && id > 0) return { name: 'results', id }
  const page = params.get('page')
  if (page === 'selection') return { name: 'selection' }
  if (page === 'a-propos') return { name: 'about' }
  return params.has('titre') || page ? { name: 'missing' } : { name: 'home' }
}

export function href(route: Route): string {
  if (route.name === 'results') return `/?titre=${route.id}`
  if (route.name === 'selection') return '/?page=selection'
  if (route.name === 'about') return '/?page=a-propos'
  return '/'
}

export const route = ref<Route>(read())

export function navigate(to: Route) {
  if (href(to) !== location.pathname + location.search) history.pushState({}, '', href(to))
  route.value = to
  window.scrollTo({ top: 0 })
}

window.addEventListener('popstate', () => (route.value = read()))
