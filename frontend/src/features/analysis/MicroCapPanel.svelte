<script lang="ts">
  import type { MicroCapInsight } from '../../types'
  const num = (value: number | null | undefined, digits = 1) =>
    value == null ? '—' : value.toLocaleString('zh-CN', { maximumFractionDigits: digits })
  const percent = (value: number | null | undefined, digits = 2) =>
    value == null ? '—' : `${value > 0 ? '+' : ''}${value.toFixed(digits)}%`
  let { data, loading }: { data: MicroCapInsight | null; loading: boolean } = $props()
  const items = $derived(data?.items ?? [])
  const group = $derived(data?.group)
  const maxScore = $derived(Math.max(1, ...items.map((i) => i.total_score)))
  const categories = $derived(Array.from(new Set(items.map((i) => i.category))))
</script>

<section class="panel table-panel micro-cap-panel">
  <div class="panel-heading table-heading">
    <div>
      <p class="eyebrow">小市值监控</p>
      <h2>微盘股动态</h2>
    </div>
    {#if loading}<span class="muted">筛选中…</span>{/if}
  </div>
  <p class="hint micro-cap-hint">
    {data?.summary ?? '跟踪总市值偏小的主板标的，从动量、换手、量能异动与波动维度中选出典型微盘股。'}
  </p>
  {#if loading}<div class="loading">正在计算微盘股动态…</div>{/if}
  {#if data?.meta.status === 'waiting'}<p class="hint">{data.meta.message}</p>{/if}
  {#if group && data?.meta.status === 'ready'}<div class="micro-cap-group">
      <div><span>微盘股数量</span><strong>{group.stock_count}</strong></div>
      <div>
        <span>平均涨幅</span><strong
          class={group.avg_pct_change && group.avg_pct_change >= 0 ? 'rise' : 'fall'}
          >{percent(group.avg_pct_change)}</strong
        >
      </div>
      <div><span>涨停</span><strong>{group.limit_up_count}</strong></div>
      <div><span>涨超 5%</span><strong>{group.gainer_count}</strong></div>
      <div><span>跌超 5%</span><strong>{group.loser_count}</strong></div>
      <div><span>平均换手</span><strong>{percent(group.avg_turnover)}</strong></div>
      <div><span>合计成交额</span><strong>{num(group.total_amount_billion, 2)} 亿</strong></div>
    </div>{/if}
  {#if data?.meta.status === 'ready' && items.length === 0 && !loading}<p class="hint">
      当前未识别出微盘股典型标的。
    </p>{/if}
  {#if data?.meta.status === 'ready' && items.length > 0}<div class="table-scroll">
      <div class="micro-cap-categories">
        {#each categories as cat}<span class="category-tag">{cat}</span>{/each}
      </div>
      <table>
        <thead
          ><tr
            ><th>排名</th><th>股票</th><th>行业</th><th>现价</th><th>涨幅</th><th>市值</th><th>换手</th
            ><th>类别</th><th>评分</th></tr
          ></thead
        >
        <tbody>
          {#each items as item}<tr>
              <td><span class="rank">{item.rank}</span></td>
              <td><strong>{item.name}</strong><small>{item.code}</small></td> <td>{item.industry}</td>
              <td>{num(item.price, 2)}</td>
              <td class={item.pct_change >= 0 ? 'rise' : 'fall'}>{percent(item.pct_change)}</td>
              <td>{item.total_cap_billion !== null ? `${item.total_cap_billion.toFixed(2)} 亿` : '—'}</td>
              <td>{percent(item.turnover_rate)}</td>
              <td><span class="category-badge">{item.category}</span></td>
              <td>
                <div class="score-bar">
                  <i style:width={`${(item.total_score / maxScore) * 100}%`}></i>
                </div>
                <strong>{item.total_score}</strong>
              </td>
            </tr>{/each}
        </tbody>
      </table>
    </div>{/if}
</section>
