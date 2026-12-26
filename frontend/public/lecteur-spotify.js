// Page à part pour le lecteur officiel de Spotify : son script a besoin d'« eval », que le reste du site interdit.
// Elle garde la même origine que le site : ce script est donc digne de la même confiance que celui de YouTube.
// Elle n'échange avec le site que des ordres simples : ouvrir, lire, mettre en pause.
(() => {
  if (window.parent === window) return
  const tell = (message) => window.parent.postMessage({ from: 'spotify', ...message }, location.origin)
  let api = null
  let controller = null
  let ready = false
  let wanted = null // { id, at } : titre et seconde de départ
  let held = false // pause demandée avant que le lecteur soit prêt

  const open = () => {
    if (!api || !wanted) return
    const uri = `spotify:track:${wanted.id}`
    if (controller) {
      if (!ready) return
      controller.loadUri(uri, false, wanted.at)
      controller.play()
      return
    }
    const first = wanted
    api.createController(document.getElementById('lecteur'), { uri, width: '100%', height: '152' }, (created) => {
      controller = created
      created.addListener('ready', () => {
        if (ready) return
        ready = true
        if (held) return
        if (wanted === first && !wanted.at) created.play()
        else open()
      })
      created.addListener('playback_update', ({ data }) =>
        tell({ type: 'state', id: String(data.playingURI || '').split(':').pop() || wanted.id, paused: !!data.isPaused, position: Number(data.position) || 0, duration: Number(data.duration) || 0 }),
      )
    })
  }

  window.addEventListener('message', ({ source, origin, data }) => {
    if (source !== window.parent || origin !== location.origin || !data) return
    if (data.type === 'open' && /^[A-Za-z0-9]{22}$/.test(data.id)) {
      wanted = { id: data.id, at: Math.max(0, Math.floor(Number(data.at) || 0)) }
      held = false
      open()
    }
    if (data.type === 'play') {
      held = false
      controller?.resume()
    }
    if (data.type === 'pause') {
      held = true
      controller?.pause()
    }
  })

  window.onSpotifyIframeApiReady = (loaded) => {
    api = loaded
    open()
  }
  const script = document.createElement('script')
  script.src = 'https://open.spotify.com/embed/iframe-api/v1'
  script.onerror = () => tell({ type: 'failed' })
  document.head.append(script)
  tell({ type: 'ready' })
})()
