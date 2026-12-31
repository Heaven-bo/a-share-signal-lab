<script lang="ts">
  import EChart from '$lib/ui/EChart.svelte'
  import { axisText, splitLine, legendText } from '$lib/chart'
  let { dates, lines }: { dates: string[]; lines: [string, number[]][] } = $props()
</script>

<EChart
  label={lines.map((x) => x[0]).join(' / ')}
  height={265}
  option={{
    color: ['var(--accent)', 'var(--gold)'],
    tooltip: { trigger: 'axis', confine: true },
    legend: { textStyle: legendText },
    grid: { top: 36, left: 50, right: 28, bottom: 36 },
    xAxis: { type: 'category', boundaryGap: false, data: dates, axisLabel: axisText },
    yAxis: { type: 'value', scale: true, axisLabel: axisText, splitLine },
    series: lines.map(([name, data]) => ({ name, data, type: 'line', showSymbol: dates.length < 35 })),
  }}
/>
