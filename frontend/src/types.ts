export type Signal = {
  code: string
  name: string
  industry: string
  is_limit_up: number
  is_gt5: number
  was_limit_up: number
  first_seen_at: string | null
  last_seen_at: string | null
  highest_pct_change: number | null
  price: number | null
  pct_change: number | null
  amount: number | null
  turnover_rate: number | null
  amplitude: number | null
}

export type HistoryPoint = {
  trade_date: string
  universe_count: number
  limit_up_count: number
  gainers_5_count: number
  average_pct_change: number | null
  signal_average_pct_change: number | null
  total_amount_billion: number | null
}

export type DragonPick = {
  rank: number
  code: string
  name: string
  industry: string
  price: number
  pct_change: number
  total_score: number
  upside_range: number
  turnover_rate: number
  rationale: string
  factor_breakdown: {
    momentum: number
    acceleration: number
    turnover: number
    amount: number
    position: number
    industry: number
    signal: number
    volatility: number
    upside: number
  }
}

export type DragonPicks = {
  meta: {
    status: 'waiting' | 'ready'
    message?: string
    trade_date?: string
    window?: number
    candidate_count?: number
    model?: string
  }
  summary: string
  items: DragonPick[]
}

export type MicroCapItem = {
  rank: number
  code: string
  name: string
  industry: string
  price: number
  pct_change: number
  turnover_rate: number
  amount_billion: number
  amplitude: number
  total_cap_billion: number | null
  total_score: number
  category: string
}

export type MicroCapInsight = {
  meta: {
    status: 'waiting' | 'ready'
    message?: string
    trade_date?: string
    window?: number
    threshold_billion?: number
    universe_count?: number
  }
  summary: string
  group: {
    stock_count: number
    avg_pct_change: number | null
    limit_up_count: number
    gainer_count: number
    loser_count: number
    avg_turnover: number | null
    total_amount_billion: number | null
    max_pct_change: number | null
    min_pct_change: number | null
    cap_threshold_billion: number | null
  } | null
  items: MicroCapItem[]
}

export type ActiveCapHistoryPoint = {
  trade_date: string
  float_cap_billion: number
  active_cap_billion: number
  active_ratio: number
  active_count: number
}

export type ActiveCapBand = {
  band: string
  range_label: string
  stock_count: number
  active_count: number
  float_cap_billion: number
  active_cap_billion: number
  active_ratio: number
  avg_pct_change: number
  avg_turnover: number
  amount_billion: number
}

export type ActiveCapIndustry = {
  industry: string
  stock_count: number
  active_count: number
  active_cap_billion: number
  active_ratio: number
  avg_pct_change: number
  amount_billion: number
}

export type ActiveCapItem = {
  rank: number
  code: string
  name: string
  industry: string
  band: string
  price: number
  pct_change: number
  turnover_rate: number
  float_cap_billion: number
  active_cap_billion: number
  intensity: number
  surge: number | null
  total_score: number
  category: string
}

export type ActiveCapInsight = {
  meta: {
    status: 'waiting' | 'ready'
    message?: string
    trade_date?: string
    window?: number
    benchmark_turnover?: number
    universe_count?: number
    intraday?: boolean
    captured_at?: string | null
    model?: string
  }
  summary: string
  snapshot: {
    float_cap_billion: number
    active_cap_billion: number
    full_active_cap_billion: number
    active_ratio: number
    active_count: number
    active_amount_billion: number
    avg_turnover: number
    prior_active_cap_billion: number | null
    active_cap_delta_billion: number | null
    active_ratio_delta: number | null
  } | null
  bands: ActiveCapBand[]
  industries: ActiveCapIndustry[]
  history: ActiveCapHistoryPoint[]
  items: ActiveCapItem[]
}

export type PredictionItem = {
  code: string
  name: string
  industry: string
  current_pct_change: number
  win_probability: number
}

