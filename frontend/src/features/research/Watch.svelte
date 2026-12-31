<script lang="ts">
  import { resource } from '$lib/resource.svelte'
  import { request, describe } from '$lib/http'
  import Failure from '$lib/ui/Failure.svelte'
  import StockPicker from '$lib/ui/StockPicker.svelte'
  import Icon from '../../app/Icon.svelte'
  import type { Result } from './types'
  const query = resource<Result>(() => '/api/v1/research?w=5&code=', 30000)
  const data = $derived(query.data)
  let order = $state('最近异动')
  let key = $state(0)
  let saving = $state('')
  let notice = $state('')
  let undo = $state('')
  let error = $state('')
  let chosen = $state('')
  const stocks = $derived(
    [...(data?.watch || [])].sort((a, b) =>
      order === '最近异动'
        ? (b.last ?? -1) - (a.last ?? -1)
        : a.pct_change == null
          ? b.pct_change == null
            ? 0
            : 1
          : b.pct_change == null
            ? -1
            : (order === '涨幅优先' ? 1 : -1) * (b.pct_change - a.pct_change),
    ),
  )
  const time = (m: number) =>
    String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0')
  async function update(code: string, add: boolean) {
    if (saving || !code) return
    saving = code
    error = ''
    notice = ''
    try {
      await request('/api/v1/research/favorite?code=' + code + '&add=' + add, { method: 'POST' })
      undo = add ? '' : code
      notice = (add ? '已加入自选 · ' : '已移出自选 · ') + code
      if (add) {
        key++
        chosen = ''
      }
      query.reload()
    } catch (e) {
      error = describe(e)
    } finally {
      saving = ''
    }
  }
</script>

<section class="panel lab watchPage">
  <div class="labrow">
    <div>
      <h2>自选股 <small>{stocks.length} 家</small></h2>
      <p class="note">
        本 NAS 共用名单{#if data}
          · {data.hook
            ? '企业微信推送已配置，每只股票间隔 15 分钟'
            : '推送未启用，可设置 ALERT_WEBHOOK'}{/if}
      </p>
    </div>
    <div class="watchSearch">
      {#key key}<StockPicker
          onPick={(c) => {
            chosen = c
          }}
          onEdit={() => (chosen = '')}
          actionLabel="选中"
        />{/key}
      {#if chosen}<button
          class="chosen"
          disabled={!!saving || stocks.some((s) => s.code === chosen)}
          onclick={() => update(chosen, true)}
          >{stocks.some((s) => s.code === chosen) ? '已在自选' : '加入自选'}</button
        >{/if}
    </div>
  </div>
  <Failure {query} />
  {#if error}<p role="alert" class="notice error">{error}</p>{/if}
  {#if notice}<div role="status" class="actions notice">
      {notice}{#if undo}<button disabled={!!saving} onclick={() => update(undo, true)}>撤销</button>{/if}
    </div>{/if}
  {#if stocks.length}
    <div class="labrow">
      <small>5 分钟异动 · {data?.mood?.day || '暂无采样'}</small><select
        aria-label="自选排序"
        bind:value={order}
        >{#each ['最近异动', '涨幅优先', '跌幅优先'] as o}<option>{o}</option>{/each}</select
      >
    </div>
    {#each stocks as s (s.code)}
      <article class="watchLine">
        <a class="symbol" href={'#research/' + s.code}
          ><strong>{s.name || s.code}</strong><small>{s.code}</small></a
        >
        <b class={{ rise: (s.pct_change ?? 0) > 0, fall: (s.pct_change ?? 0) < 0 }}
          >{s.pct_change == null ? '—' : (s.pct_change > 0 ? '+' : '') + s.pct_change.toFixed(2) + '%'}</b
        >
        <span
          >{s.last ? '最近触发 ' + time(s.last) : '暂无异动'}{#if data?.hook || s.state}<br /><small
              >推送 · {s.state || '未推送'}</small
            >{/if}</span
        >
        <div class="stockShortcuts">
          <a href={'#chart/' + s.code}><Icon name="chart" size={16} />日 K</a><button
            disabled={!!saving}
            aria-label={'移除 ' + (s.name || s.code)}
            onclick={() => update(s.code, false)}>移除</button
          >
        </div>
      </article>
    {/each}
  {:else if data}<div class="empty-state">
      <Icon name="watch" size={30} />
      <h3>还没有自选股</h3>
      <p>在上方输入名称或代码，选中后点击「加入自选」。</p>
      <a href="#screen">去条件选股 →</a>
    </div>
  {:else if query.loading}<p role="status">正在读取自选…</p>{/if}
</section>
