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
