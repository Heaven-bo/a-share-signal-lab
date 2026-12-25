<script lang="ts">
  import { Button } from 'bits-ui'
  import { route } from './routes'
  import { resource } from '$lib/resource.svelte'
  import { request, describe } from '$lib/http'
  import Failure from '$lib/ui/Failure.svelte'
  import Navigation from './Navigation.svelte'
  import Brief from '$features/evidence/Brief.svelte'
  import VerifiedModels from '$features/models/VerifiedModels.svelte'
  import type { Dashboard } from '../types'
  let page = $state(route(location.hash))
  let revision = $state(0),
    busy = $state(''),
    message = $state(''),
    failed = $state(false)
  const dashboard = resource<Dashboard>(() => '/api/v1/dashboard?window=20', 60000)
  const stamp = $derived(dashboard.data?.today?.captured_at?.slice(11, 19) ?? '')
  function navigate() {
    page = route(location.hash)
    if (page === 'overview' || page === 'ladder') dashboard.reload()
    window.scrollTo(0, 0)
  }
  async function action(kind: string) {
    busy = kind
    message = ''
    failed = false
    try {
      const r = await request<{ inserted: number; days: number; failed: number; updated_rows: number }>(
        '/api/v1/' + kind,
        { method: 'POST' },
      )
      if (kind === 'backfill?days=10')
        message = '已回填 ' + r.inserted + ' 条 · ' + r.days + ' 个交易日 · 失败 ' + r.failed + ' 只'
      if (kind === 'sync-industries') message = '已更新 ' + r.updated_rows + ' 条行业数据'
      dashboard.reload()
      if (['overview', 'analysis', 'ladder', 'screen'].includes(page)) revision++
    } catch (e) {
      message = describe(e)
      failed = true
    } finally {
      busy = ''
    }
  }
</script>

<svelte:window onhashchange={navigate} />
<main>
  <header class="topbar">
    <div class="brand">
      <span class="brand-mark">∿</span>
      <div>
        <p>AShare · Signal Lab</p>
        <h1>A 股强势信号雷达</h1>
      </div>
    </div>
    <div class={['header-actions', { showTools: page === 'system' }]}>
      <div class="live-status">
        <i></i>最近快照 <span>· {dashboard.data?.meta.trade_date ?? '—'} {stamp}</span>
      </div>
      <Button.Root class="backfill" disabled={!!busy} onclick={() => action('backfill?days=10')}
        >短期回填</Button.Root
      >
      <Button.Root class="sync-industries" disabled={!!busy} onclick={() => action('sync-industries')}
        >同步行业</Button.Root
      >
      <Button.Root class="refresh" disabled={!!busy} onclick={() => action('refresh')}
        >{busy ? '处理中…' : '立即更新'}</Button.Root
      >
    </div>
  </header>
  <Navigation {page} />
  <Failure query={dashboard} />
  {#if message}<div class={['notice', { error: failed }]} role="status">{message}</div>{/if}
  {#key page + revision}
    <svelte:boundary>
      {#if page === 'overview'}
        <Brief /><VerifiedModels />
        {#if dashboard.data?.today}
          {#await import('$features/analysis/MarketStats.svelte') then view}<view.default
              data={dashboard.data}
            />{/await}
        {:else if dashboard.data}<p class="notice">{dashboard.data.meta.message}</p>{/if}
      {:else if page.startsWith('research') || page.startsWith('study/')}
        {#await import('$features/research/Research.svelte') then view}<view.default
            route={page}
          />{/await}
      {:else if page === 'lab'}
        {#await import('$features/models/ModelLab.svelte') then view}<view.default />{/await}
      {:else if page === 'cycle'}
        {#await import('$features/terminal/Cycle.svelte') then view}<view.default />{/await}
      {:else if page === 'system'}
        {#await import('$features/terminal/System.svelte') then view}<view.default />{/await}
      {:else if page === 'test'}
        {#await import('$features/terminal/Backtest.svelte') then view}<view.default />{/await}
      {:else if page === 'analysis'}
        {#await import('$features/analysis/Analysis.svelte') then view}<view.default />{/await}
      {:else}
        {#await import('$features/desk/Desk.svelte') then view}<view.default {page} />{/await}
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
