<script lang="ts">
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
  function navigate() {
    page = route(location.hash)
    message = ''
    window.scrollTo(0, 0)
  }
  function openStock(code: string) {
    const target = '#research/' + code
    if (location.hash === target) {
      revision++
      navigate()
    } else location.hash = target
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
<Navigation {page} />
<main>
  <header class="topbar">
    <h1><span class="compactMark"><Icon name="mark" /></span>{title}</h1>
    <div class="toolbar">
      <Tools {openStock} />
      <Button.Root
        class="refresh"
        aria-label="立即更新"
        title="立即更新行情"
        disabled={!!busy}
        onclick={() => action('refresh')}
        ><Icon name="refresh" size={17} /><span>{busy ? '处理中…' : '立即更新'}</span></Button.Root
      >
    </div>
  </header>
  {#if page === 'system'}<div class="panel actions">
      <strong>数据维护</strong>
      <Button.Root disabled={!!busy} onclick={() => action('backfill?days=10')}>短期回填</Button.Root>
      <Button.Root disabled={!!busy} onclick={() => action('sync-industries')}>同步行业</Button.Root>
    </div>{/if}
  {#if message}<div class={['notice', { error: failed }]} role="status">{message}</div>{/if}
  {#key page + revision}
    <svelte:boundary>
      {#if page === 'overview'}
        <Overview />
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
      {:else if page === 'test'}
        {#await import('$features/terminal/Backtest.svelte')}<div class="loading" role="status">
            正在载入…
          </div>{:then view}<view.default />{/await}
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
