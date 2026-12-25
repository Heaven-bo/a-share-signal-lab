export type Day = {
  day: string
  m: number
  score: number
  delta: number | null
  phase: string
  breadth: number
  total: number
}
export type Stock = {
  name: string
  code: string
  industry: string
  score: number
  first: number
  last: number
  periods: number[]
  times: number
  peak: number
  following: number
  parts: number[]
}
export type Replay = {
  curve: { day: string; equity: number; ret: number; benchmark: number }[]
  trades: {
    day: string
    signal: string
    side: string
    qty: number
    price: number
    fee: number
    pnl: number | null
  }[]
  rounds: number
  skipped: number
  win: number | null
  holding: number
  drawdown: number
}
