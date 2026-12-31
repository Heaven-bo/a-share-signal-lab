import type { Stock } from './symbols'

const key = 'radar-recent'
export function recent(): Stock[] {
  try {
    const data: unknown = JSON.parse(localStorage.getItem(key) || '[]')
    if (Array.isArray(data))
      return data
        .filter(
          (x) => x && typeof x.name === 'string' && typeof x.code === 'string' && /^\d{6}$/.test(x.code),
        )
        .slice(0, 6)
  } catch {}
  return []
}
export function remember(code: string, stock?: Stock) {
  if (!/^\d{6}$/.test(code)) return
  const list = recent()
  const row = stock ?? list.find((s) => s.code === code) ?? { code, name: '', industry: null }
  try {
    localStorage.setItem(key, JSON.stringify([row, ...list.filter((s) => s.code !== code)].slice(0, 6)))
  } catch {}
}
export function clearRecent() {
  try {
    localStorage.removeItem(key)
  } catch {}
}
