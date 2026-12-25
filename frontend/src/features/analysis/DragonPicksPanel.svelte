<script lang="ts">
  import MiniBar from '$features/analysis/MiniBar.svelte'
  import type { DragonPicks, DragonPick } from '../../types'
  const num = (value: number | null | undefined, digits = 1) =>
    value == null ? '—' : value.toLocaleString('zh-CN', { maximumFractionDigits: digits })
  const percent = (value: number | null | undefined, digits = 2) =>
    value == null ? '—' : `${value > 0 ? '+' : ''}${value.toFixed(digits)}%`
  let { data, loading }: { data: DragonPicks | null; loading: boolean } = $props()
  const items = $derived(data?.items ?? [])
  const maxScore = $derived(Math.max(1, ...items.map((i) => i.total_score)))
  const maxUpside = $derived(Math.max(1, ...items.map((i) => i.upside_range)))
  const factorNames: Array<[keyof DragonPick['factor_breakdown'], string]> = $derived([
    ['momentum', '动量'],
    ['acceleration', '加速'],
    ['turnover', '换手'],
    ['amount', '金额'],
    ['position', '突破'],
    ['industry', '行业'],
    ['signal', '信号'],
    ['volatility', '波动'],
    ['upside', '空间'],
  ])
</script>

<section class="panel table-panel dragon-picks-panel">
  <div class="panel-heading table-heading">
    <div>
      <p class="eyebrow">多因子动量突破</p>
      <h2>龙头掘金</h2>
    </div>
    {#if loading}<span class="muted">选股中…</span>{/if}
  </div>
  <p class="hint dragon-picks-hint">
    {data?.summary ??
      '从主板全样本中综合动量、加速、量能、行业东风、突破位置与向上空间，选出上涨概率与空间双高的前 10 只标的。'}
  </p>
  {#if loading}<div class="loading">正在执行多因子选股模型…</div>{/if}
  {#if data?.meta.status === 'waiting'}<p class="hint">{data.meta.message}</p>{/if}
  {#if data?.meta.status === 'ready' && items.length === 0 && !loading}<p class="hint">
      当前暂无满足评分条件的标的。
    </p>{/if}
  {#if data?.meta.status === 'ready' && items.length > 0}<div class="table-scroll">
      <table>
        <thead
          ><tr
            ><th>排名</th><th>股票</th><th>行业</th><th>现价</th><th>涨幅</th><th>综合评分</th><th
              >向上空间</th
            ><th>选中理由</th><th>因子拆解</th></tr
          ></thead
        >
        <tbody>
          {#each items as item}<tr>
              <td><span class="rank">{item.rank}</span></td>
              <td><strong>{item.name}</strong><small>{item.code}</small></td> <td>{item.industry}</td>
              <td>{num(item.price, 2)}</td>
              <td class={item.pct_change >= 0 ? 'rise' : 'fall'}>{percent(item.pct_change)}</td>
              <td>
                <div class="score-bar">
                  <i style:width={`${(item.total_score / maxScore) * 100}%`}></i>
                </div>
                <strong>{item.total_score}</strong>
              </td>
              <td>
                <div class="upside-bar">
                  <i style:width={`${(item.upside_range / maxUpside) * 100}%`}></i>
                </div>
                <strong>{item.upside_range}%</strong>
              </td> <td class="rationale">{item.rationale}</td>
              <td class="factor-cell">
                <div class="factor-grid">
                  {#each factorNames as [key, label]}<div class="factor" title={label}>
                      <span>{label}</span>
                      <MiniBar value={item.factor_breakdown[key]} max={100} width={40} color="#f59e0b" />
                    </div>{/each}
                </div>
              </td>
            </tr>{/each}
        </tbody>
      </table>
    </div>{/if}
</section>
