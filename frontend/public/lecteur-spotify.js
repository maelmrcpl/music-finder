// Page à part pour le lecteur officiel de Spotify : son script a besoin d'« eval », que le reste du site interdit.
// Elle garde la même origine que le site : ce script est donc digne de la même confiance que celui de YouTube.
// Elle n'échange avec le site que des ordres simples : ouvrir, lire, mettre en pause.
(() => {
  if (window.parent === window) return
  const tell = (message) => window.parent.postMessage({ from: 'spotify', ...message }, location.origin)
  let api = null
  let controller = null
  let ready = false
  let loaded = null // demande déjà donnée au lecteur
  let wanted = null // { id, at } : titre et seconde de départ
  let held = false // pause demandée avant que le lecteur soit prêt

  // Spotify refuse parfois de jouer juste après s'être dit prêt : on insiste, sauf s'il a démarré ou qu'on a mis en pause.
  let insisting
  const play = (left = 6) => {
    clearTimeout(insisting)
    if (held || !left) return
    controller.play()
    insisting = setTimeout(play, 1500, left - 1)
  }

  // Spotify demande un chargement « lazy » : onglet caché ou fenêtre réduite, le titre suivant ne partirait jamais.
  new MutationObserver(() => {
    for (const frame of document.querySelectorAll('iframe[loading="lazy"]')) frame.loading = 'eager'
  }).observe(document.documentElement, { childList: true, subtree: true })

  const open = () => {
    if (!api || !wanted) return
    const uri = `spotify:track:${wanted.id}`
    if (controller) {
      if (!ready) return
      loaded = wanted
      controller.loadUri(uri, false, wanted.at)
      play()
      return
    }
    const first = (loaded = wanted)
    api.createController(document.getElementById('lecteur'), { uri, width: '100%', height: '152' }, (created) => {
      controller = created
      created.addListener('ready', () => {
        if (ready) return
        ready = true
        tell({ type: 'loaded' })
        if (held) return
        if (wanted === first && !wanted.at) play()
        else open()
      })
      created.addListener('playback_update', ({ data }) => {
        if (!data.isPaused && data.duration > 0) clearTimeout(insisting)
        tell({ type: 'state', id: String(data.playingURI || '').split(':').pop() || wanted.id, paused: !!data.isPaused, position: Number(data.position) || 0, duration: Number(data.duration) || 0 })
      })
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
      if (loaded === wanted) controller?.resume()
      else open()
    }
    if (data.type === 'pause') {
      held = true
      clearTimeout(insisting)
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
