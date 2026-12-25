export type Stock = { code: string; name: string; industry: string | null }
export const normalize = (s: string) => s.normalize('NFKC').toUpperCase().replace(/\s/g, '')
export function candidates(list: Stock[], value: string) {
  const q = normalize(value)
  if (!q) return []
  const rank = (s: Stock) =>
    s.code === q || normalize(s.name) === q ? 0 : normalize(s.name).startsWith(q) ? 1 : 2
  return list
    .filter((s) => s.code.startsWith(q) || normalize(s.name).includes(q))
    .sort((a, b) => rank(a) - rank(b))
    .slice(0, 10)
}
