<script lang="ts">
  import Tracking from '$features/models/Tracking.svelte'
  import StockPicker from '$lib/ui/StockPicker.svelte'
  import type { Task, Result } from './types'
  import { request, describe } from '$lib/http'
  import { resource } from '$lib/resource.svelte'
  const titles = { early: '早期启动', trend: '强势延续', risk: '下跌风险', odd: '异常识别' }
  const goal: Record<Task, string> = {
    early:
      '收盘涨跌幅在 −2% 至 4% 之间（不含 4%）。观察次日开盘至第 5 日收盘能否超过同期样本中位数至少 3 个百分点。',
    trend: '收盘涨幅达到 4%。观察次日开盘至第 5 日收盘能否超过同期样本中位数至少 3 个百分点。',
    risk: '观察次日开盘后的 5 个交易日，是否有任一收盘价低于或等于开盘基准的 95%。分位越高代表模型给出的风险排序越靠前。',
    odd: '孤立森林使用近 20 日及更短窗口的日线因子，识别相对历史罕见的组合。异常程度没有涨跌方向。',
  }
  const sign = (x: number | null, unit = ' pp') =>
    x == null ? '—' : (x > 0 ? '+' : '') + x.toFixed(2) + unit
  const value = (x: number | null) => (x == null ? '缺测' : String(+x.toFixed(3)))

  let task = $state<Task>('early'),
    run = $state(0),
    code = $state(''),
    starting = $state(false),
    message = $state('')
  const query = resource<Result>(
    () => '/api/v1/lab?' + new URLSearchParams({ task, run: String(run), code }),
    (r) => (r?.busy ? 3000 : 0),
  )
  const data = $derived(query.data),
    error = $derived(message || query.error)
  const cur = $derived(data?.current),
    report = $derived(data?.report)
  function focus(c: string) {
    code = c
  }
  async function start() {
    starting = true
    message = ''
    try {
      await request('/api/v1/lab/run', { method: 'POST' })
      run = 0
      query.reload()
    } catch (e) {
      message = describe(e)
    } finally {
      starting = false
    }
  }
</script>

