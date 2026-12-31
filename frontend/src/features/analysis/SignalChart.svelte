<script lang="ts">
  import EChart from '$lib/ui/EChart.svelte'
  import type { HistoryPoint } from '../../types'
  import { axisText, splitLine, legendText, chartTooltip, tipCard } from '$lib/chart'
  const percent = (value: number | null | undefined, digits = 2) =>
    value == null ? '—' : `${value > 0 ? '+' : ''}${value.toFixed(digits)}%`
  let { history }: { history: HistoryPoint[] } = $props()
  const option = $derived.by(() => ({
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
        [
          '主板成交额',
          point.total_amount_billion == null ? '—' : `${point.total_amount_billion.toFixed(0)} 亿`,
        ],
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
        itemStyle: { color: 'var(--blue)' },
        lineStyle: { width: 2, color: 'var(--blue)' },
      },
      {
        name: '涨超 5%',
        type: 'line',
        data: history.map((point) => point.gainers_5_count),
        smooth: false,
        showSymbol: true,
        symbolSize: 6,
        itemStyle: { color: 'var(--gold)' },
        lineStyle: { width: 2, color: 'var(--gold)' },
      },
    ],
  }))
</script>

{#if history.length}<div class="chart-wrap">
    <EChart {option} height={210} label="近期强势信号趋势图" />
  </div>{/if}
