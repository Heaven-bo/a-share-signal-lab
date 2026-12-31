<script lang="ts">
  import { onDestroy, tick } from 'svelte'
  import { Button } from 'bits-ui'
  import { route, routes } from './routes'
  import Tools from './Tools.svelte'
  import Icon from './Icon.svelte'
  import Overview from './Overview.svelte'
  import { request, describe } from '$lib/http'

  import Navigation from './Navigation.svelte'

  let page = $state(route(location.hash))
  let revision = $state(0),
    busy = $state(''),
    message = $state(''),
    failed = $state(false)
  const title = $derived(
    page.startsWith('study/') ? '信号验证' : routes[page.split('/')[0] as keyof typeof routes],
  )
  let heading: HTMLHeadingElement
  let timer: number | undefined
  onDestroy(() => clearTimeout(timer))
  function navigate() {
    page = route(location.hash)
    message = ''
    window.scrollTo(0, 0)
    void tick().then(() => heading?.focus({ preventScroll: true }))
  }
  function openStock(code: string) {
    const target = '#research/' + code
    if (location.hash === target) {
      revision++
      navigate()
    } else location.hash = target
  }
  async function action(kind: string) {
    clearTimeout(timer)
    busy = kind
    message = ''
    failed = false
    try {
      const r = await request<{
        status?: string
        reason?: string
        captured_at?: string
        inserted: number
        days: number
        failed: number
        updated_rows: number
      }>('/api/v1/' + kind, { method: 'POST' })
      if (kind === 'backfill?days=10')
        message = '已回填 ' + r.inserted + ' 条 · ' + r.days + ' 个交易日 · 失败 ' + r.failed + ' 只'
      if (kind === 'sync-industries') message = '已更新 ' + r.updated_rows + ' 条行业数据'

      if (kind === 'refresh') {
        message =
          r.status === 'skipped'
            ? r.reason || '正在采集，请稍候'
            : '行情已更新' + (r.captured_at ? ' · ' + r.captured_at.slice(11, 19) : '')
        timer = window.setTimeout(() => (message = ''), 3800)
      }
      window.dispatchEvent(new Event('radar:refresh'))
    } catch (e) {
      message = describe(e)
      failed = true
    } finally {
      busy = ''
    }
  }
</script>

<svelte:window onhashchange={navigate} />
<svelte:head><title>{title} · 信号雷达</title></svelte:head>
<a
  class="skip"
  href="#main"
  onclick={(e) => {
    e.preventDefault()
    heading?.focus()
  }}>跳到主内容</a
>
<Navigation {page} />
<main>
  <header class="topbar">
    <h1 tabindex="-1" bind:this={heading}>
      <span class="compactMark"><Icon name="mark" /></span>{title}
    </h1>
    <div class="toolbar">
      <Tools {openStock} />
      <Button.Root
        class="refresh"
        aria-label="立即更新"
        aria-busy={busy === 'refresh'}
        title="立即更新行情"
        disabled={!!busy}
        onclick={() => action('refresh')}
        ><Icon name="refresh" size={17} /><span>{busy === 'refresh' ? '更新中…' : '刷新行情'}</span
        ></Button.Root
      >
    </div>
  </header>
  {#if message}<div class={['notice', 'feedback', { error: failed }]} role="status">
      <span>{message}</span><button aria-label="关闭提示" onclick={() => (message = '')}
        ><Icon name="close" size={16} /></button
      >
    </div>{/if}
  {#key page + revision}
    <svelte:boundary>
      {#if page === 'overview'}
        <Overview />
      {:else if page === 'history'}
        {#await import('$features/research/History.svelte')}<p role="status">读取任务…</p>{:then view}<div
            class="panel lab tasks"
          >
            <view.default />
          </div>{/await}
        <details class="panel maintenance">
          <summary>其他维护工具{busy && busy !== 'refresh' ? ' · 处理中…' : ''}</summary>
          <p>短期回填更新近 10 个交易日的行情快照。历史日线补齐运行时，请避免同时启动短期回填。</p>
          <div class="actions">
            <Button.Root disabled={!!busy} onclick={() => action('backfill?days=10')}
              >短期回填</Button.Root
            >
            <Button.Root disabled={!!busy} onclick={() => action('sync-industries')}>同步行业</Button.Root
            ><a href="#quality">查看数据质量 →</a>
          </div>
        </details>
      {:else if page === 'watch'}
        {#await import('$features/research/Watch.svelte')}<p role="status">
            读取自选…
          </p>{:then view}<view.default />{/await}
      {:else if page.startsWith('research') || page.startsWith('study/')}
        {#await import('$features/research/Research.svelte')}<div class="loading" role="status">
            正在载入…
          </div>{:then view}<view.default route={page} />{/await}
      {:else if page === 'lab'}
        {#await import('$features/models/ModelLab.svelte')}<div class="loading" role="status">
            正在载入…
          </div>{:then view}<view.default />{/await}
      {:else if page === 'cycle'}
        {#await import('$features/terminal/Cycle.svelte')}<div class="loading" role="status">
            正在载入…
          </div>{:then view}<view.default />{/await}
      {:else if page === 'system'}
        {#await import('$features/terminal/System.svelte')}<div class="loading" role="status">
            正在载入…
          </div>{:then view}<view.default />{/await}
      {:else if page.split('/')[0] === 'test'}
        {#await import('$features/terminal/Backtest.svelte')}<div class="loading" role="status">
            正在载入…
          </div>{:then view}<view.default code={page.split('/')[1] || ''} />{/await}
      {:else if page === 'analysis'}
        {#await import('$features/analysis/Analysis.svelte')}<div class="loading" role="status">
            正在载入…
          </div>{:then view}<view.default />{/await}
      {:else}
        {#await import('$features/desk/Desk.svelte')}<div class="loading" role="status">
            正在载入…
          </div>{:then view}<view.default {page} />{/await}
      {/if}
      {#snippet failed(error, reset)}
        <div role="alert" class="notice error">
          页面加载失败，请刷新或重试。<button onclick={reset}>重试</button>
        </div>
      {/snippet}
    </svelte:boundary>
  {/key}
  <footer>数据范围为沪深主板。盘中数据会变化，本工具仅供研究与复盘。</footer>
</main>
