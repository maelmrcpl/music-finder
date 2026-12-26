/** Ce que le site commande à un lecteur officiel, quel que soit le service. */
export interface Driver {
  /** Joue un titre à partir de `at` secondes. Annule une pause demandée avant. */
  open(id: string, at: number): void
  play(): void
  pause(): void
  destroy(): void
}

/** Ce qu'un lecteur officiel nous apprend. */
export interface Listener {
  /** Le lecteur répond, sans jouer encore. */
  alive(): void
  playing(on: boolean): void
  progress(time: number, duration: number): void
  ended(): void
  /** `refused` : ce titre-là est interdit de lecture ici, pour de bon. Sinon, un nouvel essai peut marcher. */
  failed(refused: boolean): void
}

/** Refuse d'attendre un service muet : `work` échoue au bout de `seconds`. */
export const within = <T>(work: Promise<T>, seconds: number) =>
  new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('Le service ne répond pas')), seconds * 1000)
    work.then(resolve, reject).finally(() => clearTimeout(timer))
  })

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
