import Desk from './Desk'
import { Backtest, Cycle, Navigation, System, usePage } from './Terminal'
import Research from "./Research"
import { useCallback, useEffect, useMemo, useState } from 'react'
import { axisText, chartTooltip, EChart, legendText, splitLine, tipCard } from './echart'
import type { ActiveCapHistoryPoint, ActiveCapInsight, Dashboard, DragonPicks, DragonPick, HistoryPoint, MarketInsight, MicroCapInsight, Predictions, PredictionItem, Signal } from './types'

const capText = (value: number | null | undefined, digits = 2) => {
  if (value == null) return '—'
  const abs = Math.abs(value)
  if (abs >= 10000) return `${(value / 10000).toFixed(digits)} 万亿`
  return `${value.toLocaleString('zh-CN', { maximumFractionDigits: abs >= 100 ? 0 : 1 })} 亿`
}

const money = (value: number | null | undefined) =>
  value == null ? '—' : `${value.toLocaleString('zh-CN', { maximumFractionDigits: 1 })} 亿`

const num = (value: number | null | undefined, digits = 1) =>
  value == null ? '—' : value.toLocaleString('zh-CN', { maximumFractionDigits: digits })

const percent = (value: number | null | undefined, digits = 2) =>
  value == null ? '—' : `${value > 0 ? '+' : ''}${value.toFixed(digits)}%`

const formatTime = (iso: string | null | undefined) => {
  if (!iso) return '等待采集'
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', hour: '2-digit', minute: '2-digit', second: '2-digit',
  }).format(new Date(iso))
}

function SignalChart({ history }: { history: HistoryPoint[] }) {
  const option = useMemo(() => ({
    backgroundColor: 'transparent',
    legend: { top: 0, right: 0, textStyle: legendText, itemWidth: 12, itemHeight: 8 },
    grid: { left: 40, right: 16, top: 32, bottom: 28 },
    tooltip: chartTooltip((index) => {
      const point = history[index]
      if (!point) return ''
      return tipCard(point.trade_date, [
        ['涨停家数', String(point.limit_up_count)],
        ['涨超 5%', String(point.gainers_5_count)],
        ['平均涨跌', percent(point.average_pct_change)],
        ['主板成交额', point.total_amount_billion == null ? '—' : `${point.total_amount_billion.toFixed(0)} 亿`],
        ['样本数', String(point.universe_count)],
      ])
    }),
    xAxis: {
      type: 'category',
      data: history.map((point) => point.trade_date.slice(5)),
      axisLabel: axisText,
      axisLine: { lineStyle: { color: 'rgba(151,177,218,0.25)' } },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      axisLabel: axisText,
      splitLine,
    },
    series: [
      {
        name: '涨停家数',
        type: 'line',
        data: history.map((point) => point.limit_up_count),
        smooth: false,
        showSymbol: true,
        symbolSize: 6,
        itemStyle: { color: '#74bcff' },
        lineStyle: { width: 2, color: '#74bcff' },
      },
      {
        name: '涨超 5%',
        type: 'line',
        data: history.map((point) => point.gainers_5_count),
        smooth: false,
        showSymbol: true,
        symbolSize: 6,
        itemStyle: { color: '#ffc45e' },
        lineStyle: { width: 2, color: '#ffc45e' },
      },
    ],
  }), [history])
  if (!history.length) return null
  return (
    <div className="chart-wrap">
      <EChart option={option} height={210} label="近期强势信号趋势图" />
    </div>
  )
}

