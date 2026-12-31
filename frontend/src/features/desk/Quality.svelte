<script lang="ts">
  import Failure from '$lib/ui/Failure.svelte'
  import type { Health } from './types'
  import { resource } from '$lib/resource.svelte'
  const clock = (m: number) =>
    String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0')
  const query = resource<Health>(() => {
    const path = 'quality'
    return path ? '/api/v1/desk/' + path : ''
  }, 45000)
  const d = $derived(query.data)
  const refresh = query.reload
</script>

<div class="labrow">
  <h2>数据质量</h2>
  <div class="actions">
    <a href="#history">历史日线补齐 →</a><button onclick={refresh} disabled={query.loading}
      >{query.loading ? '检查中…' : '重新检查'}</button
    >
  </div>
</div>
<Failure {query} />{#if d}
  <p class="readout">
    {d.stale
      ? '盘中快照已超过三分钟或缺失'
      : d.stamp
        ? '最新快照 ' + d.stamp.slice(0, 19).replace('T', ' ')
        : '尚未采集'} · 北京时间
  </p>
  <div class="labstats">
    <div>最近样本数<b>{d.total}</b>近 50 次成功峰值 {d.baseline ?? '—'}</div>
    <div>无有效价格<b>{d.missing ?? '—'}</b>行业缺失 {d.unknown ?? '—'}</div>
    <div>分钟归档<b>{d.slots} 条</b>时段缺口 {d.gaps.length}</div>
    <div>主库占用<b>{d.size} MB</b>不含 WAL</div>
  </div>
  <p>交易日历截至 {d.calendar || '未同步'} · 仅统计开盘至最后一次归档间缺口，午休除外。</p>
  {#if !!d.gaps.length}<details>
      <summary>查看缺失分钟</summary>
      <p>{d.gaps.map(clock).join(' · ')}</p>
    </details>{/if}
  <h3>最近采集 · 失败 {d.runs.filter((s) => s.status === 'failed').length} 次</h3>
  {#each d.runs as r, i}<div class="logrow">
      <small>{r.started_at.slice(5, 19).replace('T', ' ')} · {r.source}</small><b
        class={r.status === 'failed' ? 'rise' : ''}
        >{(
          { success: '成功', failed: '失败', running: '采集中', skipped: '已跳过' } as Record<
            string,
            string
          >
        )[r.status] || r.status} · {r.stock_count} 家</b
      >
    </div>{/each}{/if}
