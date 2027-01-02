import { expect, test, vi } from 'vitest'
import { spotify } from './spotify'

const listening = () => ({ alive: vi.fn(), playing: vi.fn(), progress: vi.fn(), ended: vi.fn(), failed: vi.fn() })

/** Ce que le lecteur de Spotify envoie vraiment, relevé dans le navigateur à la fin d'un extrait. */
test('fin de titre : annoncée une fois, et rien ne joue plus ensuite', async () => {
  const host = document.body.appendChild(document.createElement('div'))
  const listener = listening()
  const driver = await spotify(host, listener)
  const source = host.querySelector('iframe')!.contentWindow
  const say = (position: number) =>
    window.dispatchEvent(Object.assign(new Event('message'), { source, origin: location.origin, data: { from: 'spotify', type: 'state', id: 'a', paused: false, position, duration: 29713 } }))
  driver.open('a', 0)
  for (const position of [0, 1002, 28698]) say(position)
  expect(listener.playing).toHaveBeenLastCalledWith(true)
  listener.playing.mockClear()
  for (const position of [29713, 29713]) say(position)
  expect(listener.ended).toHaveBeenCalledTimes(1)
  expect(listener.playing).not.toHaveBeenCalled()
  say(0) // relancé : il joue de nouveau
  expect(listener.playing).toHaveBeenLastCalledWith(true)
  driver.destroy()
})

test('reprise à 1 min 30 d’un titre dont Spotify ne donne qu’un extrait : il repart du début', async () => {
  const host = document.body.appendChild(document.createElement('div'))
  const listener = listening()
  const driver = await spotify(host, listener)
  const sent: unknown[] = []
  const source = { postMessage: (message: unknown) => void sent.push(message) }
  Object.defineProperty(host.querySelector('iframe')!, 'contentWindow', { value: source })
  const receive = (data: object) => window.dispatchEvent(Object.assign(new Event('message'), { source, origin: location.origin, data: { from: 'spotify', ...data } }))
  driver.open('a', 90)
  receive({ type: 'ready' })
  receive({ type: 'state', id: 'a', paused: false, position: 26334, duration: 26334 })
  expect(sent).toEqual([{ type: 'open', id: 'a', at: 90 }, { type: 'open', id: 'a', at: 0 }])
  expect(listener.ended).not.toHaveBeenCalled()
  expect(listener.progress).not.toHaveBeenCalled()
  driver.destroy()
})
