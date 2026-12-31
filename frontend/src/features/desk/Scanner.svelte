<script lang="ts">
  import Failure from '$lib/ui/Failure.svelte'
  import type { Screen } from './types'
  import { untrack, tick } from 'svelte'
  import { resource } from '$lib/resource.svelte'
  const pct = (n: number | null) => (n == null ? '—' : (n > 0 ? '+' : '') + n.toFixed(2) + '%')
  const defaults = { sector: '', low: '', high: '', position: '', turn: '', ratio: '', hits: '' }
  let { ladder }: { ladder: boolean } = $props()
  const query = resource<Screen>(() => '/api/v1/desk/screen', 60000)
  const data = $derived(query.data)
  const saved = history.state?.scanner?.page === location.hash ? history.state.scanner : undefined
  let mode = $state<string>(saved?.mode ?? untrack(() => (ladder ? '全部封板' : '低位观察')))
  let search = $state<string>(saved?.search ?? '')
  let order = $state<string>(saved?.order ?? '默认排序')
  let limit = $state<number>(saved?.limit ?? 30)
  let notice = $state('')
  function loadFilters(): typeof defaults {
    try {
      return { ...defaults, ...JSON.parse(localStorage.getItem('signal-filters') || '{}') }
    } catch {
      return { ...defaults }
    }
  }
  let f = $state<typeof defaults>(saved?.filters ?? loadFilters())
  const count = $derived(Object.values(f).filter(Boolean).length)
  let showFilters = $state<boolean>(saved?.showFilters ?? untrack(() => !!count || mode === '自定义'))
  const invalid = $derived(!ladder && !!f.low && !!f.high && +f.low > +f.high)
  const term = $derived(search.trim().toLowerCase())
  const percent = (n: number | null) => (n == null ? '—' : n.toFixed(2) + '%')
  function clear() {
    f = { ...defaults }
    search = ''
    order = '默认排序'
    limit = 30
    try {
      localStorage.removeItem('signal-filters')
      notice = '已清空条件'
    } catch {
      notice = '仅清空本次条件'
    }
  }
  function remember(code: string) {
    history.replaceState(
      {
        ...history.state,
        scanner: {
          page: location.hash,
          code,
          search,
          order,
          limit,
          mode,
          showFilters,
          filters: $state.snapshot(f),
        },
      },
      '',
    )
  }
  let restore = saved?.code
  $effect(() => {
    if (data && restore) {
      const id = 'stock-' + restore
      restore = ''
      void tick().then(() => document.getElementById(id)?.scrollIntoView({ block: 'center' }))
    }
  })
  const all = $derived(data?.items || [])
  const codes = $derived(
    all
      .filter(
        (s) =>
          s.pct != null &&
          (!term || [s.name, s.code, s.industry].some((x) => x?.toLowerCase().includes(term))) &&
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
      .sort((a, b) => {
        if (order === '涨幅优先') return (b.pct ?? 0) - (a.pct ?? 0)
        if (order === '跌幅优先') return (a.pct ?? 0) - (b.pct ?? 0)
        if (order === '换手率优先') return (b.turnover ?? -1) - (a.turnover ?? -1)
        return ladder
          ? b.streak - a.streak || (b.pct || 0) - (a.pct || 0)
          : b.hits - a.hits || (b.peak || 0) - (a.peak || 0)
      }),
  )
</script>

<div class="labrow">
  <h2>{ladder ? '涨停梯队' : '条件选股'}</h2>
  {#if data}<span>{data.day} {data?.captured_at?.slice(11, 19)} · {mode} {codes.length} 家</span>{/if}
</div>
<Failure {query} />
{#if ladder && data}<div class="labstats">
    <div>当前封板<b>{all.filter((s) => s.streak).length}</b></div>
    <div>触板回落<b>{all.filter((s) => s.broken).length}</b></div>
    <div>最高连续记录<b>{Math.max(0, ...all.map((s) => s.streak))}</b></div>
    <div>昨日封板晋级率<b>{percent(data.promotion)}</b>{data.eligible} 家可比</div>
  </div>{/if}
<nav>
  {#each ladder ? ['全部封板', '首板', '连板', '炸板'] : ['低位观察', '自定义'] as t}<button
      aria-pressed={t === mode}
      class={t === mode ? 'chosen' : ''}
      onclick={() => {
        mode = t
        limit = 30
        if (t === '自定义') showFilters = true
      }}>{t}</button
    >{/each}
</nav>
{#if ladder}<details>
    <summary>封板与连板如何判定？</summary>
    <p>
      当前封板与市场总览使用相同口径，按有效成交和最新涨幅估算（普通股 ≥9.97%，ST
      ≥4.97%）。触板回落按日内最高价判定。前一交易日 {data?.previous ||
        '缺少日历'}，加号表示更早记录不完整，未确认为首板。
    </p>
  </details>{:else}
  <p>
    {mode === '低位观察'
      ? '近 20 个交易日收盘区间位置 ≤35%，日涨幅 −2% 至 4%，5 分钟向上异动至少 2 次，另叠加下列条件。'
      : '默认按 5 分钟向上异动次数和速度峰值排序。空白条件不限。'} 位置需至少 15 条收盘记录，异动按触发分钟计，不代表实际吸筹。
  </p>
  <details bind:open={showFilters}>
    <summary>筛选条件{count ? ' · 已应用 ' + count + ' 项' : ' · 未加条件'}</summary>
    <div class="params">
      <label
        >行业<select
          value={f.sector}
          onchange={(e) => {
            f.sector = e.currentTarget.value
            notice = ''
            limit = 30
          }}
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
              f[k] = e.currentTarget.value
              notice = ''
              limit = 30
            }}
          /></label
        >{/each}
    </div>
    <nav>
      <button
        disabled={invalid}
        onclick={() => {
          try {
            localStorage.setItem('signal-filters', JSON.stringify(f))
            notice = '已保存到此浏览器'
          } catch {
            notice = '此浏览器不支持保存'
          }
        }}>保存条件</button
      >
      <button onclick={clear}>清空条件</button><span role="status">{notice}</span>
    </nav>
  </details>{/if}
{#if invalid}<p class="notice error" role="alert">涨幅下限不能高于上限，请展开筛选条件调整。</p>{/if}
<div class="scanTools">
  <input
    type="search"
    aria-label="搜索结果"
    placeholder="名称、代码或行业"
    bind:value={search}
    oninput={() => (limit = 30)}
  />
  <select aria-label="结果排序" bind:value={order} onchange={() => (limit = 30)}>
    {#each ['默认排序', '涨幅优先', '跌幅优先', '换手率优先'] as label}<option>{label}</option>{/each}
  </select>
  {#if data}<span role="status"
      >共 {codes.length.toLocaleString()} 家 · 已显示 {Math.min(limit, codes.length)}</span
    >{/if}
</div>
{#if codes.length}
  <div class="stockCards scanResults">
    <div class="scanRow labels">
      <span>股票 / 代码</span><span>行业</span><span>最新价</span><span>涨跌幅</span><span>换手率</span
      ><span>{ladder ? '封板记录' : '区间位置'}</span>{#if !ladder}<span>异动 / 峰值</span>{/if}<span
        >走势</span
      >
    </div>
    {#each codes.slice(0, limit) as s (s.code)}
      <article class="scanRow" id={'stock-' + s.code}>
        <a class="name" href={'#research/' + s.code} onclick={() => remember(s.code)}
          ><strong>{s.name}</strong><small>{s.code}</small></a
        >
        <span class="sector">{s.industry || '暂无行业'}</span>
        <span class="price"><small>最新价</small>{s.price == null ? '—' : s.price.toFixed(2)}</span>
        <strong class={['change', { rise: (s.pct ?? 0) > 0, fall: (s.pct ?? 0) < 0 }]}
          >{pct(s.pct)}</strong
        >
        <span><small>换手率</small>{percent(s.turnover)}</span>
        {#if ladder}<b>{s.broken ? '触板回落' : s.streak + (s.known ? '' : '+') + ' 板'}</b>
        {:else}<span><small>区间位置</small>{percent(s.position)}</span>
          <span class="hits"
            ><small>异动 / 峰值</small>{s.hits ?? 0} 次 / {s.peak == null ? '—' : s.peak + '×'}</span
          >{/if}
        <a
          class="kline"
          href={'#chart/' + s.code}
          aria-label={'查看' + s.name + '日 K'}
          onclick={() => remember(s.code)}>日 K</a
        >
      </article>
    {/each}
  </div>
{:else if data && !invalid}
  <p>暂无匹配，请检查搜索词、筛选条件或历史覆盖。</p>
  {#if search}<button onclick={() => (search = '')}>清除搜索</button>{/if}
{/if}
{#if codes.length > limit}<button class="loadMore" onclick={() => (limit += 30)}
    >继续显示 {Math.min(codes.length - limit, 30)} 家</button
  >{/if}

<style>
  details {
    margin-block: 12px;
  }
  summary {
    cursor: pointer;
    color: var(--accent);
    padding: 10px 0;
    width: fit-content;
  }
  .scanTools {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
    align-items: center;
    margin: 16px 0 8px;
  }
  .scanTools input {
    width: clamp(160px, 30%, 320px);
    min-width: 0;
  }
  .scanTools select {
    width: auto;
  }
  .scanTools span {
    margin-left: auto;
    color: var(--muted);
    font-size: 13px;
  }
  .scanResults {
    grid-template-columns: minmax(0, 1fr);
    gap: 0;
    font-size: 14px;
    font-variant-numeric: tabular-nums;
    container-type: inline-size;
  }
  .scanResults .scanRow {
    display: grid;
    grid-auto-flow: column;
    grid-template-columns: 1.45fr 1.25fr;
    grid-auto-columns: minmax(0, 1fr);
    align-items: center;
    gap: 6px;
    text-align: right;
    padding: 7px 10px;
    border: 0;
    border-bottom: 1px solid var(--line);
    border-radius: 0;
    overflow-wrap: anywhere;
  }
  .scanRow > :nth-child(-n + 2) {
    text-align: left;
  }
  .scanRow > :last-child {
    text-align: center;
  }
  .scanRow .hits,
  .labels span:nth-last-child(2) {
    white-space: nowrap;
    min-width: max-content;
    justify-self: end;
  }
  .scanResults .labels {
    background: var(--soft);
    color: var(--muted);
    font-size: 12px;
    padding-block: 12px;
  }
  .scanResults article:hover,
  .scanResults article:focus-within {
    background: var(--soft);
  }
  .scanResults span small {
    display: none;
  }
  .name small {
    display: block;
    font-size: 12px;
  }
  .name,
  .kline {
    min-height: 44px;
    display: flex;
    flex-direction: column;
    justify-content: center;
  }
  .kline {
    color: var(--accent);
    font-weight: 650;
  }
  .name:hover,
  .kline:hover {
    text-decoration: underline;
  }
  .loadMore {
    width: 100%;
  }
  @container (max-width:840px) {
    .scanResults .labels {
      display: none;
    }
    .scanResults article.scanRow {
      grid-auto-flow: row;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      text-align: left;
      padding: 12px 0;
      gap: 9px 4px;
      font-size: 13px;
    }
    .scanResults .name {
      font-size: 15px;
    }
    .scanResults .change {
      grid-column: 3;
      grid-row: 1;
      text-align: right;
      font-size: 16px;
    }
    .scanResults .sector {
      text-align: center;
      color: var(--muted);
    }
    .scanResults span small {
      display: block;
      font-size: 12px;
    }
    .scanRow > :nth-child(5) {
      text-align: center;
    }
    .scanRow > :nth-child(6) {
      text-align: right;
    }
    .scanResults .hits {
      grid-column: span 2;
      justify-self: start;
    }
    .scanResults .kline {
      grid-column: 3;
      background: var(--tint);
      border-radius: 10px;
    }
  }
  @media (max-width: 650px) {
    .scanTools input {
      flex: 1;
      width: 0;
    }
    .scanTools select {
      max-width: 43%;
      padding-inline: 6px;
    }
    .scanTools span {
      width: 100%;
    }
  }
</style>
