export type Hit = {
  first: boolean
  returns: Record<number, number>
  day: string
  m: number
  code: string
  name: string
  industry: string
  move: number
  score: number
  multiple: number
  n: number
  net: number | null
  price: number
}
export type Sector = {
  industry: string
  first: number
  m: number
  score: number
  hits: number
  eligible: number
  net: number | null
  covered: number
}
export type Result = {
  mood: null | {
    day: string
    m: number
    score: number
    breadth: number
    strong: number
    total: number
    eligible: string
    source: string
  }
  events: Hit[]
  sectors: Sector[]
  archive_days: number
  calendar: string
  hook: boolean
  active: boolean
  trend: { m: number; score: number }[]
  profile: { day: string; n: number; peak: number; low: number; high: number }[]
  watch: { code: string; name: string; pct_change: number | null; last: number | null; state: string }[]
  history: { state: string; n: number; years: number; records: number }[]
  outcomes: { h: number; n: number; mean: number; win: number }[]
}
