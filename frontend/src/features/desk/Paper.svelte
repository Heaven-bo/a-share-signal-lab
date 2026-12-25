<script lang="ts">
  import Badge from '$features/desk/Badge.svelte'
  import StockPicker from '$lib/ui/StockPicker.svelte'
  import Failure from '$lib/ui/Failure.svelte'
  import type { Account } from './types'
  import { request, describe } from '$lib/http'
  import { resource } from '$lib/resource.svelte'
  const amount = (n: number | null) =>
    n == null ? '—' : n.toLocaleString('zh-CN', { maximumFractionDigits: 2 })
  const query = resource<Account>(() => {
    const path = 'portfolio'
    return path ? '/api/v1/desk/' + path : ''
  }, 45000)
  const data = $derived(query.data)
  let busy = $state(false)
  function lock(next: typeof busy) {
    busy = next
  }
  let msg = $state('')
  function say(next: typeof msg) {
    msg = next
  }

  const refresh = query.reload
  async function post(path: string) {
    busy = true
    try {
      await request('/api/v1/desk/' + path, { method: 'POST' })
      msg = path.startsWith('order') ? '模拟委托已登记' : '已撤单'
      refresh()
    } catch (e) {
      msg = describe(e)
    } finally {
      busy = false
    }
  }
  function submit(e: SubmitEvent & { currentTarget: HTMLFormElement }) {
    e.preventDefault()
    const f = new FormData(e.currentTarget)
    if (!f.get('code')) {
      say('请选择股票')
      return
    }
    const params = new URLSearchParams()
    f.forEach((v, k) => params.set(k, String(v)))
    if (
      confirm(
        '确认模拟' +
          (f.get('side') === 'buy' ? '买入' : '卖出') +
          ' ' +
          f.get('code') +
          ' × ' +
          f.get('qty') +
          ' 股？',
      )
    )
      void post('order?' + params)
  }
</script>

<div class="labrow">
  <h2>模拟账户</h2>
  <button onclick={refresh}>刷新账户</button>
</div>
<Failure {query} />{#if data}<div class="labstats">
    <div>总权益<b>{amount(data.total)}</b></div>
    <div>可用现金<b>{amount(data.cash)}</b></div>
    <div>累计盈亏<b>{amount(data.total - 100000)}</b></div>
    <div>持仓数<b>{data.items.length}</b></div>
  </div>{/if}
<p>
  全 NAS 共享 · 起始 10 万元 · 仅本地模拟。下一次有效报价撮合，买入当日不可卖，单边费率 0.05%、滑点
  0.03%。涨停不买、跌停不卖，未成交委托保留至撮合或撤销。未模拟分红、盘口深度或逐笔排队。
</p>
<form onsubmit={submit}>
  <fieldset class="params" disabled={busy}>
    <div>股票名称或代码<StockPicker /></div>
    <label
      >方向<select name="side"
        ><option value="buy">模拟买入</option><option value="sell">模拟卖出</option></select
      ></label
    >
    <label
      >股数<input
        type="number"
        name="qty"
        min="100"
        max="100000"
        step="100"
        value="100"
        required
      /></label
    > <button class="chosen">提交模拟委托</button>
  </fieldset>
</form>
<p role="status">{msg}</p>
<h3>持仓</h3>
<div class="stockCards">
  {#each data?.items as s}<article>
      <div><Badge {...s} /><span>{amount(s.pnl)} 元</span></div>
      <p>{s.qty} 股 · 可卖 {s.available} 股 · 估值价 {s.price}</p>
      <small>{s.day}</small>
    </article>{/each}
</div>
{#if !data?.items.length}<p>当前无持仓</p>{/if}
<h3>近期委托</h3>
{#each data?.orders as o}<div class="logrow">
    <div>
      <b>{o.code} · {o.side === 'buy' ? '买' : '卖'} {o.qty} 股 · {o.state}</b>
      <p>
        {o.stamp.slice(0, 19).replace('T', ' ')} · 成交价 {o.price ?? '—'} · 费 {amount(o.fee)} · 已实现 {amount(
          o.profit,
        )}
      </p>
    </div>
    {#if o.state === '待撮合'}<button disabled={busy} onclick={() => post('cancel?id=' + o.id)}
        >撤销</button
      >{/if}
  </div>{/each}
