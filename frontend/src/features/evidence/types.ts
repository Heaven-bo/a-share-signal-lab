export type Hit = {
  name: string
  code: string
  industry: string
  m: number
  last: number
  price: number
  up: boolean
  move: number
  multiple: number
  n: number
  net: number | null
  pos: number | null
  pct: number | null
  current: number | null
  watch: boolean
  active: boolean
  high: boolean
  hits: number
}
export type Briefing = {
  day: string | null
  m: number
  source: string
  total: number
  eligible: number
  breadth: number
  delta: number | null
  regime: string
  counts: number[]
  unknown: number
  low: Hit[]
  early: Hit[]
  risk: Hit[]
  covered: number
  comparable: number
  sectors: { industry: string; up: number; down: number }[]
  flow: { industry: string; net: number; covered: number; total: number; positive: number }[]
}
export type Stats = {
  n: number
  days: number
  mean: number | null
  prior: number | null
  recent: number | null
}
export type StudyData = {
  sampleDays: number
  noCalendar: number
  benchmark: string | null
  results: {
    h: number
    pending: number
    limit: number
    missing: number
    raw: Stats
    positive: Stats
    adverse: Stats
    index: Stats
    sector: Stats
  }[]
  examples: {
    day: string
    m: number
    code: string
    name: string
    entry: string
    target: string
    open: number
    close: number
    ret: number
  }[]
}
export type Profile = {
  days: number
  records: {
    day: string
    m: number
    industry: string
    multiple: number
    before: number
    same: number
    after: number
  }[]
}
