<script lang="ts">
  import { resource } from '$lib/resource.svelte'
  import Failure from '$lib/ui/Failure.svelte'
  import Brief from '$features/evidence/Brief.svelte'
  import VerifiedModels from '$features/models/VerifiedModels.svelte'
  import type { Dashboard } from '../types'
  import Icon from './Icon.svelte'
  import Trend from './Trend.svelte'
  const query = resource<{
    day: string | null
    today: Dashboard['today']
    trend: { m: number; breadth: number; score: number }[]
  }>(() => '/api/v1/overview', 60000)
  let expanded = $state(false)
  const full = resource<Dashboard>(() => (expanded ? '/api/v1/dashboard?window=20' : ''), 60000)
  const stats = $derived(
    expanded &&
      full.data?.today &&
      (full.data.today.captured_at || '') > (query.data?.today?.captured_at || '')
      ? full.data.today
      : query.data?.today,
  )
  const trend = $derived(query.data?.trend || [])
  const last = $derived(trend.at(-1))
  const num = (n: number | null) =>
    n == null ? '—' : n.toLocaleString('zh-CN', { maximumFractionDigits: 1 })
</script>

<Failure {query} />
{#if stats}
  <div class="snapshot">
    <span>沪深主板 · {num(stats.universe_count)} 家</span><a href="#quality"
      >快照 {stats.captured_at?.slice(0, 10) || query.data?.day}
      {stats.captured_at?.slice(11, 19)}
      <Icon name="quality" size={15} /></a
    >
  </div>
  <section class="metrics" aria-label="行情概况">
    <a class="metric" href="#ladder"
      ><p>当前封板<Icon name="ladder" /></p>
      <strong class="rise">{stats.limit_up_count}<em>家</em></strong><span
        >查看涨停梯队 <Icon name="forward" size={15} /></span
      ></a
    >
    <article class="metric">
      <p>涨超 5%<Icon name="up" /></p>
      <strong>{stats.gainers_5_count}<em>家</em></strong><span
        >其中非涨停 {stats.gainers_5_ex_limit_up} 家</span
      >
    </article>
    <article class="metric">
      <p>主板成交额<Icon name="analysis" /></p>
      <strong>{num(stats.total_amount_billion)}<em>亿</em></strong><span
        >强势广度 {stats.gainers_5_breadth_pct}%</span
      >
    </article>
    <article class="metric">
      <p>平均涨跌幅<Icon name="research" /></p>
      <strong
        class={{ rise: (stats.average_pct_change ?? 0) > 0, fall: (stats.average_pct_change ?? 0) < 0 }}
        >{stats.average_pct_change == null
          ? '—'
          : (stats.average_pct_change > 0 ? '+' : '') + stats.average_pct_change.toFixed(2) + '%'}</strong
      ><span>上涨占比 {last ? last.breadth + '%' : '—'}</span>
    </article>
  </section>
  {#if trend.length}<Trend {trend} />{/if}
{:else if query.loading}<div class="loading" role="status">正在读取主板行情…</div>
{:else if !query.error}<div class="panel empty-state">
    <Icon name="research" size={34} />
    <h2>等待第一份行情快照</h2>
    <p>可点右上角刷新行情，或检查采集状态。</p>
    <a href="#quality">查看数据质量 →</a>
  </div>{/if}
<Brief />
<VerifiedModels />
<details class="moreStats" bind:open={expanded}>
  <summary>{expanded ? '收起' : '展开'}全市场统计、行业热度和强势股名单</summary>
  {#if expanded}
    <Failure query={full} />
    {#if full.data?.today}
      {#await import('$features/analysis/MarketStats.svelte') then view}<view.default
          data={full.data}
        />{/await}
    {:else if full.loading}<p role="status">正在汇总历史信号…</p>{:else if full.data}<p>
        {full.data.meta.message}
      </p>{/if}
  {/if}
</details>
