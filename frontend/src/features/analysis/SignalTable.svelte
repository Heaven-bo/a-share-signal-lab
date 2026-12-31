<script lang="ts">
  import type { Signal } from '../../types'
  const money = (value: number | null | undefined) =>
    value == null ? '—' : `${value.toLocaleString('zh-CN', { maximumFractionDigits: 1 })} 亿`
  const num = (value: number | null | undefined, digits = 1) =>
    value == null ? '—' : value.toLocaleString('zh-CN', { maximumFractionDigits: digits })
  const percent = (value: number | null | undefined, digits = 2) =>
    value == null ? '—' : `${value > 0 ? '+' : ''}${value.toFixed(digits)}%`
  const formatTime = (iso: string | null | undefined) => {
    if (!iso) return '—'
    return new Intl.DateTimeFormat('zh-CN', {
      timeZone: 'Asia/Shanghai',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    }).format(new Date(iso))
  }
  let {
    signals,
    filter,
    setFilter,
  }: {
    signals: Signal[]
    filter: 'all' | 'limit' | 'strong'
    setFilter: (value: 'all' | 'limit' | 'strong') => void
  } = $props()
  let visible = $state(100)
  function select(value: typeof filter) {
    visible = 100
    setFilter(value)
  }
  const filtered = $derived(
    signals.filter((item) => filter === 'all' || (filter === 'limit' ? item.is_limit_up : item.is_gt5)),
  )
</script>

<section class="panel table-panel">
  <div class="panel-heading table-heading">
    <div>
      <p class="eyebrow">最新快照 · 全部含当日曾触发记录</p>
      <h2>强势信号股票 · {filtered.length} 家</h2>
    </div>
    <div class="segmented" role="group" aria-label="信号类型">
      <button class={filter === 'all' ? 'active' : ''} onclick={() => select('all')}>全部</button>
      <button class={filter === 'limit' ? 'active' : ''} onclick={() => select('limit')}>当前封板</button>
      <button class={filter === 'strong' ? 'active' : ''} onclick={() => select('strong')}>涨超 5%</button
      >
    </div>
  </div>
  <div class="table-scroll">
    <table>
      <thead
        ><tr
          ><th>股票</th><th>所属行业</th><th>信号</th><th>现价</th><th>涨幅</th><th>成交额</th><th
            >换手率</th
          ><th>首次发现</th></tr
        ></thead
      >
      <tbody>
        {#each filtered.slice(0, visible) as item (item.code)}<tr>
            <td
              ><a href={'#research/' + item.code}
                ><strong>{item.name}</strong><small>{item.code}</small></a
              ></td
            > <td>{item.industry}</td>
            <td
              >{#if item.is_limit_up}<span class="badge limit">当前封板</span
                >{:else if item.was_limit_up}<span class="badge strong">曾封板</span
                >{:else if !item.is_gt5}<span class="badge strong">曾涨超 5%</span>{:else}<span
                  class="badge strong">强势</span
                >{/if}</td
            > <td>{num(item.price, 2)}</td>
            <td class={{ rise: (item.pct_change ?? 0) > 0, fall: (item.pct_change ?? 0) < 0 }}
              >{percent(item.pct_change)}</td
            >
            <td>{money(item.amount == null ? null : item.amount / 100000000)}</td>
            <td>{percent(item.turnover_rate)}</td> <td>{formatTime(item.first_seen_at)}</td>
          </tr>{/each}
        {#if !filtered.length}<tr><td colSpan={8} class="empty-cell">暂无匹配信号</td></tr>{/if}
      </tbody>
    </table>
  </div>
  {#if filtered.length > visible}<button onclick={() => (visible += 100)}
      >继续显示（剩余 {filtered.length - visible} 家）</button
    >{/if}
</section>
