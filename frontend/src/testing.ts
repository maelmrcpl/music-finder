import { afterEach, beforeEach, vi } from 'vitest'

/** Faux lecteur audio : happy-dom ne lit pas de son. */
export class FakeAudio extends EventTarget {
  static last: FakeAudio
  src = ''
  volume = 1
  currentTime = 0
  duration = 30
  preload = ''
  paused = true
  constructor() {
    super()
    FakeAudio.last = this
  }
  play() {
    this.paused = false
    this.dispatchEvent(new Event('playing'))
    return Promise.resolve()
  }
  pause() {
    this.paused = true
    this.dispatchEvent(new Event('pause'))
  }
  load() {}
  getAttribute() {
    return this.src || null
  }
  removeAttribute() {
    this.src = ''
  }
}

/** Faux flux de résultats, piloté par les tests. */
export class FakeEventSource {
  static all: FakeEventSource[] = []
  onmessage: ((message: { data: string }) => void) | null = null
  onerror: (() => void) | null = null
  closed = false
  url: string
  constructor(url: string) {
    this.url = url
    FakeEventSource.all.push(this)
  }
  static get last() {
    return FakeEventSource.all.at(-1)!
  }
  send(event: object) {
    this.onmessage?.({ data: JSON.stringify(event) })
  }
  close() {
    this.closed = true
  }
}

/** Stockage local en mémoire : celui de Node masque celui de l'environnement de test. */
class MemoryStorage {
  private data = new Map<string, string>()
  getItem = (key: string) => this.data.get(key) ?? null
  setItem = (key: string, value: string) => void this.data.set(key, String(value))
  removeItem = (key: string) => void this.data.delete(key)
  clear = () => this.data.clear()
}

vi.stubGlobal('localStorage', new MemoryStorage())
vi.stubGlobal('Audio', FakeAudio)
vi.stubGlobal('EventSource', FakeEventSource)
beforeEach(() => {
  FakeEventSource.all = []
  // Par défaut, un serveur sans comptes ni export direct.
  vi.stubGlobal('fetch', async (url: string) => ({
    ok: true, status: 200, json: async () => (url === '/api/me' ? { available: false, user: null } : {}),
  }))
  window.scrollTo = () => {}
  Element.prototype.scrollIntoView = () => {}
})
afterEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  document.body.innerHTML = ''
})
