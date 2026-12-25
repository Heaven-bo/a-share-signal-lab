<script lang="ts">
  import MiniBar from '$features/analysis/MiniBar.svelte'
  import type { MarketInsight } from '../../types'
  const percent = (value: number | null | undefined, digits = 2) =>
    value == null ? '—' : `${value > 0 ? '+' : ''}${value.toFixed(digits)}%`
  let { data, loading }: { data: MarketInsight | null; loading: boolean } = $props()
  const thermo = $derived(data?.industry_thermometer)
  const themes = $derived(data?.hot_themes)
  const retail = $derived(data?.retail_concentration)
  const mainBoard = $derived(data?.main_board_hot_stocks)
  const preferences = $derived(data?.capital_preferences)
  const chip = $derived(data?.chip_concentration)
  const events = $derived(data?.hot_events_proxy)
  const thermoMax = $derived(Math.max(1, ...(thermo?.top ?? []).map((i) => i.heat_score)))
</script>

<section class="panel market-insight-panel">
  <div class="panel-heading">
    <div>
      <p class="eyebrow">专业维度</p>
      <h2>市场深度分析</h2>
    </div>
    {#if loading}<span class="muted">分析中…</span>{/if}
  </div>
  {#if data?.meta.status === 'waiting'}<p class="hint">{data.meta.message}</p>{/if}
  {#if data?.meta.status === 'ready'}<div class="insight-grid">
      <article class="insight-card thermometer">
        <h3>行业温度计</h3>
        <p class="insight-summary">{thermo?.summary}</p>
        <div class="bar-chart">
          {#each (thermo?.top ?? []).slice(0, 8) as item}<div class="bar-row">
              <span class="bar-label" title={item.industry}>{item.industry}</span>
              <MiniBar
                value={item.heat_score}
                max={thermoMax}
                color={item.avg_pct_change && item.avg_pct_change >= 0 ? '#ef4444' : '#22c55e'}
              /> <span class="bar-value">{item.heat_score}</span>
            </div>{/each}
        </div>
        {#if thermo?.bottom && thermo.bottom.length > 0}<div class="cold-list">
            <strong>领跌：</strong>
            {thermo.bottom
              .slice(0, 3)
              .map((i) => i.industry)
              .join('、')}
          </div>{/if}
      </article>
      <article class="insight-card themes">
        <h3>热门概念</h3>
        <p class="insight-summary">{themes?.summary}</p>
        <div class="chips">
          {#each (themes?.items ?? []).slice(0, 10) as item}<div class="chip hot">
              <strong>{item.industry}</strong>
              <span>{item.gainer_count} 家涨超 5% · {item.limit_up_count} 涨停</span>
            </div>{/each}
        </div>
      </article>
      <article class="insight-card retail">
        <h3>游资集中板块</h3>
        <p class="insight-summary">{retail?.summary}</p>
        <div class="table-scroll small">
          <table>
            <thead><tr><th>行业</th><th>平均换手</th><th>涨超 5%</th><th>平均涨幅</th></tr></thead>
            <tbody>
              {#each (retail?.items ?? []).slice(0, 8) as item}<tr>
                  <td>{item.industry}</td> <td>{percent(item.avg_turnover)}</td>
                  <td>{item.gainer_count}</td>
                  <td class={item.avg_pct_change && item.avg_pct_change >= 0 ? 'rise' : 'fall'}
                    >{percent(item.avg_pct_change)}</td
                  >
                </tr>{/each}
            </tbody>
          </table>
        </div>
      </article>
      <article class="insight-card main-board">
        <h3>对应主板股票</h3>
        <p class="insight-summary">{mainBoard?.summary}</p>
        <div class="table-scroll small">
          <table>
            <thead><tr><th>股票</th><th>行业</th><th>涨幅</th><th>涨停</th></tr></thead>
            <tbody>
              {#each (mainBoard?.items ?? []).slice(0, 10) as item}<tr>
                  <td><strong>{item.name}</strong><small>{item.code}</small></td> <td>{item.industry}</td>
                  <td class={item.pct_change && item.pct_change >= 0 ? 'rise' : 'fall'}
                    >{percent(item.pct_change)}</td
                  >
                  <td
                    >{#if item.is_limit_up}<span class="badge limit">涨停</span>{:else}—{/if}</td
                  >
                </tr>{/each}
            </tbody>
          </table>
        </div>
      </article>
      <article class="insight-card preferences">
        <h3>成交额与换手分组表现</h3>
        <p class="insight-summary">{preferences?.summary}</p>
        <div class="preference-bars">
          <div class="pref-row">
            <span>大成交额头部 20%</span>
            <MiniBar
              value={Math.max(0, Math.abs(preferences?.large_cap_avg_pct_change ?? 0))}
              max={5}
              color={preferences?.large_cap_avg_pct_change && preferences.large_cap_avg_pct_change >= 0
                ? '#ef4444'
                : '#22c55e'}
            /> <strong>{percent(preferences?.large_cap_avg_pct_change)}</strong>
          </div>
          <div class="pref-row">
            <span>小成交额尾部 20%</span>
            <MiniBar
              value={Math.max(0, Math.abs(preferences?.small_cap_avg_pct_change ?? 0))}
              max={5}
              color={preferences?.small_cap_avg_pct_change && preferences.small_cap_avg_pct_change >= 0
                ? '#ef4444'
                : '#22c55e'}
            /> <strong>{percent(preferences?.small_cap_avg_pct_change)}</strong>
          </div>
          <div class="pref-row">
            <span>高换手头部 20%</span>
            <MiniBar
              value={Math.max(0, Math.abs(preferences?.high_turnover_avg_pct_change ?? 0))}
              max={5}
              color={preferences?.high_turnover_avg_pct_change &&
              preferences.high_turnover_avg_pct_change >= 0
                ? '#ef4444'
                : '#22c55e'}
            /> <strong>{percent(preferences?.high_turnover_avg_pct_change)}</strong>
          </div>
          <div class="pref-row">
            <span>低换手尾部 20%</span>
            <MiniBar
              value={Math.max(0, Math.abs(preferences?.low_turnover_avg_pct_change ?? 0))}
              max={5}
              color={preferences?.low_turnover_avg_pct_change &&
              preferences.low_turnover_avg_pct_change >= 0
                ? '#ef4444'
                : '#22c55e'}
            /> <strong>{percent(preferences?.low_turnover_avg_pct_change)}</strong>
          </div>
        </div>
      </article>
      <article class="insight-card chip">
        <h3>筹码集中度</h3>
        <p class="insight-summary">{chip?.summary}</p>
        {#if chip?.note}<p class="note">{chip.note}</p>{/if}
        <div class="table-scroll small">
          <table>
            <thead><tr><th>股票</th><th>涨幅</th><th>换手率</th><th>行业</th></tr></thead>
            <tbody>
              {#each (chip?.items ?? []).slice(0, 8) as item}<tr>
                  <td><strong>{item.name}</strong><small>{item.code}</small></td>
                  <td class={item.pct_change && item.pct_change >= 0 ? 'rise' : 'fall'}
                    >{percent(item.pct_change)}</td
                  > <td>{percent(item.turnover_rate)}</td> <td>{item.industry}</td>
                </tr>{/each}
            </tbody>
          </table>
        </div>
      </article>
      <article class="insight-card events">
        <h3>热点事件</h3>
        <p class="insight-summary">{events?.summary}</p>
        {#if events?.note}<p class="note">{events.note}</p>{/if}
        <div class="chips">
          {#each (events?.items ?? []).slice(0, 8) as item}<div class="chip event">
              <strong>{item.industry}</strong>
              <span>{item.limit_up_count} 涨停 · {percent(item.avg_pct_change, 2)} 平均</span>
            </div>{/each}
        </div>
      </article>
    </div>{/if}
</section>
