<script lang="ts">
  import ActiveCapChart from '$features/analysis/ActiveCapChart.svelte'
  import MiniBar from '$features/analysis/MiniBar.svelte'
  import type { ActiveCapInsight } from '../../types'
  const capText = (value: number | null | undefined, digits = 2) => {
    if (value == null) return '—'
    const abs = Math.abs(value)
    if (abs >= 10000) return `${(value / 10000).toFixed(digits)} 万亿`
    return `${value.toLocaleString('zh-CN', { maximumFractionDigits: abs >= 100 ? 0 : 1 })} 亿`
  }
  const percent = (value: number | null | undefined, digits = 2) =>
    value == null ? '—' : `${value > 0 ? '+' : ''}${value.toFixed(digits)}%`
  let { data, loading }: { data: ActiveCapInsight | null; loading: boolean } = $props()
  const items = $derived(data?.items ?? [])
  const snapshot = $derived(data?.snapshot)
  const history = $derived(data?.history ?? [])
  const bands = $derived(data?.bands ?? [])
  const industries = $derived(data?.industries ?? [])
  const maxScore = $derived(Math.max(1, ...items.map((item) => item.total_score)))
  const maxBand = $derived(Math.max(1, ...bands.map((band) => band.active_cap_billion)))
</script>

<section class="panel table-panel active-cap-panel">
  <div class="panel-heading table-heading">
    <div>
      <p class="eyebrow">资金参与度</p>
      <h2>活跃市值</h2>
    </div>
    {#if loading}<span class="muted">计算中…</span>{/if}
  </div>
  <p class="hint active-cap-hint">
    {data?.summary ??
      '用流通市值乘以换手强度，衡量有多少流通盘真正在交易，并标出活钱所在的市值带与典型标的。'}
  </p>
  {#if loading}<div class="loading">正在计算活跃市值…</div>{/if}
  {#if data?.meta.status === 'waiting'}<p class="hint">{data.meta.message}</p>{/if}
  {#if snapshot && data?.meta.status === 'ready'}
    <div class="micro-cap-group">
      <div><span>活跃市值</span><strong>{capText(snapshot.active_cap_billion)}</strong></div>
      <div><span>占流通市值</span><strong>{snapshot.active_ratio.toFixed(1)}%</strong></div>
      <div><span>完全活跃</span><strong>{snapshot.active_count} 家</strong></div>
      <div>
        <span>{data.meta.intraday ? '交易状态' : '较上一日'}</span>
        <strong
          class={!data.meta.intraday && (snapshot.active_cap_delta_billion ?? 0) < 0 ? 'fall' : 'rise'}
        >
          {data.meta.intraday
            ? '盘中累计'
            : snapshot.active_cap_delta_billion == null
              ? '—'
              : capText(snapshot.active_cap_delta_billion)}
        </strong>
      </div>
      <div><span>完全活跃成交</span><strong>{capText(snapshot.active_amount_billion, 1)}</strong></div>
      <div><span>流通市值</span><strong>{capText(snapshot.float_cap_billion)}</strong></div>
    </div>
    <div class="active-cap-layout">
      <article>
        <h3>近期活跃市值</h3>
        <ActiveCapChart {history} intraday={data.meta.intraday} />
        {#if data.meta.intraday}<p class="note">
            末端是今天盘中，换手还没走完，所以会低于前面的完整交易日。
          </p>{/if}
      </article>
      <article>
        <h3>市值带</h3>
        <div class="bar-chart">
          {#each bands as band}<div class="bar-row">
              <span class="bar-label">{band.band} {band.range_label}</span>
              <MiniBar value={band.active_cap_billion} max={maxBand} width={88} color="#f0b429" />
              <span class="bar-value">{capText(band.active_cap_billion, 1)}</span>
            </div>{/each}
        </div>
        <p class="note">
          每条为该市值带的活跃市值。完全活跃家数：{bands
            .map((band) => `${band.band} ${band.active_count}`)
            .join(' · ')}
        </p>
      </article>
    </div>
    <div class="active-cap-industries">
      <h3>活跃市值行业</h3>
      <div class="table-scroll small">
        <table>
          <thead
            ><tr><th>行业</th><th>活跃市值</th><th>活跃占比</th><th>完全活跃</th><th>平均涨幅</th></tr
            ></thead
          >
          <tbody>
            {#each industries as item}<tr>
                <td>{item.industry}</td> <td>{capText(item.active_cap_billion, 1)}</td>
                <td>{item.active_ratio.toFixed(1)}%</td> <td>{item.active_count}</td>
                <td class={item.avg_pct_change >= 0 ? 'rise' : 'fall'}>{percent(item.avg_pct_change)}</td>
              </tr>{/each}
          </tbody>
        </table>
      </div>
    </div>
  {/if}
  {#if data?.meta.status === 'ready' && items.length === 0 && !loading}<p class="hint">
      当前没有足够活跃的标的。
    </p>{/if}
  {#if data?.meta.status === 'ready' && items.length > 0}<div class="table-scroll active-cap-picks">
      <table>
        <thead
          ><tr
            ><th>排名</th><th>股票</th><th>市值带</th><th>涨幅</th><th>换手</th><th>流通市值</th><th
              >活跃市值</th
            ><th>跃升</th><th>类别</th><th>评分</th></tr
          ></thead
        >
        <tbody>
          {#each items as item}<tr>
              <td><span class="rank">{item.rank}</span></td>
              <td><strong>{item.name}</strong><small>{item.code}</small></td> <td>{item.band}</td>
              <td class={item.pct_change >= 0 ? 'rise' : 'fall'}>{percent(item.pct_change)}</td>
              <td>{item.turnover_rate.toFixed(2)}%</td> <td>{capText(item.float_cap_billion, 1)}</td>
              <td>{capText(item.active_cap_billion, 1)}</td>
              <td>{item.surge == null ? '—' : `${item.surge.toFixed(1)}×`}</td>
              <td><span class="category-badge">{item.category}</span></td>
              <td>
                <div class="score-bar">
                  <i style:width={`${(item.total_score / maxScore) * 100}%`}></i>
                </div>
                <strong>{item.total_score}</strong>
              </td>
            </tr>{/each}
        </tbody>
      </table>
    </div>{/if}
</section>
