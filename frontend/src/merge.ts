/**
 * Réunit la liste de cet appareil et celle du compte, à partir de leur dernier état commun.
 * Un titre ajouté d'un côté est gardé, un titre retiré d'un côté disparaît des deux.
 */
export function merge<T extends { id: number }>(common: number[], mine: T[], theirs: T[]): T[] {
  const known = new Set(common)
  const here = new Set(mine.map((t) => t.id))
  const there = new Set(theirs.map((t) => t.id))
  return [
    ...theirs.filter((t) => here.has(t.id) || !known.has(t.id)),
    ...mine.filter((t) => !there.has(t.id) && !known.has(t.id)),
  ]
}
