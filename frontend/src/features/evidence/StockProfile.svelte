<script lang="ts">
  import Failure from '$lib/ui/Failure.svelte'
  import type { Profile } from './types'
  import { resource } from '$lib/resource.svelte'
  const time = (m: number) =>
    String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0')
  let { code, w }: { code: string; w: number } = $props()

  const query = resource<Profile>(() => '/api/v1/profile?code=' + code + '&w=' + w)
  const data = $derived(query.data),
    error = $derived(query.error)
  const rows = $derived(data?.records ?? [])
  const first = $derived(rows.filter((r) => !r.before && !r.same))
</script>

{#if !data}{#if error}<Failure {query} />{:else}<p>读取历史首动…</p>{/if}{:else}<div class="study">
    <h3>这只股票通常先动吗？</h3>
    <p>
      最近采样日之前的 {data.days} 个采样日中，有 {rows.length} 天可比较。{rows.length > 0 &&
        '其中 ' +
          first.length +
          ' 天独自率先上冲，随后 10 分钟内有同行首次上冲的为 ' +
          first.filter((r) => r.after > 0).length +
          ' 天。'}仅描述先后顺序。
    </p>
    <details>
      <summary>按日查看同行先后</summary>
      <p>
        按同一行业、同一周期的每日首次向上异动统计。要求首动后连续采样 10
        分钟，不跨午休。缺行业或采集不完整时跳过。
      </p>
      {#each rows as r}<p>
          {r.day}
          {time(r.m)} · {r.multiple}× · {r.industry} · 此前 {r.before} 家 / 同时 {r.same} 家 / 随后 10 分钟
          {r.after} 家
        </p>{/each}
    </details>
  </div>{/if}
