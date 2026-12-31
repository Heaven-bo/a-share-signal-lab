<script module lang="ts">
  let researchPeriod = 5
</script>

<script lang="ts">
  import type { Stock } from '$lib/symbols'
  let identity = $state<Stock>()
  import StockLinks from '$lib/ui/StockLinks.svelte'
  import Study from '$features/evidence/Study.svelte'
  import StockProfile from '$features/evidence/StockProfile.svelte'
  import Line from '$features/research/Line.svelte'
  import StockPicker from '$lib/ui/StockPicker.svelte'
  import type { Result } from './types'
  import { untrack } from 'svelte'
  import { request, describe } from '$lib/http'
  import { resource } from '$lib/resource.svelte'
  const windows = [1, 3, 5, 15, 30]
  const clock = (m: number) =>
    String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0')
  const net = (n: number | null) => (n == null ? '—' : (n / 10000).toFixed(1))
  const signed = (n: number) => (n > 0 ? '+' : '') + n.toFixed(2)
  let { route }: { route: string } = $props()

  const [mode, arg] = untrack(() => route.split('/'))
  let w = $state(mode === 'study' ? 5 : researchPeriod),
    code = $state(mode === 'research' && arg ? arg : '')
  let page = $state(mode === 'study' ? '信号验证' : '异动时间轴'),
    busy = $state(false),
    message = $state(''),
    date = $state('')
  const query = resource<Result>(() => '/api/v1/research?w=' + w + '&code=' + code, 20000)
  const data = $derived(query.data),
    mood = $derived(data?.mood)
  const pricesRequest = resource<{ day: string; close: number }[]>(
    () => (code ? '/api/v1/research/bars?code=' + code : ''),
    60000,
  )
  const prices = $derived(pricesRequest.data ?? [])
  const replayRequest = resource<{ m: number; pct: number }[]>(() =>
    code && date ? '/api/v1/research/minutes?code=' + code + '&day=' + date : '',
  )
  const replay = $derived(replayRequest.data ?? [])
  const error = $derived(message || query.error || pricesRequest.error || replayRequest.error)
  let direction = $state('全部')
  const events = $derived(
    (data?.events || []).filter(
      (e) =>
        direction === '全部' ||
        (direction === '上冲' ? e.move > 0 : direction === '下挫' ? e.move < 0 : watched(e.code)),
    ),
  )
  const watched = (v: string) => data?.watch.some((s) => s.code === v)
  function playback(d: string) {
    date = d
  }
  function focus(c: string) {
    const target = '#research' + (c ? '/' + c : '')
    if (location.hash !== target) location.hash = target
    else page = '异动时间轴'
  }
  async function post(path: string) {
    busy = true
    message = ''
    try {
      await request('/api/v1/research/' + path, { method: 'POST' })
      query.reload()
    } catch (e) {
      message = describe(e)
    } finally {
      busy = false
    }
  }
</script>

