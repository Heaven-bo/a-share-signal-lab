<script lang="ts">
  import EChart from '$lib/ui/EChart.svelte'
  import type { ActiveCapHistoryPoint } from '../../types'
  import { axisText, splitLine, legendText, chartTooltip, tipCard } from '$lib/chart'
  const capText = (value: number | null | undefined, digits = 2) => {
    if (value == null) return '—'
    const abs = Math.abs(value)
    if (abs >= 10000) return `${(value / 10000).toFixed(digits)} 万亿`
    return `${value.toLocaleString('zh-CN', { maximumFractionDigits: abs >= 100 ? 0 : 1 })} 亿`
  }
  let { history, intraday }: { history: ActiveCapHistoryPoint[]; intraday?: boolean } = $props()
  const option = $derived.by(() => ({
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
        itemStyle: { color: 'var(--gold)' },
        lineStyle: { width: 2, color: 'var(--gold)' },
        areaStyle: { color: 'rgba(255, 196, 94, 0.18)' },
      },
    ],
  }))
</script>

{#if history.length}<EChart {option} height={250} label="活跃市值趋势" />{/if}
