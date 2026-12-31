<script lang="ts">
  import SignalChart from './SignalChart.svelte'
  import SignalTable from './SignalTable.svelte'
  import type { Dashboard } from '../../types'
  let {
    data,
    filter = $bindable('all'),
    reveal = $bindable(false),
  }: { data: Dashboard; filter?: 'all' | 'limit' | 'strong'; reveal?: boolean } = $props()
  let target = $state<HTMLDivElement>()
  $effect(() => {
    if (reveal && target) {
      target.scrollIntoView({ block: 'start' })
      target.focus({ preventScroll: true })
      reveal = false
    }
  })
  const today = $derived(data.today)

  function setFilter(v: typeof filter) {
    filter = v
  }
</script>

{#if today}
  <div class="snapshot">
    <span>当前封板 · {today.captured_at?.slice(11, 19)} · {today.limit_up_count} 家</span><a
      href="#ladder">查看涨停梯队 →</a
    >
  </div>
  <section class="grid overview-grid">
    <article class="panel trend-panel">
      <div class="panel-heading">
        <div>
          <p class="eyebrow">历史对比</p>
          <h2>近期强势信号</h2>
        </div>
        <span class="muted">近 {data.meta.window_days} 个交易日</span>
      </div>
      <SignalChart history={data.history} />
      {#if data.comparison.available}<div class="comparison-row">
          <div><span>涨停均值</span><strong>{data.comparison.limit_up_average}</strong></div>
          <div>
            <span>今日偏离</span><strong
              class={(data.comparison.limit_up_delta ?? 0) >= 0 ? 'rise' : 'fall'}
              >{data.comparison.limit_up_delta! >= 0 ? '+' : ''}{data.comparison.limit_up_delta}</strong
            >
          </div>
          <div><span>标准化强度</span><strong>{data.comparison.limit_up_z_score}σ</strong></div>
        </div>{:else}<p class="hint">{data.comparison.message}</p>{/if}
    </article>
    <article class="panel">
      <div class="panel-heading">
        <div>
          <p class="eyebrow">结构归因</p>
          <h2>行业热度</h2>
        </div>
        <span class="muted">按涨停优先</span>
      </div>
      <div class="sector-list">
        {#each data.sectors.slice(0, 6) as sector, index}<div class="sector">
            <span class="rank">0{index + 1}</span><strong>{sector.industry}</strong>
            <div class="bar">
              <i style:width={`${Math.min(100, sector.gainers_5_count * 12)}%`}></i>
            </div>
            <span>{sector.limit_up_count} 停 / {sector.gainers_5_count} 强</span>
          </div>{/each}{#if !data.sectors.length}<p class="hint">暂无行业信号</p>{/if}
      </div>
    </article>
  </section>
  {#if data.recurring.length > 0}<section class="panel recurring">
      <div class="panel-heading">
        <div>
          <p class="eyebrow">持续性</p>
          <h2>窗口内重复出现的强势股</h2>
        </div>
        <span class="muted">至少 2 个交易日入选</span>
      </div>
      <div class="chips">
        {#each data.recurring as item}<div class="chip">
            <strong>{item.name}</strong><span>{item.code} · {item.industry}</span><b
              >{item.signal_days} 日信号 / {item.limit_up_days} 日曾封板</b
            >
          </div>{/each}
      </div>
    </section>{/if}
  <div class="signalTarget" bind:this={target} tabindex="-1">
    <SignalTable signals={data.signals} {filter} {setFilter} />
  </div>
{/if}
