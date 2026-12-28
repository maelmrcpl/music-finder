import { flushPromises } from '@vue/test-utils'
import { expect, test, vi } from 'vitest'
import { youtube } from './youtube'

test('pause demandée avant que YouTube soit prêt : appliquée dès qu’il l’est', async () => {
  const log: string[] = []
  let events!: Record<string, (event?: object) => void>
  class Player {
    constructor(_: HTMLElement, options: { events: typeof events; videoId: string }) {
      events = options.events
      log.push(`créé ${options.videoId}`)
    }
    loadVideoById = ({ videoId }: { videoId: string }) => log.push(`ouvre ${videoId}`)
    pauseVideo = () => log.push('pause')
    playVideo = () => log.push('lecture')
    getCurrentTime = () => 0
    getDuration = () => 0
    destroy = () => log.push('détruit')
  }
  window.YT = { Player } as never
  const listener = { alive: vi.fn(), playing: vi.fn(), progress: vi.fn(), ended: vi.fn(), failed: vi.fn() }
  const driver = await youtube(document.createElement('div'), listener)
  driver.open('aaaaaaaaaaa', 0)
  driver.pause()
  events.onReady()
  await flushPromises()
  expect(log).toEqual(['créé aaaaaaaaaaa', 'pause'])
  driver.open('bbbbbbbbbbb', 0)
  driver.pause()
  driver.play()
  expect(log.at(-1)).toBe('lecture')
  driver.open('bbbbbbbbbbb', 0)
  expect(log.at(-1)).toBe('ouvre bbbbbbbbbbb')
})

test('erreur d’une vidéo remplacée : jamais attribuée à la suivante', async () => {
  const log: string[] = []
  let events!: Record<string, (event?: object) => void>
  class Player {
    constructor(_: HTMLElement, options: { events: typeof events }) {
      events = options.events
    }
    loadVideoById = ({ videoId }: { videoId: string }) => log.push(videoId)
    pauseVideo = () => undefined
    playVideo = () => undefined
    getCurrentTime = () => 0
    getDuration = () => 0
  }
  window.YT = { Player } as never
  vi.resetModules() // le script de YouTube n'est chargé qu'une fois par page
  const { youtube } = await import('./youtube')
  const listener = { alive: vi.fn(), playing: vi.fn(), progress: vi.fn(), ended: vi.fn(), failed: vi.fn() }
  const driver = await youtube(document.createElement('div'), listener)
  driver.open('aaaaaaaaaaa', 0)
  driver.open('bbbbbbbbbbb', 0)
  events.onReady()
  events.onError({ data: 150 }) // celle de A
  expect(listener.failed).not.toHaveBeenCalled()
  expect(log).toEqual(['bbbbbbbbbbb', 'bbbbbbbbbbb'])
  events.onError({ data: 150 }) // B, redemandée, répond pour elle-même
  expect(listener.failed).toHaveBeenCalledWith(true)
})

test('vidéo suivante arrivée en pause, page cachée : relancée, sauf si la pause est voulue', async () => {
  const log: string[] = []
  let events!: Record<string, (event?: object) => void>
  class Player {
    constructor(_: HTMLElement, options: { events: typeof events }) {
      events = options.events
    }
    loadVideoById = ({ videoId }: { videoId: string }) => log.push(videoId)
    pauseVideo = () => log.push('pause')
    playVideo = () => log.push('lecture')
    getCurrentTime = () => 0
    getDuration = () => 0
    destroy = () => undefined
  }
  window.YT = { Player } as never
  vi.resetModules()
  const { youtube } = await import('./youtube')
  const listener = { alive: vi.fn(), playing: vi.fn(), progress: vi.fn(), ended: vi.fn(), failed: vi.fn() }
  const driver = await youtube(document.createElement('div'), listener)
  const says = (...states: number[]) => states.forEach((data) => events.onStateChange({ data }))
  driver.open('aaaaaaaaaaa', 0)
  events.onReady()
  says(-1, 3, 1, 0)
  driver.open('bbbbbbbbbbb', 0)
  says(2) // encore la précédente
  expect(log).toEqual(['bbbbbbbbbbb'])
  listener.playing.mockClear()
  says(-1, 2)
  expect(log).toEqual(['bbbbbbbbbbb', 'lecture'])
  expect(listener.playing).not.toHaveBeenCalled()
  says(1, 2) // jouée, puis mise en pause par la personne
  expect(log).toEqual(['bbbbbbbbbbb', 'lecture'])
  expect(listener.playing).toHaveBeenLastCalledWith(false)

  // Refusée tant que la page est cachée : elle part au retour, une seule fois.
  const shown = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
  driver.open('ccccccccccc', 0)
  says(-1)
  shown.mockReturnValue('visible')
  document.dispatchEvent(new Event('visibilitychange'))
  expect(log.slice(-2)).toEqual(['ccccccccccc', 'lecture'])
  says(1, 2)
  document.dispatchEvent(new Event('visibilitychange'))
  expect(log.at(-2), 'une pause voulue reste').toBe('ccccccccccc')
  driver.destroy()
  shown.mockRestore()
})
