<script lang="ts">
  import Failure from '$lib/ui/Failure.svelte'
  import type { StudyData } from './types'
  import { untrack } from 'svelte'
  import { resource } from '$lib/resource.svelte'
  const time = (m: number) =>
    String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0')
  const pct = (v: number | null, unit = '%') =>
    v == null ? '—' : (v > 0 ? '+' : '') + v.toFixed(2) + unit
  const kinds = { early: '早期上冲', low: '低位上冲', up: '全部上冲', down: '全部下挫', high: '高位下挫' }
  let { w, code, initial }: { w: number; code: string; initial: string } = $props()

  let kind = $state(untrack(() => initial || 'early')),
    phase = $state('')
  const query = resource<StudyData>(
    () => '/api/v1/study?' + new URLSearchParams({ w: String(w), code, kind, phase }),
  )
  const data = $derived(query.data),
    error = $derived(query.error)
</script>

<div class="study">
  <h3>信号验证 · {code || '全市场'} · {w} 分钟</h3>
  <nav>
    {#each Object.entries(kinds) as [k, title]}<button
        class={k === kind ? 'chosen' : ''}
        onclick={() => (kind = k)}>{title}</button
      >{/each}
  </nav>
  <div class="labrow">
    <label
      >触发时的市场 <select value={phase} onchange={(e) => (phase = e.currentTarget.value)}
        ><option value="">全部</option>{#each ['偏强', '分化', '偏弱', '未知'] as x}<option>{x}</option
          >{/each}</select
      ></label
    >
  </div>
  <p>
    按股票、交易日、周期和方向只计首次。统一从次日开盘观察到指定日收盘。先在每天内取平均，再按信号日等权汇总。T+1
    仅作日内观察。
  </p>
  {#if error}<Failure {query} />{:else if !data}<p>正在核对交易日、开收盘价和对照组…</p>{:else}
    <p>
      最近 {data.sampleDays} 个采样日 · {data.noCalendar} 日缺日历 · 上证指数截至 {data.benchmark ||
        '待同步'}
    </p>
    <div class="studyCards">
      {#each data.results as r}<article>
          <strong>T+{r.h} · {r.raw.days} 日 / {r.raw.n} 条</strong> <b>{pct(r.raw.mean)}</b>
          <div>上涨占比 {r.positive.mean == null ? '—' : r.positive.mean + '%'}</div>
          <div>平均最大浮亏 {pct(r.adverse.mean)}（{r.adverse.n} 条）</div>
          <div>较上证 {pct(r.index.mean, ' pp')}（{r.index.n} 条）</div>
          <div>较同行 {pct(r.sector.mean, ' pp')}（{r.sector.n} 条）</div>
          <p>
            {r.index.days < 20
              ? '指数匹配不足 20 日，暂不比较趋势'
              : '较上证前 10 日 → 近 10 日 ' +
                pct(r.index.prior, ' pp') +
                ' → ' +
                pct(r.index.recent, ' pp')}
          </p>
          <small>待到期 {r.pending} · 缺价 {r.missing} · 极端开盘 {r.limit}</small>
        </article>{/each}
    </div>
    <details>
      <summary>核对 T+3 样本和计算规则</summary>
      <p>
        早期上冲要求首动日涨跌幅在 [−2%, 4%)，其中区间位置 ≤35% 为低位。下挫位置 ≥80% 为高位。上涨占比
        ≥60% 为偏强，≤40% 为偏弱。上证和同行均使用相同起止时间，同行按当日保存的行业排除自身，至少 3
        家。没有同期成分就留空。最大浮亏按区间内最低收盘相对次日开盘计算，最低为盈利时记
        0，缺中间收盘则该项跳过。pp 为百分点。
      </p>
      <p>
        仅使用有成交的未复权日线或收盘快照，次日开盘相对信号日收盘绝对变化 ≥9.97%（ST
        ≥4.97%）剔除。停牌不顺延。未扣费用，除权、缺失和成交限制会影响结果。
      </p>
      {#each data.examples as x}<p>
          <a href={'#chart/' + x.code}>{x.name}</a> · {x.day}
          {time(x.m)} · {x.entry} 开 {x.open} → {x.target} 收 {x.close} · {pct(x.ret)}
        </p>{/each}
      {#if !data.examples.length}<p>暂无完整样本。</p>{/if}
    </details>
  {/if}
</div>
