<script lang="ts">
  let { values }: { values: number[] } = $props()
  const lo = $derived(Math.min(...values))
  const span = $derived(Math.max(...values) - lo || 1)
</script>

{#if values.length < 2}<span>等待更多采样</span>{:else}<svg
    viewBox="0 0 400 58"
    preserveAspectRatio="none"
    style:width={'100%'}
    style:height={58 + 'px'}
    ><polyline
      stroke="var(--accent)"
      stroke-width="2"
      fill="none"
      vector-effect="non-scaling-stroke"
      points={values
        .map((v, i) => [(i * 400) / (values.length - 1), 54 - (v - lo) * 50].join(','))
        .join(' ')}
    /></svg
  >{/if}
