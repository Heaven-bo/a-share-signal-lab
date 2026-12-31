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
  let theme = $state(document.documentElement.dataset.theme)
  function applyPalette(input: unknown, style: CSSStyleDeclaration): unknown {
    if (Array.isArray(input)) return input.map((value) => applyPalette(value, style))
    if (input && typeof input === 'object')
      return Object.fromEntries(
        Object.entries(input).map(([key, value]) => [key, applyPalette(value, style)]),
      )
    if (typeof input === 'string' && input.startsWith('var(--'))
      return style.getPropertyValue(input.slice(4, -1)).trim()
    return input
  }
  onMount(() => {
    const chart = echarts.init(host)
    instance = chart
    const observer = new ResizeObserver(() => chart.resize())
    observer.observe(host)
    const changes = new MutationObserver(() => (theme = document.documentElement.dataset.theme))
    changes.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })
    return () => {
      changes.disconnect()
      observer.disconnect()
      chart.dispose()
    }
  })
  $effect(() => {
    void theme
    if (instance)
      instance.setOption(applyPalette(option, getComputedStyle(host)) as EChartsCoreOption, true)
  })
</script>

<div
  bind:this={host}
  class="echart-host"
  style:height={height + 'px'}
  role="img"
  aria-label={label}
></div>
