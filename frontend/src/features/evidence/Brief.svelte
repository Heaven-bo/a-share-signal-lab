<script lang="ts">
  import Failure from '$lib/ui/Failure.svelte'
  import type { Briefing } from './types'
  import { resource } from '$lib/resource.svelte'
  const time = (m: number) =>
    String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0')
  const pct = (v: number | null, unit = '%') =>
    v == null ? '—' : (v > 0 ? '+' : '') + v.toFixed(2) + unit
  const money = (v: number | null) =>
    v == null ? '缺数据' : Math.abs(v) >= 1e8 ? pct(v / 1e8, ' 亿') : pct(v / 1e4, ' 万')
  const lists = ['low', 'early', 'risk'] as const
  const labels = ['低位上冲', '早期上冲', '下挫风险']

  const query = resource<Briefing>(() => '/api/v1/brief', 30000)
  const d = $derived(query.data),
    error = $derived(query.error)
  let selected = $state<number | null>(null)
  const first = $derived(d?.counts?.findIndex((n) => n > 0) ?? -1)
  const i = $derived(selected ?? Math.max(first, 0))
  const rows = $derived(d?.[lists[i]] ?? [])
  const stamp = $derived(d?.day ? d.day + ' ' + time(d.m) : '')
  const stale = $derived(
    !d?.day || Date.now() - Date.parse(d.day + 'T' + time(d.m) + ':00+08:00') > 180000,
  )
</script>

{#if !d?.day}<section class="panel lab">
    <h2>盘中简报</h2>
    {#if error}<Failure {query} />{:else}<p>
        {d ? '等待连续分钟行情。日线可以补齐价格区间，无法还原盘中异动。' : '读取最近采样…'}
      </p>{/if}<a href="#quality">查看数据质量</a>
  </section>{:else}<section class="panel lab brief">
    <Failure {query} />
    <div class="labrow">
      <p class="eyebrow">
        {stale ? '历史快照' : '最近采样'} · {stamp} 北京时间 · {d.source === 'sina' ? '新浪' : '东财'}
      </p>
      <a href="#quality">采集质量 →</a>
    </div>
    <h2>盘中异动 <span class="regime">{d.regime}</span></h2>
    <p>
      {d.delta == null ? '缺少同源 15 分钟对照' : '较 15 分钟前 ' + pct(d.delta, ' 个百分点')} · {d.total}
      家采样，{d.eligible} 家可判断 5 分钟异动
    </p>
    <div class="briefGrid">
      <div>
        <nav class="focusTabs" aria-label="异动分组">
          {#each labels as label, j}<button
              aria-pressed={i === j}
              class={i === j ? 'chosen' : ''}
              onclick={() => (selected = j)}>{label}<b>{d.counts[j]}</b></button
            >{/each}
        </nav>
        <p>
          {i === 2
            ? '最近 15 分钟下挫，或自选股、高位股当日发生过下挫。'
            : '首次向上触发时日涨跌幅在 −2% 至 4% 之间，不含 4%。'}{i === 0
            ? ' 触发价处于过去 20 日收盘区间的 35% 及以下。'
            : i === 1
              ? ' 已排除低位上冲，其中 ' + d.unknown + ' 家位置未知。'
              : ''}
        </p>
        {#each rows as x}<article class="briefHit">
            <div class="labrow">
              <a href={'#research/' + x.code}>{x.watch ? '★ ' : ''}{x.name} <small>{x.code}</small></a>
              <strong class={x.up ? 'rise' : 'fall'}>{pct(x.move, ' pp')} · {x.multiple}×</strong>
            </div>
            <div>
              {x.industry || '行业未知'} · {time(x.m)} 首动 {x.price} 元（{pct(x.pct)}） · 最新 {pct(
                x.current,
              )}
            </div>
            <div>
              {x.high ? '高位 · ' : ''}区间位置 {x.pos == null ? '未知' : x.pos + '%'} · {x.active
                ? '近 15 分钟活跃'
                : '已降温'} · 最近 {time(x.last)}
            </div>
            <details>
              <summary>查看触发依据与资金变化</summary>
              <p>
                首次 5 分钟成交速度为{x.n >= 5 ? '此前 ' + x.n + ' 日同期' : '此前日内'}中位数的 {x.multiple}
                倍，涨跌幅变化 {pct(x.move, ' 个百分点')}。同向共 {x.hits} 个触发分钟，窗口可能重叠。首次窗口主力净额变化
                {money(x.net)}。
              </p>
              <a href={'#chart/' + x.code}>查看日 K →</a>
            </details>
          </article>{/each}
        {#if !rows.length}<p>
            {d.eligible ? '此组暂无符合条件的记录。' : '可比分钟样本不足，等待连续采集。'}
          </p>{/if}
        <div class="labrow">
          <small>最多 5 家 · 自选优先，再按最近触发排序</small><a
            href={'#study/' + ['low', 'early', 'down'][i]}
            >验证{['低位上冲', '全部早期上冲', '全部下挫'][i]} →</a
          >
        </div>
      </div>
      <aside>
        <h3>行业异动 <small>近 15 分钟</small></h3>
        {#each d.sectors as s}<div class="labrow">
            <strong>{s.industry}</strong><span
              ><span class="rise">↑ {s.up}</span> <span class="fall">↓ {s.down}</span></span
            >
            <div class="sectorTrack"><i style:width={(100 * s.up) / (s.up + s.down) + '%'}></i></div>
          </div>{/each}
        {#if !d.sectors.length}<p>尚无两股同向触发的行业。</p>{/if}
        <h3>主力净额变化 <small>近 5 分钟</small></h3>
        <p>同源连续报价中净额覆盖 {d.covered} / {d.comparable} 家</p>
        {#each d.flow as s}<div class="flowItem">
            <div class="labrow">
              <strong>{s.industry}</strong><b class={s.net > 0 ? 'rise' : s.net < 0 ? 'fall' : ''}
                >{money(s.net)}</b
              >
            </div>
            <small>覆盖 {s.covered} / {s.total} 家，其中 {s.positive} 家为正</small>
          </div>{/each}
        {#if !d.flow.length}<p>
            {d.covered ? '暂无覆盖达标的行业。' : '当前窗口没有可用的主力净额数据。'}
          </p>{/if}
        <details>
          <summary>口径与局限</summary>
          <p>
            上涨占比 ≥60% 为偏强，≤40% 为偏弱。5 分钟成交速度至少翻倍且涨跌幅变化达到 0.2
            个百分点才记录。区间位置要求前 20 个交易日至少 15 个有效收盘，可超出 0–100%。高位从 80%
            起。行业同向异动按股票去重，双向触发分列。净额取行情源累计值之差，行业覆盖至少 3
            家且不少于一半，按变化绝对值列前 4。净额无法确认具体机构或持仓变化。
          </p>
        </details>
      </aside>
    </div>
  </section>{/if}
