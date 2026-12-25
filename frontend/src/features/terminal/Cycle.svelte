<script lang="ts">
  import Lines from '$features/terminal/Lines.svelte'
  import type { Day, Stock } from './types'
  import { resource } from '$lib/resource.svelte'
  const time = (m: number) =>
    String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0')
  const sign = (x: number) => (x > 0 ? '+' : '') + x.toFixed(2)
  const query = resource<{ trend: Day[]; leaders: Stock[] }>(() => '/api/v1/cycle', 60000)
  const data = $derived(query.data),
    failed = $derived(query.error),
    last = $derived(data?.trend.at(-1))
</script>

<section class="lab panel">
  <p class="eyebrow">MARKET CYCLE / 近 30 个采样日</p>
  <h2>市场情绪周期</h2>
  {#if failed}<p role="alert">读取失败，已有数据可能过期</p>{/if}
  {#if !last || !data}<p>{data ? '尚无盘中采样，旧日线不参与情绪推断。' : '正在读取…'}</p>{:else}
    <p>{last.day} {time(last.m)} 北京时间 · {last.total} 家 · 每日取最后一次采样，盘中会变化</p>
    <div class="labstats">
      <div>阶段<b>{last.phase}</b></div>
      <div>情绪分<b>{last.score}</b></div>
      <div>较近期均分<b>{last.delta == null ? '—' : sign(last.delta)}</b></div>
      <div>上涨占比<b>{last.breadth}%</b></div>
    </div>
    <Lines
      dates={data.trend.map((p) => p.day)}
      lines={[
        ['情绪分', data.trend.map((p) => p.score)],
        ['上涨占比 %', data.trend.map((p) => p.breadth)],
      ]}
    />
    <details>
      <summary>每日阶段及判定规则</summary>
      <p>
        以此前 3–5 个采样日均值为基准。依次判定低于 25 为低迷，下降至少 8 分为退潮，75
        分以上为高热，提升至少 8 分为回暖，55 分以上为偏强，其余为分歧。
      </p>
      <div class="profiles">
        {#each [...data.trend].reverse() as p}<div>{p.day} · {p.phase} · {p.score}</div>{/each}
      </div>
    </details>
    <h2>板块领涨候选</h2>
    <p>
      仅统计当日向上异动，同行业至少两股触发。跟随数为首次触发后同一时段 10
      分钟内首次异动的同行业股票数，仅表示先后关系。
    </p>
    <div class="table-scroll">
      <table>
        <thead
          ><tr
            >{#each ['候选股', '行业', '得分', '首动 / 最近', '跟随数', '周期（分）', '活跃分钟数', '峰值', '分项得分'] as s}<th
                >{s}</th
              >{/each}</tr
          ></thead
        >
        <tbody
          >{#each data.leaders as s}<tr
              ><td>{s.name}<small>{s.code}</small></td><td>{s.industry}</td><td class="rise">{s.score}</td
              ><td>{time(s.first)} / {time(s.last)}</td><td>{s.following}</td><td
                >{s.periods.join(' · ')}</td
              ><td>{s.times}</td><td>{s.peak}×</td><td>{s.parts.join(' + ')}</td></tr
            >{/each}</tbody
        >
      </table>
    </div>
    {#if !data.leaders.length}<p>该日尚无符合条件的行业。</p>{/if}
    <p>
      分项依次为启动顺序（25）、跟随数（30）、覆盖周期（20）、活跃分钟数（15）、峰值倍数（10）。分数不代表上涨概率。
    </p>{/if}
</section>
