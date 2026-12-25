<script lang="ts">
  import Failure from '$lib/ui/Failure.svelte'
  import type { Heat } from './types'
  import { resource } from '$lib/resource.svelte'
  const clock = (m: number) =>
    String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0')
  const amount = (n: number | null) =>
    n == null ? '—' : n.toLocaleString('zh-CN', { maximumFractionDigits: 2 })
  const slot = (i: number) => clock(i < 8 ? 570 + i * 15 : 780 + (i - 8) * 15)
  let w = $state(5)
  function choose(next: typeof w) {
    w = next
  }
  let picked = $state<[string, number] | undefined>(undefined)
  function pick(next: typeof picked) {
    picked = next
  }
  const query = resource<Heat>(() => {
    const path = 'heat?w=' + w
    return path ? '/api/v1/desk/' + path : ''
  }, 45000)
  const data = $derived(query.data)
  const cell = $derived(picked && data?.items.find((s) => s.name === picked?.[0])?.cells[picked[1]])
</script>

<div class="labrow">
  <h2>板块轮动热力图</h2>
  <nav>
    {#each [1, 3, 5, 15, 30] as x}<button
        class={x === w ? 'chosen' : ''}
        onclick={() => {
          choose(x)
          pick(undefined)
        }}>{x} 分</button
      >{/each}
  </nav>
</div>
<Failure {query} />
<p>
  {data?.day} · 每格代表 15 分钟内最高行业异动分。颜色越亮，共振越强。点按查看峰值时刻，横滑查看更多时段。
</p>
<div class="readout" aria-live="polite">
  {#if cell && picked}<b>{picked[0]} · {clock(cell.m)}</b>
    {cell.hits} 家异动 · {cell.score} 分 · 东财净额变化 {cell.net == null
      ? '—'
      : amount(cell.net / 10000) + ' 万'}（覆盖 {cell.covered} 家）{:else}— 未采样　· 未达共振条件　▰
    有异动{/if}
</div>
{#if data && !!data.items.length}<div class="heat">
    <div>
      <strong>行业</strong>{#each Array.from({ length: 16 }) as _, i}<span>{slot(i)}</span>{/each}
    </div>
    {#each data.items as r}<div>
        <strong title={r.name}>{r.name}</strong>{#each r.cells as v, i}<button
            disabled={!v}
            aria-label={r.name + ' ' + slot(i)}
            aria-pressed={picked?.[0] === r.name && picked?.[1] === i}
            style:background={v
              ? 'rgba(28,196,164,' + Math.min(0.86, 0.17 + Math.log1p(v.score) * 0.31) + ')'
              : ''}
            onclick={() => pick([r.name, i])}
            >{v ? v.score.toFixed(1) : data.sampled.includes(i) ? '·' : '—'}</button
          >{/each}
      </div>{/each}
  </div>{/if}
{#if data && !data.items.length}<p>当前周期暂无行业共振，至少需要同行业两只股票触发。</p>{/if}
