<script lang="ts">
  import Badge from '$features/desk/Badge.svelte'
  import Failure from '$lib/ui/Failure.svelte'
  import type { Screen } from './types'
  import { untrack } from 'svelte'
  import { resource } from '$lib/resource.svelte'
  const pct = (n: number | null) => (n == null ? '—' : (n > 0 ? '+' : '') + n.toFixed(2) + '%')
  const defaults = { sector: '', low: '', high: '', position: '', turn: '', ratio: '', hits: '' }
  let { ladder }: { ladder: boolean } = $props()
  const query = resource<Screen>(() => {
    const path = 'screen'
    return path ? '/api/v1/desk/' + path : ''
  }, 60000)
  const data = $derived(query.data)
  let mode = $state(untrack(() => (ladder ? '全部封板' : '低位观察')))
  function change(next: typeof mode) {
    mode = next
  }
  let f = $state(
    (() => {
      try {
        return {
          ...defaults,
          ...JSON.parse(localStorage.getItem('signal-filters') || '{}'),
        } as typeof defaults
      } catch {
        return defaults
      }
    })(),
  )
  function update(next: typeof f) {
    f = next
  }
  let notice = $state('')
  function info(next: typeof notice) {
    notice = next
  }
  let limit = $state(30)
  function more(next: typeof limit) {
    limit = next
  }
  const all = $derived(data?.items || [])
  const codes = $derived(
    all
      .filter(
        (s) =>
          s.pct != null &&
          (ladder
            ? mode === '炸板'
              ? s.broken
              : mode === '首板'
                ? s.streak === 1 && s.known
                : mode === '连板'
                  ? s.streak >= 2
                  : s.streak > 0
            : (mode !== '低位观察' || s.quiet) &&
              (!f.sector || s.industry === f.sector) &&
              (!f.low || s.pct >= +f.low) &&
              (!f.high || s.pct <= +f.high) &&
              (!f.position || (s.position != null && s.position <= +f.position)) &&
              (!f.turn || (s.turnover != null && s.turnover >= +f.turn)) &&
              (!f.ratio || (s.peak != null && s.peak >= +f.ratio)) &&
              (!f.hits || s.hits >= +f.hits)),
      )
      .sort((a, b) =>
        ladder
          ? b.streak - a.streak || (b.pct || 0) - (a.pct || 0)
          : b.hits - a.hits || (b.peak || 0) - (a.peak || 0),
      ),
  )
</script>

<div class="labrow">
  <h2>{ladder ? '涨停梯队' : '条件选股'}</h2>
  <span>{data?.day} {data?.captured_at?.slice(11, 19)} · {mode} {codes.length} 家</span>
</div>
<Failure {query} />
{#if ladder && data}<div class="labstats">
    <div>当前封板<b>{all.filter((s) => s.streak).length}</b></div>
    <div>触板回落<b>{all.filter((s) => s.broken).length}</b></div>
    <div>最高连续记录<b>{Math.max(0, ...all.map((s) => s.streak))}</b></div>
    <div>昨日封板晋级率<b>{pct(data.promotion)}</b>{data.eligible} 家可比</div>
  </div>{/if}
<nav>
  {#each ladder ? ['全部封板', '首板', '连板', '炸板'] : ['低位观察', '自定义'] as t}<button
      class={t === mode ? 'chosen' : ''}
      onclick={() => {
        change(t)
        more(30)
      }}>{t}</button
    >{/each}
</nav>
{#if ladder}<p>
    当前封板与市场总览使用相同口径，按有效成交和最新涨幅估算（普通股 ≥9.97%，ST
    ≥4.97%）。触板回落按日内最高价判定。前一交易日 {data?.previous ||
      '缺少日历'}，加号表示更早记录不完整，未确认为首板。
  </p>{:else}
  <p>
    {mode === '低位观察'
      ? '近 20 个交易日收盘区间位置 ≤35%，日涨幅 −2% 至 4%，5 分钟向上异动至少 2 次，另叠加下列条件。'
      : '按 5 分钟向上异动次数和速度峰值排序。空白条件不限。'} 位置需至少 15 条收盘记录，异动按触发分钟计，不代表实际吸筹。
  </p>
  <div class="params">
    <label
      >行业<select value={f.sector} onchange={(e) => update({ ...f, sector: e.currentTarget.value })}
        ><option value="">全部行业</option>{#each [...new Set(all
              .map((s) => s.industry)
              .filter(Boolean))].sort() as i}<option>{i}</option>{/each}</select
      ></label
    >
    {#each [['low', '涨幅下限 %'], ['high', '涨幅上限 %'], ['position', '位置上限 %'], ['turn', '换手下限 %'], ['ratio', '峰值下限 ×'], ['hits', '触发次数下限']] as const as [k, label]}<label
        >{label}<input
          type="number"
          step="any"
          value={f[k]}
          oninput={(e) => {
            update({ ...f, [k]: e.currentTarget.value })
            info('')
            more(30)
          }}
        /></label
      >{/each}
  </div>
  <nav>
    <button
      onclick={() => {
        try {
          localStorage.setItem('signal-filters', JSON.stringify(f))
          info('已保存到此浏览器')
        } catch {
          info('此浏览器不支持保存')
        }
      }}>保存条件</button
    >
    <button
      onclick={() => {
        update(defaults)
        info('')
      }}>清空条件</button
    >{notice}
  </nav>{/if}
<div class="stockCards">
  {#each codes.slice(0, limit) as s}<article>
      <div><Badge {...s} /><span class={(s.pct || 0) >= 0 ? 'rise' : 'fall'}>{pct(s.pct)}</span></div>
      <p>{s.industry || '暂无行业'} · {s.price} 元 · 换手 {pct(s.turnover)}</p>
      <b
        >{ladder
          ? s.broken
            ? '触板回落'
            : s.streak + (s.known ? '' : '+') + ' 板'
          : '区间 ' +
            pct(s.position) +
            ' · ' +
            s.hits +
            ' 次 · ' +
            (s.peak == null ? '—' : s.peak + '×')}</b
      >
    </article>{/each}
</div>
{#if data && !codes.length}<p>暂无匹配，请检查筛选条件或历史覆盖。</p>{/if}
{#if codes.length > limit}<button onclick={() => more(limit + 30)}>继续显示 30 家</button>{/if}
