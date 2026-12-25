/** Lecture et écriture locales tolérantes : navigation privée, quota ou données abîmées. */
export function load<T>(key: string, check: (value: unknown) => value is T, fallback: T): T {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(`music-finder:${key}`) ?? 'null')
    return check(value) ? value : fallback
  } catch {
    return fallback
  }
}

export function save(key: string, value: unknown): void {
  try {
    localStorage.setItem(`music-finder:${key}`, JSON.stringify(value))
  } catch {
    // Stockage plein ou interdit : l'application marche, sans mémoire entre deux visites.
  }
}
