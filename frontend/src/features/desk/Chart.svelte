<script lang="ts">
  import type { Stock } from '$lib/symbols'
  let identity = $state<Stock>()
  import StockLinks from '$lib/ui/StockLinks.svelte'
  import StockPicker from '$lib/ui/StockPicker.svelte'
  import Failure from '$lib/ui/Failure.svelte'
  import EChart from '$lib/ui/EChart.svelte'
  import type { Candle } from './types'
  import { axisText, splitLine } from '$lib/chart'
  import { resource } from '$lib/resource.svelte'
  let { code }: { code: string } = $props()
  let days = $state(60)
  function range(next: typeof days) {
    days = next
  }
  const query = resource<Candle[]>(() => {
    const path = code ? 'chart?code=' + code : ''
    return path ? '/api/v1/desk/' + path : ''
  }, 45000)
  const data = $derived(query.data)
  const rows = $derived(data?.slice(-days) || [])
  const last = $derived(rows.at(-1))
</script>

<div class="labrow">
  <h2>个股日 K</h2>
  <StockPicker
    bind:identity
    initial={code}
    actionLabel="看日 K"
    onPick={(c) => {
      location.hash = 'chart/' + c
    }}
  />
</div>
<Failure {query} />
{#if code}<StockLinks {code} stock={identity} view="chart" />{/if}
{#if last}
  <div class="labstats candleStats">
    {#each [['开盘', last.open], ['最高', last.high], ['最低', last.low], ['收盘 / 最新', last.close]] as [label, value]}
      <div>{label}<b>{value == null ? '—' : Number(value).toFixed(2)}</b></div>
    {/each}
  </div>
{/if}
<nav>
  {#each [20, 60, 120, 250] as n}<button class={days === n ? 'chosen' : ''} onclick={() => range(n)}
      >{n} 日</button
    >{/each}
</nav>
{#if rows.length}<p>
    {rows[0].day} 至 {rows[rows.length - 1].day} · 未复权 · 金点为当日有异动。点按看详情，双指缩放，拖动下方滑块切换区间。
  </p>
  <EChart
    label="日线和成交量"
    height={410}
    option={{
      animation: false,
      tooltip: { trigger: 'axis', triggerOn: 'click|mousemove', confine: true },
      axisPointer: { link: [{ xAxisIndex: 'all' }] },
      grid: [
        { left: 50, right: 14, top: 24, height: 220 },
        { left: 50, right: 14, top: 266, height: 72 },
      ],
      xAxis: [0, 1].map((i) => ({
        type: 'category',
        gridIndex: i,
        data: rows.map((r) => r.day),
        axisLabel: { ...axisText, show: i === 0 },
      })),
      yAxis: [0, 1].map((i) => ({
        type: 'value',
        gridIndex: i,
        scale: true,
        axisLabel: { ...axisText, show: i === 0 },
        splitLine,
      })),
      dataZoom: [
        { type: 'inside', xAxisIndex: [0, 1], moveOnMouseMove: false },
        { type: 'slider', xAxisIndex: [0, 1], bottom: 6, height: 32, textStyle: axisText },
      ],
      series: [
        {
          name: '价格',
          type: 'candlestick',
          data: rows.map((r) => [r.open, r.close, r.low, r.high]),
          itemStyle: {
            color: 'var(--rise)',
            color0: '#35c99c',
            borderColor: 'var(--rise)',
            borderColor0: '#35c99c',
          },
          markPoint: {
            symbol: 'circle',
            symbolSize: 8,
            itemStyle: { color: 'var(--gold)' },
            label: { show: false },
            data: rows.filter((r) => r.hits).map((r) => ({ coord: [r.day, r.high], value: r.hits })),
          },
        },
        {
          name: '异动次数',
          type: 'line',
          showSymbol: false,
          lineStyle: { opacity: 0 },
          yAxisIndex: 1,
          xAxisIndex: 1,
          data: rows.map((r) => r.hits),
        },
        {
          name: '成交量',
          type: 'bar',
          yAxisIndex: 1,
          xAxisIndex: 1,
          data: rows.map((r) => ({
            value: r.volume,
            itemStyle: { color: r.close >= r.open ? 'var(--rise)' : 'var(--fall)' },
          })),
        },
      ],
    }}
  />
  <div class="profiles">
    {#each rows
      .filter((r) => r.hits)
      .reverse()
      .slice(0, 10) as r}<div>{r.day} · {r.hits} 次 · 峰值 {r.peak}×</div>{/each}
  </div>{:else}<p>
    {#if query.loading}正在读取日线…{:else if code}暂无完整日线。<a href="#history">前往补齐 →</a
      >{:else}输入名称或股票代码查看日线。{/if}
  </p>{/if}
