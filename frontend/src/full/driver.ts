/** Ce que le site commande à un lecteur officiel, quel que soit le service. */
export interface Driver {
  open(id: string, at: number): void
  play(): void
  pause(): void
  destroy(): void
}

/** Ce qu'un lecteur officiel nous apprend. */
export interface Listener {
  playing(on: boolean): void
  progress(time: number, duration: number): void
  ended(): void
  failed(): void
}

/** Charge le script d'un service. Appelé seulement après l'accord de l'utilisateur. */
export const loadScript = (src: string) =>
  new Promise<void>((resolve, reject) => {
    const script = Object.assign(document.createElement('script'), { src, async: true })
    script.onload = () => resolve()
    script.onerror = () => {
      script.remove()
      reject(new Error(`Script indisponible : ${src}`))
    }
    document.head.append(script)
  })
