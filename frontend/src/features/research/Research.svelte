<script lang="ts">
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
  let w = $state(5),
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
  const watched = (v: string) => data?.watch.some((s) => s.code === v)
  function playback(d: string) {
    date = d
  }
  function focus(c: string) {
    if (c !== code) date = ''
    code = c
    page = '异动时间轴'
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
      <p class="eyebrow">SIGNAL LAB / 盘中研究</p>
      <h2>主板异动追踪</h2>
    </div>
    <div class="labrow windows">
      {#each windows as x}<button
          class={w === x ? 'chosen' : ''}
          onclick={() => {
            w = x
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
          onclick={() => (page = x)}>{x}</button
        >{/each}
    </nav>
    <StockPicker initial={code} onPick={focus} />
  </div>
  {#if code}<div class="labrow">
      <strong>当前个股 · {code}</strong>{@render star(code)}<button onclick={() => focus('')}
        >返回全市场</button
      >
    </div>{/if}
  {#if data && page === '异动时间轴'}
    {#if code}<StockProfile {code} {w} />
      <p>
        历史日线 · 未复权 · {prices.length
          ? prices[0].day + ' 至 ' + prices[prices.length - 1].day + ' · ' + prices.length + ' 条'
          : '暂无，请在数据管理中补齐'}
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
          >{#each data.events as e}<tr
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
    {#if !data.events.length}<p>该范围暂无已记录异动。</p>{/if}{/if}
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
  {#if data && page === '我的自选'}
    <p>
      输入代码查档案后点「☆ 自选」。本 NAS 共用名单 · 企业微信推送{data.hook
        ? '已配置，每只股票冷却 15 分钟'
        : '未启用，需设置 ALERT_WEBHOOK'}。
    </p>
    {#each data.watch as s}<div class="labrow">
        <button onclick={() => focus(s.code)}>{s.name} {s.code}</button><span
          >{s.pct_change ?? '—'}% · 本周期最近异动 {s.last ? clock(s.last) : '—'} · {s.state ||
            '未推送'}</span
        >{@render star(s.code)}
      </div>{/each}{/if}
  {#if data && page === '数据管理'}
    <p>
      分钟压缩归档 {data.archive_days} 天 · 交易日历截至 {data.calendar || '待同步'} · 历史日线任务{data.active
        ? '运行中'
        : '空闲或已暂停'}
    </p>
    <p>
      按最近股票池逐只下载未复权历史，3 年最多 750 条/股，5 年最多 1250
      条/股。需要网络和额外存储，重启后继续。暂停后等待当前股票完成。
    </p>
    <nav class="researchTabs">
      {#each [3, 5] as y}<button disabled={busy || data.active} onclick={() => post('history?years=' + y)}
          >{y} 年补齐 / 续传</button
        >{/each}<button disabled={busy || !data.active} onclick={() => post('history?action=pause')}
        >暂停</button
      ><button disabled={busy || data.active} onclick={() => post('history?action=retry')}
        >重试失败项</button
      >
    </nav>
    {#each data.history as x}<p>
        {x.years} 年 · {x.state === 'done' ? '已下载' : x.state === 'pending' ? '排队中' : '失败'}
        {x.n} 股 · {x.records} 条
      </p>{/each}{/if}
</section>
