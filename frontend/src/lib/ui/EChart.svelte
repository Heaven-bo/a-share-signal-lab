<script lang="ts">
  import { echarts } from '../chart'
  import type { EChartsCoreOption } from 'echarts'
  import { onMount } from 'svelte'
  let {
    option,
    label,
    height = 220,
  }: { option: EChartsCoreOption; label: string; height?: number } = $props()
  let host: HTMLDivElement
  let instance = $state.raw<echarts.ECharts>()
  onMount(() => {
    const chart = echarts.init(host)
    instance = chart
    const observer = new ResizeObserver(() => chart.resize())
    observer.observe(host)
    return () => {
      observer.disconnect()
      chart.dispose()
    }
  })
  $effect(() => {
    instance?.setOption($state.snapshot(option), true)
  })
</script>

<div
  bind:this={host}
  class="echart-host"
  style:height={height + 'px'}
  role="img"
  aria-label={label}
></div>
