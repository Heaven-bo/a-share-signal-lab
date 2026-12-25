<script lang="ts">
  import type { Task } from './types'
  import { resource } from '$lib/resource.svelte'
  const titles = { early: '早期启动', trend: '强势延续', risk: '下跌风险', odd: '异常识别' }
  const query = resource<{ task: Task; day: string; days: number; lift: number }[]>(
    () => '/api/v1/lab/verified',
  )
  const items = $derived(query.data ?? [])
</script>

{#if items.length}<section class="panel lab">
    <h2>收盘模型 · 已到期的前瞻记录</h2>
    {#each items as s}<p>
        <a href="#lab">{titles[s.task]}</a> · 截至 {s.day}，{s.days} 个信号日中，排名前 20% 的目标发生率比同组整体高
        {s.lift} 个百分点。
      </p>{/each} <small>发生率差异仅描述历史记录。下跌风险的目标是出现浮亏。</small>
  </section>{/if}
