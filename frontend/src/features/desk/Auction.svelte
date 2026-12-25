<script lang="ts">
  import Badge from '$features/desk/Badge.svelte'
  import Failure from '$lib/ui/Failure.svelte'
  import { resource } from '$lib/resource.svelte'
  const amount = (n: number | null) =>
    n == null ? '—' : n.toLocaleString('zh-CN', { maximumFractionDigits: 2 })
  const pct = (n: number | null) => (n == null ? '—' : (n > 0 ? '+' : '') + n.toFixed(2) + '%')
  const query = resource<{
    day: string
    total: number
    positive: number
    items: {
      name: string
      code: string
      amount: number
      gap: number
      ratio: number | null
      stamp: string
      source: string
    }[]
  }>(() => {
    const path = 'opening'
    return path ? '/api/v1/desk/' + path : ''
  }, 45000)
  const data = $derived(query.data)
</script>

<h2>开盘竞价结果</h2>
<Failure {query} />
<p>
  09:25–09:29 有效开盘价相对昨收的跳空幅度，按绝对跳空与近 10 次竞价成交额倍数（上限
  5）排序。无同期基准时只用跳空幅度，不推算未成交委托。
</p>
{#if data?.day}<h3>{data.day} · 高开 {data.positive} / {data.total} 家</h3>
  <div class="stockCards">
    {#each data.items as s}<article>
        <div><Badge {...s} /><b class={s.gap >= 0 ? 'rise' : 'fall'}>{pct(s.gap)}</b></div>
        <p>成交 {amount(s.amount / 10000)} 万 · {s.ratio == null ? '缺少基准' : s.ratio + '×'}</p>
        <small>{s.stamp.slice(11, 19)} · {s.source}</small>
      </article>{/each}
  </div>{:else}<p>暂无有效竞价结果。数据源未提供开盘价或成交量时不补造记录。</p>{/if}