export type Predictions = {
  meta: {
    status: 'waiting' | 'ready'
    message?: string
    model?: string
    trained_at?: string | null
  }
  metrics: {
    sample_count: number
    positive_rate: number
    cv_accuracy_mean: number
    cv_auc_mean: number
    folds: number
    baseline: number
    coefficients: Record<string, number>
  } | null
  items: PredictionItem[]
}

export type IndustryMetric = {
  industry: string
  stock_count: number
  limit_up_count: number
  gainer_count: number
  loser_count: number
  avg_pct_change: number | null
  avg_turnover: number | null
  total_amount_billion: number | null
  max_pct_change: number | null
  min_pct_change: number | null
  heat_score: number
}

export type MarketInsight = {
  meta: {
    status: 'waiting' | 'ready'
    message?: string
    trade_date?: string
  }
  industry_thermometer: {
    summary: string
    top: IndustryMetric[]
    bottom: IndustryMetric[]
  } | null
  capital_flow: {
    summary: string
    by_industry: Array<{ industry: string; hits: number; count: number; score: number }>
    top_stocks: Array<{
      code: string
      name: string
      industry: string
      multiple: number
      move: number
      score: number
      main_net: number | null
      tick_net: number | null
    }>
  } | null
  hot_themes: {
    summary: string
    items: IndustryMetric[]
  } | null
  retail_concentration: {
    summary: string
    items: Array<{
      industry: string
      stock_count: number
      gainer_count: number
      limit_up_count: number
      avg_pct_change: number | null
      avg_turnover: number | null
      total_amount_billion: number | null
    }>
  } | null
  main_board_hot_stocks: {
    summary: string
    items: Array<{
      code: string
      name: string
      industry: string
      pct_change: number | null
      turnover_rate: number | null
      amount_billion: number | null
      is_limit_up: number
    }>
  } | null
  capital_preferences: {
    summary: string
    large_cap_avg_pct_change: number | null
    small_cap_avg_pct_change: number | null
    high_turnover_avg_pct_change: number | null
    low_turnover_avg_pct_change: number | null
  } | null
  chip_concentration: {
    summary: string
    note?: string
    items: Array<{
      code: string
      name: string
      industry: string
      pct_change: number | null
      turnover_rate: number | null
      amount_billion: number | null
      amplitude: number | null
    }>
  } | null
  hot_events_proxy: {
    summary: string
    note?: string
    items: IndustryMetric[]
  } | null
}

export type Dashboard = {
  meta: {
    status: 'waiting' | 'ready'
    message?: string
    trade_date?: string
    window_days?: number
    latest_run?: {
      status: string
      completed_at: string | null
      stock_count: number
      signal_count: number
      message: string | null
    } | null
  }
  today: {
    universe_count: number
    limit_up_count: number
    gainers_5_count: number
    gainers_5_ex_limit_up: number
    average_pct_change: number | null
    signal_average_pct_change: number | null
    total_amount_billion: number | null
    captured_at: string | null
    gainers_5_breadth_pct: number
  } | null
  history: HistoryPoint[]
  sectors: Array<{
    industry: string
    limit_up_count: number
    gainers_5_count: number
    average_signal_pct_change: number | null
    signal_amount_billion: number | null
  }>
  signals: Signal[]
  comparison: {
    available: boolean
    message?: string
    lookback_days?: number
    limit_up_average?: number
    gainers_5_average?: number
    limit_up_delta?: number
    gainers_5_delta?: number
    limit_up_z_score?: number
    limit_up_percentile?: number
  }
  recurring: Array<{
    code: string
    name: string
    industry: string
    signal_days: number
    limit_up_days: number
    latest_pct_change: number | null
  }>
  follow_through: {
    available: boolean
    message?: string
    sample_size?: number
    next_day_average_pct_change?: number | null
    next_day_win_rate_pct?: number | null
    limit_up_next_day_average_pct_change?: number | null
    limit_up_next_day_win_rate_pct?: number | null
  }
  insights: string[]
}
