<script lang="ts">
  import { resource } from '$lib/resource.svelte'
  import { request, describe } from '$lib/http'
  import Failure from '$lib/ui/Failure.svelte'

  type Phase = 'done' | 'partial' | 'failed' | 'pending'
  type Status = {
    active: boolean
    now: number
    current: string | null
    source: string | null
    metadata: string | null
    next_at: number | null
    speed: number | null
    eta: number | null
    counts: { state: Phase; years: number; n: number; records: number }[]
    sources: {
      name: string
      cooldown: number
      streak: number
      delay: number
      last_error: string | null
      changed: number | null
    }[]
    issues: {
      code: string
      state: Phase
      years: number
      rows: number
      source: string | null
      expected: number | null
      reason: string | null
      first_gap: string | null
      attempts: number | null
      ready: number | null
    }[]
    errors: { id: number; stamp: number; code: string; source: string; attempt: number; reason: string }[]
  }
  const endpoint = '/api/v1/research/history'
  const query = resource<Status>(
    () => endpoint,
    (s) => (s?.active || s?.current ? 4000 : 20000),
  )
  const labels = { done: '完整', partial: '待核验 / 缺失', failed: '失败', pending: '待处理' }
  const phases = Object.keys(labels) as Phase[]
  const source = (x: string | null) =>
    x === 'eastmoney'
      ? '东方财富'
      : x === 'baostock'
        ? 'BaoStock'
        : x === 'local'
          ? '本地核验'
          : '旧版任务'
  const clock = (t: number) =>
    new Date(t * 1000).toLocaleTimeString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })
  const duration = (s: number) =>
    s < 60
      ? Math.ceil(s) + ' 秒'
      : s < 3600
        ? Math.ceil(s / 60) + ' 分钟'
        : (s / 3600).toFixed(1) + ' 小时'
  let busy = $state(false)
  let message = $state('')
  const info = $derived(query.data)
  const counts = $derived.by(() => {
    const result = { done: 0, partial: 0, failed: 0, pending: 0 }
    for (const row of info?.counts ?? []) result[row.state] += row.n
    return result
  })
  const total = $derived(counts.done + counts.failed + counts.pending + counts.partial)
  const processed = $derived(total - counts.pending)
  const cooling = $derived(info?.sources.every((s) => s.cooldown > info.now))
  const locked = $derived(busy || !!info?.current || !!info?.active || !!query.error)
  async function control(action: string) {
    busy = true
    message = ''
    try {
      await request(endpoint + '?' + action, { method: 'POST' })
      query.reload()
    } catch (e) {
      message = describe(e)
    } finally {
      busy = false
    }
  }
</script>

