<script lang="ts">
  import Icon from './Icon.svelte'
  type Point = { m: number; breadth: number; score: number }
  let { trend }: { trend: Point[] } = $props()
  let metric = $state<'breadth' | 'score'>('breadth')
  let cursor = $state<number | null>(null)
  $effect(() => {
    void trend[0]?.m
    cursor = null
  })
  const x = (m: number) => (m <= 690 ? (m - 570) / 241 : (m - 659) / 241)
  const clock = (m: number) =>
    String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0')
  const last = $derived(trend[trend.length - 1])
  const active = $derived(cursor === null ? last : trend[Math.min(cursor, trend.length - 1)])
  const unit = $derived(metric === 'breadth' ? '%' : ' 分')
  const groups = $derived.by(() => {
    const result: Point[][] = []
    for (const point of trend) {
      const prev = result.at(-1)?.at(-1)
      if (!prev || point.m !== prev.m + 1) result.push([])
      result[result.length - 1].push(point)
    }
    return result
  })
  const line = (rows: Point[]) => rows.map((p) => x(p.m) * 1000 + ',' + (100 - p[metric])).join(' ')
  function inspect(event: PointerEvent) {
    const el = event.currentTarget as HTMLElement
    const rect = el.getBoundingClientRect(),
      ratio = (event.clientX - rect.left) / rect.width
    cursor = trend.reduce(
      (idx, p, i) => (Math.abs(x(p.m) - ratio) < Math.abs(x(trend[idx].m) - ratio) ? i : idx),
      0,
    )
  }
</script>

<section class="panel trend">
  <header>
    <h2>盘中走势</h2>
    <div class="segmented">
      <button aria-pressed={metric === 'breadth'} onclick={() => (metric = 'breadth')}>上涨占比</button>
      <button aria-pressed={metric === 'score'} onclick={() => (metric = 'score')}>情绪分</button>
    </div>
  </header>
  <div class="trendValue">
    <b>{active[metric]}{unit}</b><span>{clock(active.m)} · 北京时间</span>
    <a href="#cycle">情绪与龙头 <Icon name="forward" size={15} /></a>
  </div>
  <div class="plot">
    <div class="ticks"><span>100</span><span>50</span><span>0</span></div>
    <svg viewBox="0 0 1000 100" preserveAspectRatio="none" aria-hidden="true">
      <defs
        ><linearGradient id="wash" x1="0" y1="0" x2="0" y2="1"
          ><stop stop-color="currentColor" stop-opacity=".22" /><stop
            offset="1"
            stop-color="currentColor"
            stop-opacity=".015"
          /></linearGradient
        ></defs
      >
      {#each groups as rows}
        <polygon
          fill="url(#wash)"
          points={x(rows[0].m) * 1000 +
            ',100 ' +
            line(rows) +
            ' ' +
            x(rows[rows.length - 1].m) * 1000 +
            ',100'}
        />
        <polyline
          points={line(rows)}
          stroke="currentColor"
          stroke-width="2"
          stroke-linejoin="round"
          vector-effect="non-scaling-stroke"
          fill="none"
        />
      {/each}
    </svg>
    <div class="track" style:left={x(active.m) * 100 + '%'}>
      <i style:top={100 - active[metric] + '%'}></i>
    </div>
    <input
      type="range"
      min="0"
      max={trend.length - 1}
      value={cursor ?? trend.length - 1}
      aria-label="查看采样时点"
      aria-valuetext={clock(active.m) + ' ' + active[metric] + unit}
      onpointermove={inspect}
      onpointerdown={inspect}
      onpointerleave={(e) => {
        if (e.pointerType === 'mouse') cursor = null
      }}
      onblur={() => (cursor = null)}
      oninput={(e) => (cursor = Number(e.currentTarget.value))}
    />
  </div>
  <div class="times">
    <span>09:30</span><span>10:30</span><span>11:30 / 13:00</span><span>14:00</span><span>15:00</span>
  </div>
</section>
