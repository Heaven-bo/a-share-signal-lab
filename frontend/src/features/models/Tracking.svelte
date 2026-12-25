<script lang="ts">
  import type { Stat } from './types'
  const sign = (x: number | null, unit = ' pp') =>
    x == null ? '—' : (x > 0 ? '+' : '') + x.toFixed(2) + unit
  let { s }: { s: Stat } = $props()
</script>

<article class="modelBox">
  <h3>实际留档表现 <small>最近 60 个已到期批次</small></h3>
  <p>同一模型版本 · {s.days} 个可比信号日 · {s.matched} 条匹配 · {s.missing} 条缺失</p>
  {#if s.days}<div class="modelNums">
      <span>前 20% 发生率<b>{s.top}%</b></span><span>全组发生率<b>{s.base}%</b></span><span
        >相差<b>{sign(s.lift)}</b></span
      >
    </div>
    <details>
      <summary>按日核对</summary>{#each s.recent as r}<p>{r.day} · {r.n} 家 · {sign(r.lift)}</p>{/each}
    </details>{:else}{/if}
  {#if s.days < 20}<p>
      可比日期不足 20 天，继续积累。只统计在信号当天生成、已有后续价格的记录，历史回放单列。
    </p>{/if}
</article>