{#snippet star(v: string)}<button
    disabled={busy}
    onclick={() => post('favorite?code=' + v + '&add=' + !watched(v))}
    >{watched(v) ? '★ 移除' : '☆ 自选'}</button
  >{/snippet}
<section class="panel lab">
  <div class="labrow">
    <div>
      <h2>主板异动追踪</h2>
    </div>
    <div class="labrow windows">
      {#each windows as x}<button
          class={w === x ? 'chosen' : ''}
          onclick={() => {
            researchPeriod = w = x
          }}>{x} 分</button
        >{/each}
    </div>
  </div>
  {#if error}<p role="alert">{error}</p>{/if}
  {#if mood}<p>
      {mood.day}
      {clock(mood.m)} · 北京时间 · {mood.source === 'sina' ? '新浪采集' : '东财报价'} · {mood.total} 家样本
      · {JSON.parse(mood.eligible)[windows.indexOf(w)]} 家可比
    </p>
    <details>
      <summary>展开市场情绪与广度</summary>
      <div class="labstats">
        <div>情绪分 <b>{mood.score}</b></div>
        <div>上涨占比 <b>{mood.breadth}%</b></div>
        <div>强弱股占比差 <b>{mood.strong} pp</b></div>
        <div>日内情绪走势<Line values={data!.trend.map((i) => i.score)} /></div>
      </div>
      <p>
        情绪分由上涨占比（60%）及涨超 5% 与跌超 5% 的家数占比差（40%，每个百分点折算 5 分，以 50
        为中点）合成。
      </p>
    </details>{:else}<p>
      {data ? '等待盘中连续采样。已有日线不会生成虚构的分钟记录。' : '正在读取研究数据…'}
    </p>{/if}
  <div class="labrow">
    <nav class="researchTabs">
      {#each ['异动时间轴', '板块轮动', '信号验证', '我的自选', '数据管理'] as x}<button
          class={page === x ? 'chosen' : ''}
          aria-pressed={page === x}
          onclick={() => {
            if (x === '数据管理') location.hash = 'history'
            else if (x === '我的自选') location.hash = 'watch'
            else page = x
          }}>{x}</button
        >{/each}
    </nav>
    <StockPicker bind:identity initial={code} onPick={focus} />
  </div>
  {#if code}<StockLinks {code} stock={identity} view="research" />
    <div class="actions stockActions">
      {@render star(code)}<button onclick={() => focus('')}>返回全市场</button>
    </div>{/if}
  {#if data && page === '异动时间轴'}
    {#if code}<StockProfile {code} {w} />
      <p>
        历史日线 · 未复权 · {prices.length
          ? prices[0].day + ' 至 ' + prices[prices.length - 1].day + ' · ' + prices.length + ' 条'
          : pricesRequest.loading
            ? '正在读取…'
            : '暂无'}{#if !prices.length && !pricesRequest.loading}
          <a href="#history">补齐日线 →</a>{/if}
      </p>
      {#if prices.length > 0}<Line values={prices.map((p) => p.close)} />{/if}
      <label
        >分钟回放 · 选择已归档日期 <input
          style:width={165 + 'px'}
          type="date"
          value={date}
          oninput={(e) => e.currentTarget.value && playback(e.currentTarget.value)}
        /></label
      >
      {#if date}<p>
          {replay.length
            ? clock(replay[0].m) +
              ' 至 ' +
              clock(replay[replay.length - 1].m) +
              ' · ' +
              replay.length +
              ' 个涨跌幅采样点'
            : '暂无分钟记录'}
        </p>{/if}
      {#if replay.length > 0}<Line values={replay.map((r) => r.pct)} />{/if}
      <div class="profiles">
        {#each data.profile as p}<div>
            {p.day} · {p.n} 次<br />峰值 {p.peak}× · {signed(p.low)} 至 {signed(p.high)} pp
          </div>{/each}
      </div>{/if}
    <div class="timelineNav">
      <div class="segmented" role="group" aria-label="异动方向">
        {#each ['全部', '上冲', '下挫', '仅自选'] as filter}<button
            aria-pressed={direction === filter}
            onclick={() => (direction = filter)}>{filter}</button
          >{/each}
      </div>
      <small>显示 {events.length} / {data.events.length} 条</small>
    </div>
    <details class="method">
      <summary>最近 60 条 · 查看触发规则</summary>
      <p>
        {w} 分钟成交速度 ≥ 基准 2 倍，涨跌幅变化 ≥ 0.2 个百分点（绝对值）。优先使用近 20 个采集日同一时刻的中位数，少于
        5 天时用前 3–10 个分钟区间。pp 表示百分点。
      </p>
    </details>
    <div class="table-scroll timeline">
      <table>
        <thead
          ><tr
            >{#each ['触发时间', '股票', '行业', '信号价', '变动 pp', '速度', '基准', '主力净额变化（万）', '关注'] as k}<th
                >{k}</th
              >{/each}</tr
          ></thead
        >
        <tbody
          >{#each events as e}<tr
              ><td>{e.day} {clock(e.m)}</td><td
                ><button onclick={() => focus(e.code)}>{e.name} <small>{e.code}</small></button></td
              ><td>{e.industry || '行业未知'}</td><td data-label="信号价">{e.price}</td><td
                class={e.move > 0 ? 'rise' : 'fall'}>{signed(e.move)}</td
              ><td data-label="速度">{e.multiple}×</td><td data-label="基准"
                >{e.n >= 5 ? e.n + ' 日同期' : '日内'}</td
              ><td data-label="主力净额变化（万）">{net(e.net)}</td><td>{@render star(e.code)}</td></tr
            >{/each}</tbody
        >
      </table>
    </div>
    {#if !events.length}<p>
        {data.events.length ? '当前筛选无匹配记录。' : '该范围暂无已记录异动。'}{#if direction !== '全部'}
          <button onclick={() => (direction = '全部')}>显示全部</button>{/if}
      </p>{/if}{/if}
  {#if data && page === '板块轮动'}
    <p>
      全市场 · {w} 分钟 · 至少两股异动，可能方向相反。按最近活跃时间和行业分排列，东财净额为有数据样本在该窗口的变化合计。
    </p>
    <div class="table-scroll">
      <table>
        <thead
          ><tr
            ><th>行业</th><th>首动</th><th>最近</th><th>状态</th><th>触发 / 可比</th><th>行业分</th><th
              >净额变化（万）</th
            ><th>净额覆盖</th></tr
          ></thead
        >
        <tbody
          >{#each data.sectors as s}<tr
              ><td>{s.industry}</td><td>{clock(s.first)}</td><td>{clock(s.m)}</td><td
                >{s.m === mood?.m ? (s.first === s.m ? '新启动' : '活跃') : '已降温'}</td
              ><td>{s.hits} / {s.eligible}</td><td>{s.score}</td><td>{net(s.net)}</td><td>{s.covered}</td
              ></tr
            >{/each}</tbody
        >
      </table>
    </div>
    {#if !data.sectors.length}<p>暂无行业异动记录。</p>{/if}{/if}
  {#if page === '信号验证'}<Study {code} {w} initial={mode === 'study' ? arg : ''} />{/if}
</section>