<section class="history" aria-label="历史日线补齐">
  <Failure {query} />
  {#if message}<p role="alert" class="notice error">{message}</p>{/if}
  {#if info}
    <header>
      <h3>历史日线补齐</h3>
      <b class={{ waiting: cooling && info.active }}
        >{info.active
          ? cooling
            ? '等待数据源恢复'
            : '运行中'
          : info.current
            ? '正在暂停'
            : counts.pending
              ? '已暂停'
              : total
                ? '本轮已结束'
                : '未开始'}</b
      >
    </header>
    <div class="totals">
      <strong>已处理 {processed.toLocaleString()} / {total.toLocaleString()} 股</strong>
      {#if processed}<span>完整率 {((counts.done / processed) * 100).toFixed(1)}%</span>{/if}
    </div>
    <progress aria-label="补齐任务进度" max={total || 1} value={processed}></progress>
    <div class="summary">
      {#each phases as state}
        <div>
          <span>{labels[state]}</span><strong
            class={{ attention: counts[state] > 0 && (state === 'partial' || state === 'failed') }}
            >{counts[state].toLocaleString()}</strong
          >
        </div>
      {/each}
    </div>
    {#if info.active || info.current}
      <p role="status">
        {#if info.current}{source(info.source)} · 正在下载 {info.current}
        {:else if info.next_at}预计 {clock(info.next_at)} 继续
        {:else}正在核验本地数据{/if}
        {#if info.speed}
          · {info.speed} 股/分钟{/if}
        {#if info.eta}
          · 预计剩余 {duration(info.eta)}{/if}
      </p>
    {/if}
    <nav aria-label="日线操作">
      {#if info.active}
        <button disabled={busy} onclick={() => control('action=pause')}>暂停</button>
      {:else}
        {#if counts.pending}<button
            class="chosen"
            disabled={locked}
            onclick={() => control('action=resume')}>继续任务</button
          >{/if}
        {#each [3, 5] as years}
          <button disabled={locked} onclick={() => control('years=' + years)}
            >{years} 年补齐 / 续传</button
          >
        {/each}
        <button disabled={locked || !counts.failed} onclick={() => control('action=retry')}
          >重试失败项</button
        >
        <button disabled={locked || !counts.partial} onclick={() => control('action=repair')}
          >核验并补缺</button
        >
      {/if}
    </nav>
    <p class="note">
      未复权日线，不含今天。3 年最多 750 个交易日，5 年最多 1,250
      个。按交易日历、已知上市日期和已确认停牌日核验。暂停会等当前请求结束，重启后保留进度。
    </p>
    {#if info.metadata}<p class="attention">{info.metadata}</p>{/if}
    <div class="sources">
      {#each info.sources as s}
        <article>
          <header>
            <strong>{source(s.name)}</strong><b
              class={{ waiting: s.cooldown > info.now || s.streak > 0 }}
            >
              {s.cooldown > info.now
                ? '冷却至 ' + clock(s.cooldown)
                : s.cooldown
                  ? '等待探测'
                  : s.streak
                    ? '已减速'
                    : s.changed
                      ? '可用'
                      : '待用'}</b
            >
          </header>
          <p>请求间隔约 {Math.ceil(s.delay)} 秒 · 连续失败 {s.streak} 次</p>
          {#if s.last_error}<span>上次异常 · {s.last_error}</span>{/if}
        </article>
      {/each}
    </div>
    {#if info.issues.length}
      <h4>待处理明细 <small>最近 {info.issues.length} 股</small></h4>
      {#each info.issues as i}
        <div class="issue">
          <div>
            <a href={'#research/' + i.code}>{i.code}</a> · {i.years} 年 · {i.rows} / {i.expected ?? '—'} 条
          </div>
          <span>{source(i.source)} · {i.attempts ?? 0} 次尝试</span>
          <p>
            {i.reason || '旧版未记录原因'}{i.first_gap ? ' · 首个缺口 ' + i.first_gap : ''}
            {#if i.state === 'pending'}
              · {i.ready && i.ready > info.now ? clock(i.ready) + ' 后重试' : '等待重试'}{:else}
              · {labels[i.state]}{/if}
          </p>
        </div>
      {/each}
    {/if}
    {#if info.errors.length}
      <details>
        <summary>最近异常记录 · 北京时间</summary>
        {#each info.errors as e (e.id)}<p>
            {clock(e.stamp)} · {e.code} · {source(e.source)} · 第 {e.attempt} 次 · {e.reason}
          </p>{/each}
      </details>
    {/if}
    {#if total}<details>
        <summary>按年限查看记录数</summary>
        {#each info.counts as row}<p>
            {row.years} 年 · {labels[row.state]}
            {row.n} 股 · {row.records.toLocaleString()} 条
          </p>{/each}
      </details>{/if}
  {:else if query.loading}<p>正在读取任务进度…</p>{/if}
</section>

<style>
  .history {
    margin-top: 16px;
    border-top: 1px solid var(--line);
    padding-top: 18px;
    overflow-wrap: anywhere;
  }
  header,
  .totals,
  .issue {
    display: flex;
    gap: 6px 12px;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
  }
  h3 {
    font-size: 17px;
  }
  b {
    font-size: 12px;
    border-radius: 9px;
    padding: 4px 9px;
    background: var(--tint);
    color: var(--accent);
  }
  .waiting {
    background: var(--surface);
    border: 1px solid var(--line);
  }
  .attention,
  .waiting {
    color: var(--gold);
  }
  .totals {
    margin-top: 18px;
  }
  span,
  article p,
  .issue p {
    font-size: 13px;
    color: var(--text);
  }
  progress {
    display: block;
    width: 100%;
    height: 9px;
    accent-color: var(--accent);
    margin: 8px 0 14px;
    border: none;
    border-radius: 8px;
    overflow: hidden;
  }
  progress::-webkit-progress-bar {
    background: var(--surface-3);
  }
  progress::-webkit-progress-value {
    background: var(--accent-fill);
  }
  .summary,
  .sources {
    display: grid;
    gap: 10px;
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
  .sources {
    grid-template-columns: 1fr 1fr;
    margin-top: 18px;
  }
  .summary div,
  article {
    border-radius: 12px;
    background: var(--soft);
    padding: 13px;
  }
  .summary strong {
    font-size: 21px;
    display: block;
    margin-top: 4px;
  }
  .issue {
    padding: 11px 0;
    border-top: 1px solid var(--line);
  }
  .issue p {
    width: 100%;
    margin: 0;
  }
  .issue a {
    font-weight: 650;
    color: var(--accent);
  }
  h4 {
    margin-bottom: 8px;
  }
  details {
    margin-top: 10px;
  }
  summary {
    padding: 9px 0;
    cursor: pointer;
    color: var(--accent);
  }
  @media (max-width: 700px) {
    .summary {
      grid-template-columns: 1fr 1fr;
    }
    .sources {
      grid-template-columns: 1fr;
    }
    .history nav button {
      flex: 1 1 42%;
      min-height: 44px;
      padding-inline: 4px;
    }
  }
</style>