function SignalTable({ signals, filter, setFilter }: {
  signals: Signal[]
  filter: 'all' | 'limit' | 'strong'
  setFilter: (value: 'all' | 'limit' | 'strong') => void
}) {
  const filtered = signals.filter((item) => filter === 'all' || (filter === 'limit' ? item.is_limit_up : item.is_gt5))
  return (
    <section className="panel table-panel">
      <div className="panel-heading table-heading">
        <div><p className="eyebrow">当日触发记录</p><h2>强势信号股票</h2></div>
        <div className="segmented" role="tablist">
          <button className={filter === 'all' ? 'active' : ''} onClick={() => setFilter('all')}>全部</button>
          <button className={filter === 'limit' ? 'active' : ''} onClick={() => setFilter('limit')}>涨停</button>
          <button className={filter === 'strong' ? 'active' : ''} onClick={() => setFilter('strong')}>涨超 5%</button>
        </div>
      </div>
      <div className="table-scroll">
        <table>
          <thead><tr><th>股票</th><th>所属行业</th><th>信号</th><th>现价</th><th>涨幅</th><th>成交额</th><th>换手率</th><th>首次发现</th></tr></thead>
          <tbody>
            {filtered.map((item) => <tr key={item.code}>
              <td><strong>{item.name}</strong><small>{item.code}</small></td>
              <td>{item.industry}</td>
              <td>{item.is_limit_up ? <span className="badge limit">涨停</span> : <span className="badge strong">强势</span>}</td>
              <td>{num(item.price, 2)}</td>
              <td className="rise">{percent(item.pct_change)}</td>
              <td>{money(item.amount == null ? null : item.amount / 100000000)}</td>
              <td>{percent(item.turnover_rate)}</td>
              <td>{formatTime(item.first_seen_at)}</td>
            </tr>)}
            {!filtered.length && <tr><td colSpan={8} className="empty-cell">暂无匹配信号</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function DragonPicksPanel({ data, loading }: { data: DragonPicks | null; loading: boolean }) {
  const items = data?.items ?? []
  const maxScore = Math.max(1, ...items.map((i) => i.total_score))
  const maxUpside = Math.max(1, ...items.map((i) => i.upside_range))
  const factorNames: Array<[keyof DragonPick['factor_breakdown'], string]> = [
    ['momentum', '动量'],
    ['acceleration', '加速'],
    ['turnover', '换手'],
    ['amount', '金额'],
    ['position', '突破'],
    ['industry', '行业'],
    ['signal', '信号'],
    ['volatility', '波动'],
    ['upside', '空间'],
  ]
  return (
    <section className="panel table-panel dragon-picks-panel">
      <div className="panel-heading table-heading">
        <div>
          <p className="eyebrow">多因子动量突破</p>
          <h2>龙头掘金</h2>
        </div>
        {loading && <span className="muted">选股中…</span>}
      </div>
      <p className="hint dragon-picks-hint">{data?.summary ?? '从主板全样本中综合动量、加速、量能、行业东风、突破位置与向上空间，选出上涨概率与空间双高的前 10 只标的。'}</p>
      {loading && <div className="loading">正在执行多因子选股模型…</div>}
      {data?.meta.status === 'waiting' && <p className="hint">{data.meta.message}</p>}
      {data?.meta.status === 'ready' && items.length === 0 && !loading && <p className="hint">当前暂无满足评分条件的标的。</p>}
      {data?.meta.status === 'ready' && items.length > 0 && (
        <div className="table-scroll">
          <table>
            <thead><tr><th>排名</th><th>股票</th><th>行业</th><th>现价</th><th>涨幅</th><th>综合评分</th><th>向上空间</th><th>选中理由</th><th>因子拆解</th></tr></thead>
            <tbody>
              {items.map((item) => <tr key={item.code}>
                <td><span className="rank">{item.rank}</span></td>
                <td><strong>{item.name}</strong><small>{item.code}</small></td>
                <td>{item.industry}</td>
                <td>{num(item.price, 2)}</td>
                <td className={item.pct_change >= 0 ? 'rise' : 'fall'}>{percent(item.pct_change)}</td>
                <td>
                  <div className="score-bar"><i style={{ width: `${(item.total_score / maxScore) * 100}%` }} /></div>
                  <strong>{item.total_score}</strong>
                </td>
                <td>
                  <div className="upside-bar"><i style={{ width: `${(item.upside_range / maxUpside) * 100}%` }} /></div>
                  <strong>{item.upside_range}%</strong>
                </td>
                <td className="rationale">{item.rationale}</td>
                <td className="factor-cell">
                  <div className="factor-grid">
                    {factorNames.map(([key, label]) => (
                      <div key={key} className="factor" title={label}>
                        <span>{label}</span>
                        <MiniBar value={item.factor_breakdown[key]} max={100} width={40} color="#f59e0b" />
                      </div>
                    ))}
                  </div>
                </td>
              </tr>)}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function MicroCapPanel({ data, loading }: { data: MicroCapInsight | null; loading: boolean }) {
  const items = data?.items ?? []
  const group = data?.group
  const maxScore = Math.max(1, ...items.map((i) => i.total_score))
  const categories = Array.from(new Set(items.map((i) => i.category)))
  return (
    <section className="panel table-panel micro-cap-panel">
      <div className="panel-heading table-heading">
        <div>
          <p className="eyebrow">小市值监控</p>
          <h2>微盘股动态</h2>
        </div>
        {loading && <span className="muted">筛选中…</span>}
      </div>
      <p className="hint micro-cap-hint">{data?.summary ?? '跟踪总市值偏小的主板标的，从动量、换手、量能异动与波动维度中选出典型微盘股。'}</p>
      {loading && <div className="loading">正在计算微盘股动态…</div>}
      {data?.meta.status === 'waiting' && <p className="hint">{data.meta.message}</p>}
      {group && data?.meta.status === 'ready' && (
        <div className="micro-cap-group">
          <div><span>微盘股数量</span><strong>{group.stock_count}</strong></div>
          <div><span>平均涨幅</span><strong className={group.avg_pct_change && group.avg_pct_change >= 0 ? 'rise' : 'fall'}>{percent(group.avg_pct_change)}</strong></div>
          <div><span>涨停</span><strong>{group.limit_up_count}</strong></div>
          <div><span>涨超 5%</span><strong>{group.gainer_count}</strong></div>
          <div><span>跌超 5%</span><strong>{group.loser_count}</strong></div>
          <div><span>平均换手</span><strong>{percent(group.avg_turnover)}</strong></div>
          <div><span>合计成交额</span><strong>{num(group.total_amount_billion, 2)} 亿</strong></div>
        </div>
      )}
      {data?.meta.status === 'ready' && items.length === 0 && !loading && <p className="hint">当前未识别出微盘股典型标的。</p>}
      {data?.meta.status === 'ready' && items.length > 0 && (
        <div className="table-scroll">
          <div className="micro-cap-categories">
            {categories.map((cat) => (
              <span className="category-tag" key={cat}>{cat}</span>
            ))}
          </div>
          <table>
            <thead><tr><th>排名</th><th>股票</th><th>行业</th><th>现价</th><th>涨幅</th><th>市值</th><th>换手</th><th>类别</th><th>评分</th></tr></thead>
            <tbody>
              {items.map((item) => <tr key={item.code}>
                <td><span className="rank">{item.rank}</span></td>
                <td><strong>{item.name}</strong><small>{item.code}</small></td>
                <td>{item.industry}</td>
                <td>{num(item.price, 2)}</td>
                <td className={item.pct_change >= 0 ? 'rise' : 'fall'}>{percent(item.pct_change)}</td>
                <td>{item.total_cap_billion !== null ? `${item.total_cap_billion.toFixed(2)} 亿` : '—'}</td>
                <td>{percent(item.turnover_rate)}</td>
                <td><span className="category-badge">{item.category}</span></td>
                <td>
                  <div className="score-bar"><i style={{ width: `${(item.total_score / maxScore) * 100}%` }} /></div>
                  <strong>{item.total_score}</strong>
                </td>
              </tr>)}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function ActiveCapChart({ history, intraday }: { history: ActiveCapHistoryPoint[]; intraday?: boolean }) {
  const option = useMemo(() => ({
    backgroundColor: 'transparent',
    legend: { top: 0, left: 0, textStyle: legendText, itemWidth: 14, itemHeight: 8 },
    grid: { left: 58, right: 16, top: 34, bottom: 28 },
    tooltip: chartTooltip((index) => {
      const point = history[index]
      if (!point) return ''
      const previous = index > 0 ? history[index - 1] : null
      const delta = previous ? point.active_cap_billion - previous.active_cap_billion : null
      const ratioDelta = previous ? point.active_ratio - previous.active_ratio : null
      const session = intraday && index === history.length - 1 ? ' · 盘中' : ''
      return tipCard(point.trade_date.slice(5) + session, [
        ['活跃市值', capText(point.active_cap_billion)],
        ['占流通市值', `${point.active_ratio.toFixed(1)}%`],
        ['流通市值', capText(point.float_cap_billion)],
        ['完全活跃', `${point.active_count} 家`],
        ['较上一日', delta == null ? '—' : capText(delta, 1)],
        ['占比变化', ratioDelta == null ? '—' : `${ratioDelta > 0 ? '+' : ''}${ratioDelta.toFixed(2)}`],
      ])
    }),
    xAxis: {
      type: 'category',
      data: history.map((point) => point.trade_date.slice(5)),
      axisLabel: axisText,
      axisLine: { lineStyle: { color: 'rgba(151,177,218,0.25)' } },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      axisLabel: { ...axisText, formatter: (value: number) => capText(value, 1) },
      splitLine,
    },
    series: [
      {
        name: '活跃市值',
        type: 'line',
        data: history.map((point) => point.active_cap_billion),
        smooth: false,
        showSymbol: true,
        symbolSize: 7,
        itemStyle: { color: '#ffc45e' },
        lineStyle: { width: 2, color: '#ffc45e' },
        areaStyle: { color: 'rgba(255, 196, 94, 0.18)' },
      },
    ],
  }), [history, intraday])
  if (!history.length) return null
  return <EChart option={option} height={250} label="活跃市值趋势" />
}

function ActiveCapPanel({ data, loading }: { data: ActiveCapInsight | null; loading: boolean }) {
  const items = data?.items ?? []
  const snapshot = data?.snapshot
  const history = data?.history ?? []
  const bands = data?.bands ?? []
  const industries = data?.industries ?? []
  const maxScore = Math.max(1, ...items.map((item) => item.total_score))
  const maxBand = Math.max(1, ...bands.map((band) => band.active_cap_billion))
  return (
    <section className="panel table-panel active-cap-panel">
      <div className="panel-heading table-heading">
        <div>
          <p className="eyebrow">资金参与度</p>
          <h2>活跃市值</h2>
        </div>
        {loading && <span className="muted">计算中…</span>}
      </div>
      <p className="hint active-cap-hint">{data?.summary ?? '用流通市值乘以换手强度，衡量有多少流通盘真正在交易，并标出活钱所在的市值带与典型标的。'}</p>
      {loading && <div className="loading">正在计算活跃市值…</div>}
      {data?.meta.status === 'waiting' && <p className="hint">{data.meta.message}</p>}
      {snapshot && data?.meta.status === 'ready' && (
        <>
          <div className="micro-cap-group">
            <div><span>活跃市值</span><strong>{capText(snapshot.active_cap_billion)}</strong></div>
            <div><span>占流通市值</span><strong>{snapshot.active_ratio.toFixed(1)}%</strong></div>
            <div><span>完全活跃</span><strong>{snapshot.active_count} 家</strong></div>
            <div>
              <span>{data.meta.intraday ? '交易状态' : '较上一日'}</span>
              <strong className={!data.meta.intraday && (snapshot.active_cap_delta_billion ?? 0) < 0 ? 'fall' : 'rise'}>
                {data.meta.intraday ? '盘中累计' : snapshot.active_cap_delta_billion == null ? '—' : capText(snapshot.active_cap_delta_billion)}
              </strong>
            </div>
            <div><span>完全活跃成交</span><strong>{capText(snapshot.active_amount_billion, 1)}</strong></div>
            <div><span>流通市值</span><strong>{capText(snapshot.float_cap_billion)}</strong></div>
          </div>
          <div className="active-cap-layout">
            <article>
              <h3>近期活跃市值</h3>
              <ActiveCapChart history={history} intraday={data.meta.intraday} />
              {data.meta.intraday && <p className="note">末端是今天盘中，换手还没走完，所以会低于前面的完整交易日。</p>}
            </article>
            <article>
              <h3>市值带</h3>
              <div className="bar-chart">
                {bands.map((band) => (
                  <div className="bar-row" key={band.band}>
                    <span className="bar-label">{band.band} {band.range_label}</span>
                    <MiniBar value={band.active_cap_billion} max={maxBand} width={88} color="#f0b429" />
                    <span className="bar-value">{capText(band.active_cap_billion, 1)}</span>
                  </div>
                ))}
              </div>
              <p className="note">每条为该市值带的活跃市值。完全活跃家数：{bands.map((band) => `${band.band} ${band.active_count}`).join(' · ')}</p>
            </article>
          </div>
          <div className="active-cap-industries">
            <h3>活跃市值行业</h3>
            <div className="table-scroll small">
              <table>
                <thead><tr><th>行业</th><th>活跃市值</th><th>活跃占比</th><th>完全活跃</th><th>平均涨幅</th></tr></thead>
                <tbody>
                  {industries.map((item) => <tr key={item.industry}>
                    <td>{item.industry}</td>
                    <td>{capText(item.active_cap_billion, 1)}</td>
                    <td>{item.active_ratio.toFixed(1)}%</td>
                    <td>{item.active_count}</td>
                    <td className={item.avg_pct_change >= 0 ? 'rise' : 'fall'}>{percent(item.avg_pct_change)}</td>
                  </tr>)}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
      {data?.meta.status === 'ready' && items.length === 0 && !loading && <p className="hint">当前没有足够活跃的标的。</p>}
      {data?.meta.status === 'ready' && items.length > 0 && (
        <div className="table-scroll active-cap-picks">
          <table>
            <thead><tr><th>排名</th><th>股票</th><th>市值带</th><th>涨幅</th><th>换手</th><th>流通市值</th><th>活跃市值</th><th>跃升</th><th>类别</th><th>评分</th></tr></thead>
            <tbody>
              {items.map((item) => <tr key={item.code}>
                <td><span className="rank">{item.rank}</span></td>
                <td><strong>{item.name}</strong><small>{item.code}</small></td>
                <td>{item.band}</td>
                <td className={item.pct_change >= 0 ? 'rise' : 'fall'}>{percent(item.pct_change)}</td>
                <td>{item.turnover_rate.toFixed(2)}%</td>
                <td>{capText(item.float_cap_billion, 1)}</td>
                <td>{capText(item.active_cap_billion, 1)}</td>
                <td>{item.surge == null ? '—' : `${item.surge.toFixed(1)}×`}</td>
                <td><span className="category-badge">{item.category}</span></td>
                <td>
                  <div className="score-bar"><i style={{ width: `${(item.total_score / maxScore) * 100}%` }} /></div>
                  <strong>{item.total_score}</strong>
                </td>
              </tr>)}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function PredictionsPanel({ data, loading }: { data: Predictions | null; loading: boolean }) {
  const items = data?.items ?? []
  return (
    <section className="panel table-panel predictions-panel">
      <div className="panel-heading table-heading">
        <div>
          <p className="eyebrow">经典量化模型</p>
          <h2>次日上涨概率预测</h2>
        </div>
        <span className="muted">{data?.meta.model === 'logistic_regression_l2' ? 'L2 Logistic Regression' : '—'}</span>
      </div>
      {loading && <div className="loading">正在训练模型并预测…</div>}
      {data?.meta.status === 'waiting' && <p className="hint">{data.meta.message}</p>}
      {data?.meta.status === 'ready' && data.metrics && (
        <div className="metrics-row">
          <div><span>样本数</span><strong>{data.metrics.sample_count}</strong></div>
          <div><span>历史上涨率</span><strong>{data.metrics.positive_rate}%</strong></div>
          <div><span>CV 准确率</span><strong>{data.metrics.cv_accuracy_mean}</strong></div>
          <div><span>CV AUC</span><strong>{data.metrics.cv_auc_mean}</strong></div>
        </div>
      )}
      {data?.meta.status === 'ready' && items.length === 0 && !loading && <p className="hint">当前无强势信号股票可用于预测。</p>}
      {data?.meta.status === 'ready' && items.length > 0 && (
        <div className="table-scroll">
          <table>
            <thead><tr><th>股票</th><th>行业</th><th>当前涨幅</th><th>预测上涨概率</th></tr></thead>
            <tbody>
              {items.map((item) => <tr key={item.code}>
                <td><strong>{item.name}</strong><small>{item.code}</small></td>
                <td>{item.industry}</td>
                <td className={item.current_pct_change >= 0 ? 'rise' : 'fall'}>{percent(item.current_pct_change)}</td>
                <td><div className="prob-bar"><i style={{ width: `${item.win_probability}%` }} /></div><strong>{item.win_probability}%</strong></td>
              </tr>)}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

function MiniBar({ value, max, width = 80, color = 'var(--accent)' }: { value: number; max: number; width?: number; color?: string }) {
  const pct = max > 0 ? Math.max(0, Math.min(100, (value / max) * 100)) : 0
  return (
    <svg width={width} height={8} role="img" aria-label="条形图">
      <rect x="0" y="0" width={width} height="8" rx="4" fill="var(--surface-3)" />
      <rect x="0" y="0" width={(width * pct) / 100} height="8" rx="4" fill={color} />
    </svg>
  )
}

function Pulse({ flow, loading }: { flow?: MarketInsight['capital_flow']; loading: boolean }) {
  const wan = (v: number | null) => v == null ? '—' : num(v / 10000, 2)
  return <section className="panel pulse">
    <div className="panel-heading"><div><p className="eyebrow">盘中监控 / 沪深主板</p>
      <h2>一分钟日内基准与逐笔差额</h2></div><span className="muted">{loading ? '更新中…' : '北京时间'}</span></div>
    <p className="hint">{flow?.summary ?? (loading ? '正在加载…' : '暂无可用分钟分析')}</p>
    <div className="pulse-sectors">{flow?.by_industry.map(i =>
      <div key={i.industry}><strong>{i.industry}</strong> {i.hits}/{i.count} 家异动 · {num(i.score,2)} 分</div>
    )}</div>
    {!!flow?.top_stocks.length && <div className="table-scroll"><table>
      <thead><tr><th>股票</th><th>行业</th><th>成交速度</th><th>涨跌幅变化</th><th>异动分</th>
      <th>东财主力净额变化（万）</th><th>上分钟主动买卖差（万）</th></tr></thead>
      <tbody>{flow.top_stocks.map(x => <tr key={x.code}>
        <td><strong>{x.name}</strong><small>{x.code}</small></td><td>{x.industry}</td>
        <td>{num(x.multiple,2)}×</td><td className={x.move>0?'rise':'fall'}>{x.move>0?'+':''}{num(x.move,2)} 个百分点</td>
        <td>{num(x.score,2)}</td><td>{wan(x.main_net)}</td><td>{wan(x.tick_net)}</td>
      </tr>)}</tbody></table></div>}
    <p className="hint">最近两次采样间成交速度达到此前 3–10 个区间中位数的 2 倍，且涨跌幅变化至少 0.2 个百分点。行业至少 2 家触发，按异动总分除以可比家数排序。逐笔差额来自外部成交文件，缺数据以 — 显示。</p>
  </section>
}

function MarketInsightPanel({ data, loading }: { data: MarketInsight | null; loading: boolean }) {
  const thermo = data?.industry_thermometer
  const themes = data?.hot_themes
  const retail = data?.retail_concentration
  const mainBoard = data?.main_board_hot_stocks
  const preferences = data?.capital_preferences
  const chip = data?.chip_concentration
  const events = data?.hot_events_proxy

  const thermoMax = Math.max(1, ...(thermo?.top ?? []).map((i) => i.heat_score))

  return (
    <section className="panel market-insight-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">专业维度</p><h2>市场深度分析</h2></div>
        {loading && <span className="muted">分析中…</span>}
      </div>
      {data?.meta.status === 'waiting' && <p className="hint">{data.meta.message}</p>}
      {data?.meta.status === 'ready' && (
        <div className="insight-grid">
          <article className="insight-card thermometer">
            <h3>行业温度计</h3>
            <p className="insight-summary">{thermo?.summary}</p>
            <div className="bar-chart">
              {(thermo?.top ?? []).slice(0, 8).map((item) => (
                <div className="bar-row" key={item.industry}>
                  <span className="bar-label" title={item.industry}>{item.industry}</span>
                  <MiniBar value={item.heat_score} max={thermoMax} color={item.avg_pct_change && item.avg_pct_change >= 0 ? '#ef4444' : '#22c55e'} />
                  <span className="bar-value">{item.heat_score}</span>
                </div>
              ))}
            </div>
            {thermo?.bottom && thermo.bottom.length > 0 && (
              <div className="cold-list">
                <strong>领跌：</strong>
                {thermo.bottom.slice(0, 3).map((i) => i.industry).join('、')}
              </div>
            )}
          </article>

          <article className="insight-card themes">
            <h3>热门概念</h3>
            <p className="insight-summary">{themes?.summary}</p>
            <div className="chips">
              {(themes?.items ?? []).slice(0, 10).map((item) => (
                <div className="chip hot" key={item.industry}>
                  <strong>{item.industry}</strong>
                  <span>{item.gainer_count} 家涨超 5% · {item.limit_up_count} 涨停</span>
                </div>
              ))}
            </div>
          </article>

          <article className="insight-card retail">
            <h3>游资集中板块</h3>
            <p className="insight-summary">{retail?.summary}</p>
            <div className="table-scroll small">
              <table>
                <thead><tr><th>行业</th><th>平均换手</th><th>涨超 5%</th><th>平均涨幅</th></tr></thead>
                <tbody>
                  {(retail?.items ?? []).slice(0, 8).map((item) => <tr key={item.industry}>
                    <td>{item.industry}</td>
                    <td>{percent(item.avg_turnover)}</td>
                    <td>{item.gainer_count}</td>
                    <td className={item.avg_pct_change && item.avg_pct_change >= 0 ? 'rise' : 'fall'}>{percent(item.avg_pct_change)}</td>
                  </tr>)}
                </tbody>
              </table>
            </div>
          </article>

          <article className="insight-card main-board">
            <h3>对应主板股票</h3>
            <p className="insight-summary">{mainBoard?.summary}</p>
            <div className="table-scroll small">
              <table>
                <thead><tr><th>股票</th><th>行业</th><th>涨幅</th><th>涨停</th></tr></thead>
                <tbody>
                  {(mainBoard?.items ?? []).slice(0, 10).map((item) => <tr key={item.code}>
                    <td><strong>{item.name}</strong><small>{item.code}</small></td>
                    <td>{item.industry}</td>
                    <td className={item.pct_change && item.pct_change >= 0 ? 'rise' : 'fall'}>{percent(item.pct_change)}</td>
                    <td>{item.is_limit_up ? <span className="badge limit">涨停</span> : '—'}</td>
                  </tr>)}
                </tbody>
              </table>
            </div>
          </article>

          <article className="insight-card preferences">
            <h3>成交额与换手分组表现</h3>
            <p className="insight-summary">{preferences?.summary}</p>
            <div className="preference-bars">
              <div className="pref-row">
                <span>大成交额头部 20%</span>
                <MiniBar value={Math.max(0, Math.abs(preferences?.large_cap_avg_pct_change ?? 0))} max={5} color={preferences?.large_cap_avg_pct_change && preferences.large_cap_avg_pct_change >= 0 ? '#ef4444' : '#22c55e'} />
                <strong>{percent(preferences?.large_cap_avg_pct_change)}</strong>
              </div>
              <div className="pref-row">
                <span>小成交额尾部 20%</span>
                <MiniBar value={Math.max(0, Math.abs(preferences?.small_cap_avg_pct_change ?? 0))} max={5} color={preferences?.small_cap_avg_pct_change && preferences.small_cap_avg_pct_change >= 0 ? '#ef4444' : '#22c55e'} />
                <strong>{percent(preferences?.small_cap_avg_pct_change)}</strong>
              </div>
              <div className="pref-row">
                <span>高换手头部 20%</span>
                <MiniBar value={Math.max(0, Math.abs(preferences?.high_turnover_avg_pct_change ?? 0))} max={5} color={preferences?.high_turnover_avg_pct_change && preferences.high_turnover_avg_pct_change >= 0 ? '#ef4444' : '#22c55e'} />
                <strong>{percent(preferences?.high_turnover_avg_pct_change)}</strong>
              </div>
              <div className="pref-row">
                <span>低换手尾部 20%</span>
                <MiniBar value={Math.max(0, Math.abs(preferences?.low_turnover_avg_pct_change ?? 0))} max={5} color={preferences?.low_turnover_avg_pct_change && preferences.low_turnover_avg_pct_change >= 0 ? '#ef4444' : '#22c55e'} />
                <strong>{percent(preferences?.low_turnover_avg_pct_change)}</strong>
              </div>
            </div>
          </article>

          <article className="insight-card chip">
            <h3>筹码集中度</h3>
            <p className="insight-summary">{chip?.summary}</p>
            {chip?.note && <p className="note">{chip.note}</p>}
            <div className="table-scroll small">
              <table>
                <thead><tr><th>股票</th><th>涨幅</th><th>换手率</th><th>行业</th></tr></thead>
                <tbody>
                  {(chip?.items ?? []).slice(0, 8).map((item) => <tr key={item.code}>
                    <td><strong>{item.name}</strong><small>{item.code}</small></td>
                    <td className={item.pct_change && item.pct_change >= 0 ? 'rise' : 'fall'}>{percent(item.pct_change)}</td>
                    <td>{percent(item.turnover_rate)}</td>
                    <td>{item.industry}</td>
                  </tr>)}
                </tbody>
              </table>
            </div>
          </article>

          <article className="insight-card events">
            <h3>热点事件</h3>
            <p className="insight-summary">{events?.summary}</p>
            {events?.note && <p className="note">{events.note}</p>}
            <div className="chips">
              {(events?.items ?? []).slice(0, 8).map((item) => (
                <div className="chip event" key={item.industry}>
                  <strong>{item.industry}</strong>
                  <span>{item.limit_up_count} 涨停 · {percent(item.avg_pct_change, 2)} 平均</span>
                </div>
              ))}
            </div>
          </article>
        </div>
      )}
    </section>
  )
}

export default function App() {
  const page = usePage()
  const [data, setData] = useState<Dashboard | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [filter, setFilter] = useState<'all' | 'limit' | 'strong'>('all')
  const [dragonPicks, setDragonPicks] = useState<DragonPicks | null>(null)
  const [dragonPicksLoading, setDragonPicksLoading] = useState(false)
  const [microCap, setMicroCap] = useState<MicroCapInsight | null>(null)
  const [microCapLoading, setMicroCapLoading] = useState(false)
  const [activeCap, setActiveCap] = useState<ActiveCapInsight | null>(null)
  const [activeCapLoading, setActiveCapLoading] = useState(false)
  const [backfilling, setBackfilling] = useState(false)
  const [backfillResult, setBackfillResult] = useState<{ inserted: number; failed: number; days: number } | null>(null)
  const [predictions, setPredictions] = useState<Predictions | null>(null)
  const [predictionsLoading, setPredictionsLoading] = useState(false)
  const [marketInsight, setMarketInsight] = useState<MarketInsight | null>(null)
  const [marketInsightLoading, setMarketInsightLoading] = useState(false)

  const load = useCallback(async () => {
    try {
      const response = await fetch('/api/v1/dashboard?window=20')
      if (!response.ok) throw new Error(`请求失败（${response.status}）`)
      setData(await response.json())
      setError(null)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '无法连接后端服务')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
    const timer = window.setInterval(() => void load(), 60_000)
    return () => window.clearInterval(timer)
  }, [load])

  const refresh = async () => {
    setRefreshing(true)
    try {
      const response = await fetch('/api/v1/refresh', { method: 'POST' })
      if (!response.ok) throw new Error('行情源本轮暂不可用，请稍后重试')
      await load()
      await Promise.all([loadActiveCap(), loadMarketInsight()])
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '刷新失败')
    } finally {
      setRefreshing(false)
    }
  }

  const backfill = async () => {
    setBackfilling(true)
    setBackfillResult(null)
    try {
      const response = await fetch('/api/v1/backfill?days=10', { method: 'POST' })
      if (!response.ok) throw new Error('历史回填失败')
      const result = await response.json()
      setBackfillResult({ inserted: result.inserted, failed: result.failed, days: result.days })
      await load()
      await loadDragonPicks()
      await loadMicroCap()
      await Promise.all([loadActiveCap(), loadMarketInsight()])
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '回填失败')
    } finally {
      setBackfilling(false)
    }
  }

  const loadDragonPicks = useCallback(async () => {
    setDragonPicksLoading(true)
    try {
      const response = await fetch('/api/v1/dragon-picks')
      if (!response.ok) throw new Error(`请求失败（${response.status}）`)
      setDragonPicks(await response.json())
    } catch (cause) {
      // 龙头掘金模块失败不阻塞主看板，静默忽略即可
    } finally {
      setDragonPicksLoading(false)
    }
  }, [])

  useEffect(() => {
    if (page !== 'analysis') return
    void loadDragonPicks()
  }, [page, loadDragonPicks])

  const loadMicroCap = useCallback(async () => {
    setMicroCapLoading(true)
    try {
      const response = await fetch('/api/v1/micro-cap')
      if (!response.ok) throw new Error(`微盘股监控加载失败: ${response.status}`)
      setMicroCap(await response.json() as MicroCapInsight)
    } catch (cause) {
      setMicroCap(null)
      console.error('微盘股监控加载失败:', cause)
    } finally {
      setMicroCapLoading(false)
    }
  }, [])

  useEffect(() => {
    if (page !== 'analysis') return
    void loadMicroCap()
  }, [page, loadMicroCap])

  const loadActiveCap = useCallback(async () => {
    setActiveCapLoading(true)
    try {
      const response = await fetch('/api/v1/active-cap')
      if (!response.ok) throw new Error(`活跃市值加载失败: ${response.status}`)
      setActiveCap(await response.json() as ActiveCapInsight)
    } catch (cause) {
      setActiveCap(null)
      console.error('活跃市值加载失败:', cause)
    } finally {
      setActiveCapLoading(false)
    }
  }, [])

  useEffect(() => {
    if (page !== 'analysis') return
    void loadActiveCap()
    const timer = window.setInterval(() => void loadActiveCap(), 60_000)
    return () => window.clearInterval(timer)
  }, [page, loadActiveCap])

  const loadPredictions = useCallback(async () => {
    setPredictionsLoading(true)
    try {
      const response = await fetch('/api/v1/predictions')
      if (!response.ok) throw new Error(`请求失败（${response.status}）`)
      setPredictions(await response.json())
    } catch (cause) {
      // 预测模块失败不阻塞主看板
    } finally {
      setPredictionsLoading(false)
    }
  }, [])

  useEffect(() => {
    if (page !== 'analysis') return
    void loadPredictions()
  }, [page, loadPredictions])

  const loadMarketInsight = useCallback(async () => {
    setMarketInsightLoading(true)
    try {
      const response = await fetch('/api/v1/market-insight')
      if (!response.ok) throw new Error(`请求失败（${response.status}）`)
      setMarketInsight(await response.json())
    } catch (cause) {
      setMarketInsight(null)
    } finally {
      setMarketInsightLoading(false)
    }
  }, [])

  useEffect(() => {
    if (page !== 'analysis' && page !== 'research') return
    void loadMarketInsight()
    const timer = window.setInterval(() => void loadMarketInsight(), 60_000)
    return () => window.clearInterval(timer)
  }, [page, loadMarketInsight])

  const syncIndustries = async () => {
    try {
      const response = await fetch('/api/v1/sync-industries', { method: 'POST' })
      if (!response.ok) throw new Error('行业同步失败')
      const result = await response.json()
      alert(`行业同步完成：${result.updated_rows} 条记录已更新（来源：${result.source}）`)
      await load()
      await loadMarketInsight()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '行业同步失败')
    }
  }

  const today = data?.today
  const mood = data?.comparison.available
    ? Math.max(0, Math.min(100, 50 + (data.comparison.limit_up_z_score ?? 0) * 18))
    : 50

  return (
    <main>
      <header className="topbar">
        <div className="brand"><span className="brand-mark">∿</span><div><p>AShare · Signal Lab</p><h1>A 股强势信号雷达</h1></div></div>
        <div className={'header-actions '+(page==='system'?'showTools':'')}>
          <div className="live-status"><i />最近快照 <span>· {data?.meta.trade_date ?? '—'} {formatTime(today?.captured_at)}</span></div>
          <button className="backfill" onClick={backfill} disabled={backfilling || refreshing}>{backfilling ? '回填中…' : '短期回填'}</button>
          <button className="sync-industries" onClick={syncIndustries}>同步行业</button>
          <button className="refresh" onClick={refresh} disabled={refreshing || backfilling}>{refreshing ? '采集中…' : '立即更新'}</button>
        </div>
      </header>
      <Navigation page={page}/>
      {['chart','heat','screen','opening','ladder','paper','quality'].includes(page.split('/')[0])&&<Desk page={page}/>}
      {page==='research' && <><Research/><Pulse flow={marketInsight?.capital_flow} loading={marketInsightLoading}/></>}
      {page==='cycle' && <Cycle/>}
      {page==='test' && <Backtest/>}
      {page==='system' && <System/>}

      {error && <div className="notice error">{error}<button onClick={() => void load()}>重试</button></div>}
      {loading && <div className="loading">正在连接行情与分析服务…</div>}
      {page==='overview' && !loading && data?.meta.status === 'waiting' && <div className="notice">{data.meta.message}</div>}
      {backfillResult && <div className="notice">历史回填完成：共 {backfillResult.inserted} 条日线快照 / {backfillResult.days} 个交易日，失败 {backfillResult.failed} 只股票。</div>}
      {!loading && today && page==='overview' && <>
        <section className="hero">
          <div><p className="eyebrow">市场强度 / 主板全样本</p><h2>把盘中异动，沉淀为可验证的历史信号。</h2><p className="hero-copy">每分钟检查主板行情。系统记录首次出现时间、行业归属与完整市场横截面，持续计算强势广度、情绪偏离和次日复盘。</p></div>
          <div className="pulse-card"><p>涨停强度分</p><div className="gauge"><strong>{Math.round(mood)}</strong><span>/100</span></div><small>{data.comparison.available ? `涨停强度分位数 ${data.comparison.limit_up_percentile}%` : '待积累历史基线'}</small></div>
        </section>

        <section className="metrics">
          <article className="metric"><p>涨停股票</p><strong>{today.limit_up_count}</strong><span>普通股 ≥9.97%，ST ≥4.97%</span></article>
          <article className="metric"><p>涨超 5%</p><strong>{today.gainers_5_count}</strong><span>其中非涨停 {today.gainers_5_ex_limit_up} 家</span></article>
          <article className="metric"><p>强势广度</p><strong>{num(today.gainers_5_breadth_pct, 2)}<em>%</em></strong><span>占 {num(today.universe_count, 0)} 家主板样本</span></article>
          <article className="metric"><p>主板成交额</p><strong>{num(today.total_amount_billion, 0)}<em>亿</em></strong><span>全市场横截面快照</span></article>
        </section>


        <section className="grid overview-grid">
          <article className="panel trend-panel"><div className="panel-heading"><div><p className="eyebrow">历史对比</p><h2>近期强势信号</h2></div><span className="muted">近 {data.meta.window_days} 个交易日</span></div><SignalChart history={data.history} />
            {data.comparison.available ? <div className="comparison-row"><div><span>涨停均值</span><strong>{data.comparison.limit_up_average}</strong></div><div><span>今日偏离</span><strong className={(data.comparison.limit_up_delta ?? 0) >= 0 ? 'rise' : 'fall'}>{data.comparison.limit_up_delta! >= 0 ? '+' : ''}{data.comparison.limit_up_delta}</strong></div><div><span>标准化强度</span><strong>{data.comparison.limit_up_z_score}σ</strong></div></div> : <p className="hint">{data.comparison.message}</p>}</article>
          <article className="panel"><div className="panel-heading"><div><p className="eyebrow">结构归因</p><h2>行业热度</h2></div><span className="muted">按涨停优先</span></div><div className="sector-list">{data.sectors.slice(0, 6).map((sector, index) => <div className="sector" key={sector.industry}><span className="rank">0{index + 1}</span><strong>{sector.industry}</strong><div className="bar"><i style={{ width: `${Math.min(100, sector.gainers_5_count * 12)}%` }} /></div><span>{sector.limit_up_count} 停 / {sector.gainers_5_count} 强</span></div>)}{!data.sectors.length && <p className="hint">暂无行业信号</p>}</div></article>
        </section>

        <section className="grid analysis-grid">
          <article className="panel"><div className="panel-heading"><div><p className="eyebrow">自动解读</p><h2>今日结论</h2></div></div><ol className="insights">{data.insights.map((item) => <li key={item}>{item}</li>)}</ol></article>
          <article className="panel verification"><div className="panel-heading"><div><p className="eyebrow">样本验证</p><h2>信号次日表现</h2></div></div>{data.follow_through.available ? <div className="verification-content"><div><span>平均涨跌</span><strong className={(data.follow_through.next_day_average_pct_change ?? 0) >= 0 ? 'rise' : 'fall'}>{percent(data.follow_through.next_day_average_pct_change, 2)}</strong></div><div><span>次日上涨率</span><strong>{num(data.follow_through.next_day_win_rate_pct, 1)}%</strong></div><p>基于 {data.follow_through.sample_size} 个已完成交易日的历史强势信号；用于检验策略，不表示未来收益。</p></div> : <p className="hint">{data.follow_through.message}</p>}</article>
        </section>

        {data.recurring.length > 0 && <section className="panel recurring"><div className="panel-heading"><div><p className="eyebrow">持续性</p><h2>窗口内重复出现的强势股</h2></div><span className="muted">至少 2 个交易日入选</span></div><div className="chips">{data.recurring.map((item) => <div className="chip" key={item.code}><strong>{item.name}</strong><span>{item.code} · {item.industry}</span><b>{item.signal_days} 日信号 / {item.limit_up_days} 停</b></div>)}</div></section>}
        <SignalTable signals={data.signals} filter={filter} setFilter={setFilter} />
      </>}
      {page==='analysis' && today && <>
        <PredictionsPanel data={predictions} loading={predictionsLoading} />
        <MarketInsightPanel data={marketInsight} loading={marketInsightLoading} />
        <DragonPicksPanel data={dragonPicks} loading={dragonPicksLoading} />
        <MicroCapPanel data={microCap} loading={microCapLoading} />
        <ActiveCapPanel data={activeCap} loading={activeCapLoading} />
      </>}
      <footer>数据范围：沪深主板（不含创业板、科创板、北交所）。盘中数据会变化；本工具用于研究与复盘，不构成投资建议。</footer>
    </main>
  )
}
