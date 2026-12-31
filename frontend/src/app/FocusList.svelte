<script lang="ts">
  import { resource } from '$lib/resource.svelte'
  import Failure from '$lib/ui/Failure.svelte'
  import type { Result } from '$features/research/types'
  import Icon from './Icon.svelte'
  const query = resource<Result>(() => '/api/v1/research?w=5&code=', 30000)
  const data = $derived(query.data)
  const time = (m: number) =>
    String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0')
  let tab = $state<'watch' | 'pulse' | null>(null)
  const watching = $derived(tab ? tab === 'watch' : !!data?.watch.length)
  const rows = $derived.by(() => {
    if (!data) return []
    if (watching)
      return data.watch
        .slice(0, 5)
        .map((x) => ({ code: x.code, name: x.name || x.code, m: x.last, n: x.pct_change }))
    const seen = new Set<string>()
    return data.events
      .filter((x) => {
        if (x.day !== data.mood?.day || seen.has(x.code)) return false
        seen.add(x.code)
        return true
      })
      .slice(0, 5)
      .map((x) => ({ code: x.code, name: x.name, m: x.m, n: x.move }))
  })
</script>

<section class="panel focusList">
  <header>
    <div class="segmented" role="group" aria-label="关注动态">
      <button aria-pressed={!watching} onclick={() => (tab = 'pulse')}>最近异动</button>
      <button aria-pressed={watching} onclick={() => (tab = 'watch')}
        >自选{data?.watch.length ? ' ' + data.watch.length : ''}</button
      >
    </div>
    <a href={watching ? '#watch' : '#research'}
      >{watching ? '管理' : '全部'} <Icon name="forward" size={15} /></a
    >
  </header>
  <Failure {query} />
  {#if rows.length}
    <div class="focusRow heading">
      <span>股票</span><span>{data?.mood?.day?.slice(5)} 触发</span><span
        >{watching ? '日涨跌幅' : '5 分钟变化'}</span
      >
    </div>
    {#each rows as row (row.code)}
      <a class="focusRow" href={'#research/' + row.code}>
        <span>{row.name}<small>{row.code}</small></span><time>{row.m ? time(row.m) : '—'}</time>
        <b class={{ rise: (row.n ?? 0) > 0, fall: (row.n ?? 0) < 0 }}
          >{row.n == null ? '—' : (row.n > 0 ? '+' : '') + row.n.toFixed(2) + (watching ? '%' : ' pp')}</b
        >
      </a>
    {/each}
  {:else if !query.error}
    <div class="focusEmpty">
      <Icon name={watching ? 'watch' : 'research'} size={24} />
      <strong>{query.loading ? '读取中…' : watching ? '自选列表为空' : '暂无当日异动'}</strong>
      <a href={watching ? '#watch' : '#quality'}>{watching ? '添加自选股' : '查看采集状态'} →</a>
    </div>
  {/if}
</section>
