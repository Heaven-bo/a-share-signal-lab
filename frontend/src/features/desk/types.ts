export type Cell = { score: number; hits: number; net: number | null; m: number; covered: number }
export type Heat = { day: string; sampled: number[]; items: { name: string; cells: (Cell | null)[] }[] }
export type Stock = {
  code: string
  name: string
  industry: string
  price: number
  pct: number | null
  turnover: number | null
  streak: number
  known: boolean
  broken: boolean
  quiet: boolean
  hits: number
  peak: number | null
  position: number | null
}
export type Screen = {
  captured_at: string | null
  day: string | null
  previous: string
  items: Stock[]
  eligible: number
  promotion: number | null
}
export type Candle = {
  day: string
  open: number
  close: number
  high: number
  low: number
  volume: number
  hits: number
  peak: number | null
}
export type Account = {
  cash: number
  total: number
  items: {
    code: string
    name: string
    price: number
    qty: number
    available: number
    pnl: number
    day: string
  }[]
  orders: {
    id: number
    stamp: string
    code: string
    side: string
    qty: number
    state: string
    price: number | null
    fee: number | null
    profit: number | null
  }[]
}
export type Health = {
  day: string
  stamp: string | null
  total: number
  missing: number
  unknown: number
  baseline: number
  size: number
  age: number
  calendar: string
  slots: number
  gaps: number[]
  stale: boolean
  runs: { status: string; started_at: string; source: string; stock_count: number }[]
}
