export type Task = 'early' | 'trend' | 'risk' | 'odd'
export type Run = {
  day: string
  id: number
  mode: string
  target: string | null
  created: string
  version: string
  revision: string
}
export type Stat = {
  days: number
  matched: number
  high: number
  missing: number
  top: number | null
  base: number | null
  lift: number | null
  recent: { day: string; n: number; lift: number }[]
}
export type Result = {
  busy: boolean
  current: Run | null
  status: { message: string; stamp: string } | null
  version: string
  runs: Run[]
  factors: string[]
  report: {
    samples: number
    days: number
    status: string
    auc?: number
    lr?: number
    drivers?: string[]
    positive?: number
    folds: {
      start: string
      end: string
      labelEnd: string
      n: number
      auc: number
      lr: number
      lift: number | null
    }[]
  }
  coverage: { name: string; train: number; current: number }[]
  tracking: Stat | null
  items: {
    name: string
    code: string
    rank: number
    linear: number | null
    ret: number | null
    worst: number | null
    excess: number | null
    effects: { name: string; value: number | null; impact: number }[]
    values: (number | null)[]
  }[]
}
