<script lang="ts">
  let {
    value,
    max,
    width = 80,
    color = 'var(--accent)',
  }: { value: number; max: number; width?: number; color?: string } = $props()
  const pct = $derived(max > 0 ? Math.max(0, Math.min(100, (value / max) * 100)) : 0)
</script>

<svg {width} height={8} role="img" aria-label="条形图">
  <rect x="0" y="0" {width} height="8" rx="4" fill="var(--surface-3)" />
  <rect x="0" y="0" width={(width * pct) / 100} height="8" rx="4" fill={color} />
</svg>
