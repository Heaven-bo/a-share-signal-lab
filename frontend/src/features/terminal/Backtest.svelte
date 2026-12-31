<script lang="ts">
  import Lines from '$features/terminal/Lines.svelte'
  import StockPicker from '$lib/ui/StockPicker.svelte'
  import type { Replay } from './types'
  import { request } from '$lib/http'
  let { code = '' }: { code?: string } = $props()
  const sign = (x: number) => (x > 0 ? '+' : '') + x.toFixed(2)
  let result = $state<Replay | null>(null)
  function set(next: typeof result) {
    result = next
  }
  let error = $state('')
  function fail(next: typeof error) {
    error = next
  }
  let busy = $state(false)
  function lock(next: typeof busy) {
    busy = next
  }
  const last = $derived(result?.curve[result.curve.length - 1])
  async function run(e: SubmitEvent & { currentTarget: HTMLFormElement }) {
    e.preventDefault()
    const params = new URLSearchParams()
    new FormData(e.currentTarget).forEach((v, k) => {
      if (v) params.set(k, String(v))
    })
    if (!params.has('code')) {
      fail('请选择候选股或输入六位代码')
      return
    }
    lock(true)
    fail('')
    set(null)
    try {
      set(await request<Replay>('/api/v1/backtest?' + params))
    } catch (e) {
      fail(e instanceof Error ? e.message : '回测失败')
    } finally {
      lock(false)
    }
  }
</script>

<section class="panel lab">
  <p class="eyebrow">STRATEGY LAB / 日线模拟</p>
  <h2>单股策略回测</h2>
  <p>
    双均线在快线高于慢线时持仓。突破策略在收盘价超过此前慢周期最高收盘价时开仓，跌破快均线时退出。最早在下一有效开盘执行。
  </p>
  <form
    onsubmit={run}
    onchange={() => {
      set(null)
      fail('')
    }}
  >
    <fieldset disabled={busy} class="params">
      <div>股票名称或代码<StockPicker initial={code} onEdit={() => set(null)} /></div>
      <label
        >策略<select name="strategy"
          ><option value="ma">双均线</option><option value="breakout">区间突破</option></select
        ></label
      > <label>起始日（可选）<input name="start" type="date" /></label><label
        >结束日（可选）<input name="end" type="date" /></label
      >
      {#each [['fast', '快周期', 5, 2, 60], ['slow', '慢周期', 20, 3, 250], ['capital', '初始资金（元）', 100000, 1000, 100000000], ['cost', '单边费用（基点）', 5, 0, 200], ['slip', '单边滑点（基点）', 3, 0, 200]] as const as [name, label, value, min, max]}<label
          >{label}<input {name} type="number" {min} {max} required {value} /></label
        >{/each} <button class="chosen">{busy ? '计算中…' : '运行回测'}</button>
    </fieldset>
  </form>
  {#if error}<p role="alert">{error} · <a href="#research">进入异动研究</a></p>{/if}
  {#if result && last}
    <p>
      {result.curve[0].day} 至 {last.day} · {result.curve.length} 条有效日线 · 期末权益 {last.equity.toLocaleString()}
      元 · 未平仓 {result.holding} 股
    </p>
    <div class="labstats">
      <div>策略收益<b>{sign(last.ret)}%</b></div>
      <div>同期持有<b>{sign(last.benchmark)}%</b></div>
      <div>最大回撤<b>{result.drawdown}%</b></div>
      <div>已平仓 {result.rounds} 笔 · 胜率<b>{result.win == null ? '—' : result.win + '%'}</b></div>
    </div>
    <Lines
      dates={result.curve.map((p) => p.day)}
      lines={[
        ['策略 %', result.curve.map((p) => p.ret)],
        ['持有 %', result.curve.map((p) => p.benchmark)],
      ]}
    />
    <h3>模拟成交流水 · 跳过 {result.skipped} 次</h3>
    <div class="table-scroll">
      <table>
        <thead
          ><tr
            >{#each ['信号日', '成交日', '方向', '成交价', '股数', '费用', '平仓盈亏'] as s}<th>{s}</th
              >{/each}</tr
          ></thead
        ><tbody>
          {#each result.trades as t}<tr
              ><td>{t.signal}</td><td>{t.day}</td><td>{t.side}</td><td>{t.price}</td><td>{t.qty}</td><td
                >{t.fee}</td
              ><td>{t.pnl ?? '—'}</td></tr
            >{/each}</tbody
        >
      </table>
    </div>{/if}
  <p>
    使用未复权日线，跳过缺价及无量日。按 100 股整手、全仓、单边费率和滑点估算，1 基点为
    0.01%。一字上涨跳过买入，一字下跌跳过卖出。期末按收盘估值，基准从首个可模拟开盘起算且不扣费。未处理分红送转及完整涨跌停规则。
  </p>
</section>