<section class="panel lab modelLab">
  <div class="labrow">
    <div>
      <p class="eyebrow">收盘研究 / {data?.version || '…'}</p>
      <h2>模型研究</h2>
    </div>
    <button class="chosen" disabled={!data || data.busy || starting} onclick={start}
      >{data?.busy || starting ? '计算中…' : '运行收盘研究'}</button
    >
  </div>
  {#if error}<p role="alert">
      {error}
      <button
        onclick={() => {
          message = ''
          query.reload()
        }}>重新读取</button
      >
    </p>{/if}
  <p role="status">
    {data?.busy
      ? '正在训练和核对历史记录，可离开此页。'
      : data?.status
        ? data.status.stamp.slice(0, 16).replace('T', ' ') + ' · ' + data.status.message
        : '交易日北京时间 16:00 起自动运行。重复运行会保留当天首次留档。'}
  </p>
  <nav aria-label="研究任务">
    {#each Object.keys(titles) as Task[] as k}<button
        class={k === task ? 'chosen' : ''}
        aria-pressed={task === k}
        onclick={() => (task = k)}>{titles[k]}</button
      >{/each}
  </nav>
  <p>{goal[task]}</p>
  {#if data && !cur}<article class="modelBox">
      <h3>尚无研究批次</h3>
      <p>
        先到 <a href="#research">异动研究 → 数据管理</a> 补齐日线。至少需要 30 家有效股票、200 条训练样本和
        20 个信号日，每只股票还需连续 21 日收盘数据。下载完成后可手动运行。
      </p>
      <details>
        <summary>{data.factors.length} 个因子</summary>
        <p>{data.factors.join(' · ')}</p>
      </details>
    </article>{/if}
  {#if data && cur && report}
    <div class="labrow">
      <label
        >查看批次 <select value={run} onchange={(e) => (run = Number(e.currentTarget.value))}
          ><option value={0}>最新批次</option>
          {#each data.runs as r}<option value={r.id}>{r.day} · {r.version} · #{r.id}</option
            >{/each}</select
        ></label
      >
      <span
        >{cur.day} · {cur.mode === 'live' ? '当日留档' : '历史回放'} · {cur.target
          ? '已复核至 ' + cur.target
          : '待到期或补齐行情'}</span
      >
    </div>
    <div class="modelGrid">
      <article class="modelBox">
        <h3>{task === 'odd' ? '孤立森林' : '历史滚动验证'}</h3>
        <p>{report.days} 个信号日 · {report.samples} 条训练样本</p>
        {#if report.status === 'waiting'}<p>
            样本不足。分类任务需要至少 200 条、20 个信号日、正负样本各 20 条及 3 轮有效验证。
          </p>{:else if task === 'odd'}<p>
            使用无监督模型，按当日异常程度排序，不计算分类准确率。
          </p>{:else}
          <div class="modelNums">
            <span>LightGBM AUC<b>{report.auc}</b></span><span>逻辑回归 AUC<b>{report.lr}</b></span><span
              >目标发生率<b>{report.positive}%</b></span
            >
          </div>
          <p>分组排序能力以 AUC 衡量，0.5 接近随机。历史分数不代表未来表现。</p>
          <details>
            <summary>{report.folds.length} 轮验证与主要因子</summary>
            <p>按树模型分裂增益排列 · {report.drivers?.join('、') || '无有效分裂'}</p>
            {#each report.folds as f}<p>
                {f.start} 至 {f.end}，{f.n} 条。训练标签截至 {f.labelEnd}。两模型 AUC 分别为 {f.auc} 和 {f.lr}，前
                20% 目标发生率与全组相差 {sign(f.lift)}。
              </p>{/each}
          </details>{/if}
      </article>
      {#if data.tracking}<Tracking s={data.tracking} />{/if}
    </div>
    <div class="labrow">
      <h3>{code ? '个股留档' : '分位靠前的样本'}</h3>
      <StockPicker initial={code} onPick={focus} />{#if code}<button onclick={() => focus('')}
          >查看全部</button
        >{/if}
    </div>
    <p>
      同组分位只表示排序位置。{task === 'odd'
        ? '分位越高，组合越少见。'
        : '展开查看模型依据，箭头表示因子使模型输出升高或降低。'}{!code && ' 默认展示前 10 家。'}
    </p>
    {#if !data.items.length}<p>{code ? '本批次该股票没有此类记录。' : '暂无符合条件的记录。'}</p>{/if}
    {#each data.items as r}<details class="modelRow">
        <summary
          ><strong>{r.name} {r.code === r.name ? '' : r.code}</strong><span>{r.rank.toFixed(1)} 分位</span
          ></summary
        >
        <p>
          {r.linear != null ? '逻辑回归 ' + r.linear.toFixed(1) + ' 分位 · ' : ''}<a
            href={'#chart/' + r.code}>查看日 K</a
          >
        </p>
        {#each r.effects as e}<div class="labrow">
            <span>{e.name} · {value(e.value)}</span><b
              >{e.impact > 0 ? '↑' : '↓'} {Math.abs(e.impact).toFixed(3)}</b
            >
          </div>{/each}
        <p>
          {r.ret == null
            ? '尚未到期或对应价格缺失'
            : '区间涨跌 ' +
              sign(r.ret, '%') +
              ' · 相对中位数 ' +
              sign(r.excess) +
              ' · 最大收盘浮亏 ' +
              sign(r.worst, '%')}
        </p>
        <details>
          <summary>全部因子值</summary>
          <div class="modelValues">
            {#each data.factors as k, j}<span>{k} · {value(r.values[j])}</span>{/each}
          </div>
        </details>
      </details>{/each}
    <details>
      <summary>因子覆盖率 · {data.coverage.length} 项</summary>
      <p>训练样本 / 本批次有效比例。缺测会单独保留。</p>
      <div class="modelValues">
        {#each data.coverage as k}<span>{k.name} · {k.train}% / {k.current}%</span>{/each}
      </div>
    </details>
    <p>
      批次 #{cur.id} · {cur.version} · {cur.created.slice(0, 16).replace('T', ' ')} · {cur.revision.slice(
        0,
        8,
      )}
    </p>
  {/if}
  <details>
    <summary>数据和验证口径</summary>
    <p>
      使用最近最多 250 个交易日的日线样本，每日固定种子随机抽取至多 200
      家。分钟和行业因子只用当时留存的记录。缺少长期历史、停牌、未复权和行业覆盖变化都可能影响结果。
    </p>
    <p>
      标签从次日开盘到第 5 日收盘，剔除开盘绝对跳空达到 9.97%
      或期间缺价的样本。按日期分组滚动验证，训练标签早于验证期。先按日计算前 20%
      和同组整体的发生率差，再等权汇总。pp 表示百分点。
    </p>
    <p>
      因子贡献为树模型原始输出的变化，缺测也可能影响模型分支。未模拟费用和实际成交。研究结果不会触发交易。
    </p>
  </details>
</section>
