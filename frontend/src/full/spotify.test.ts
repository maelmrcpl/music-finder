import { expect, test, vi } from 'vitest'
import { spotify } from './spotify'

/** Ce que le lecteur de Spotify envoie vraiment, relevé dans le navigateur à la fin d'un extrait. */
test('fin de titre : annoncée une fois, et rien ne joue plus ensuite', async () => {
  const host = document.body.appendChild(document.createElement('div'))
  const listener = { alive: vi.fn(), playing: vi.fn(), progress: vi.fn(), ended: vi.fn(), failed: vi.fn() }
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
