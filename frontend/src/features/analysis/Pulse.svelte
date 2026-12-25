<script lang="ts">
  import type { MarketInsight } from '../../types'
  const num = (value: number | null | undefined, digits = 1) =>
    value == null ? '—' : value.toLocaleString('zh-CN', { maximumFractionDigits: digits })
  let { flow, loading }: { flow?: MarketInsight['capital_flow']; loading: boolean } = $props()
  const wan = (v: number | null) => (v == null ? '—' : num(v / 10000, 2))
</script>

<section class="panel pulse">
  <div class="panel-heading">
    <div>
      <p class="eyebrow">盘中监控 / 沪深主板</p>
      <h2>一分钟日内基准与逐笔差额</h2>
    </div>
    <span class="muted">{loading ? '更新中…' : '北京时间'}</span>
  </div>
  <p class="hint">{flow?.summary ?? (loading ? '正在加载…' : '暂无可用分钟分析')}</p>
  <div class="pulse-sectors">
    {#each flow?.by_industry as i}<div>
        <strong>{i.industry}</strong>
        {i.hits}/{i.count} 家异动 · {num(i.score, 2)} 分
      </div>{/each}
  </div>
  {#if !!flow?.top_stocks.length}<div class="table-scroll">
      <table>
        <thead
          ><tr
            ><th>股票</th><th>行业</th><th>成交速度</th><th>涨跌幅变化</th><th>异动分</th>
            <th>东财主力净额变化（万）</th><th>上分钟主动买卖差（万）</th></tr
          ></thead
        >
        <tbody
          >{#each flow.top_stocks as x}<tr>
              <td><strong>{x.name}</strong><small>{x.code}</small></td><td>{x.industry}</td>
              <td>{num(x.multiple, 2)}×</td><td class={x.move > 0 ? 'rise' : 'fall'}
                >{x.move > 0 ? '+' : ''}{num(x.move, 2)} 个百分点</td
              > <td>{num(x.score, 2)}</td><td>{wan(x.main_net)}</td><td>{wan(x.tick_net)}</td>
            </tr>{/each}</tbody
        >
      </table>
    </div>{/if}
  <p class="hint">
    最近两次采样间成交速度达到此前 3–10 个区间中位数的 2 倍，且涨跌幅变化至少 0.2 个百分点。行业至少 2
    家触发，按异动总分除以可比家数排序。逐笔差额来自外部成交文件，缺数据以 — 显示。
  </p>
</section>
