<script lang="ts">
  import { Dialog } from 'bits-ui'
  import { routes } from './routes'
  import Icon from './Icon.svelte'
  let { page }: { page: string } = $props()
  let open = $state(false)
  const active = $derived(page.startsWith('study/') ? 'research' : page.split('/')[0])
  const groups = [
    ['市场', 'overview', 'watch', 'research', 'heat', 'ladder', 'opening', 'cycle'],
    ['研究与模拟', 'screen', 'chart', 'test', 'paper', 'lab', 'analysis'],
    ['管理', 'history', 'quality', 'system'],
  ]
  let compact = $state(false)
  try {
    compact = localStorage.getItem('radar-nav') === 'compact'
  } catch {}
  function toggle() {
    compact = !compact
    try {
      localStorage.setItem('radar-nav', compact ? 'compact' : 'full')
    } catch {}
  }
  $effect(() => {
    void page
    open = false
  })
</script>

{#snippet link(id: string)}
  <a
    href={'#' + id}
    title={routes[id as keyof typeof routes]}
    aria-current={active === id ? 'page' : undefined}
    onclick={() => (open = false)}><Icon name={id} /><span>{routes[id as keyof typeof routes]}</span></a
  >
{/snippet}
{#snippet all()}
  {#each groups as group}
    <section>
      <h3>{group[0]}</h3>
      <div>
        {#each group.slice(1) as id}{@render link(id)}{/each}
      </div>
    </section>
  {/each}
{/snippet}
<aside class={['sidebar', { compact }]}>
  <a href="#overview" class="brand" aria-label="信号雷达首页"
    ><span><Icon name="mark" size={26} /></span>
    <div>信号雷达<small>A-SHARE LAB</small></div></a
  >
  <button
    class="collapse"
    aria-label={compact ? '展开导航' : '收起导航'}
    title={compact ? '展开导航' : '收起导航'}
    onclick={toggle}><Icon name="menu" size={17} /></button
  >
  <nav aria-label="功能导航">{@render all()}</nav>
</aside>
<Dialog.Root bind:open>
  <nav class="mobilebar" aria-label="快捷导航">
    {#each ['overview', 'research', 'heat', 'screen'] as id}{@render link(id)}{/each}
    <Dialog.Trigger
      class={['moreButton', { secondary: !['overview', 'research', 'heat', 'screen'].includes(active) }]}
      ><Icon name="more" />更多</Dialog.Trigger
    >
  </nav>
  <Dialog.Portal>
    <Dialog.Overlay class="menuShade" />
    <Dialog.Content class="moreMenu">
      <header>
        <Dialog.Title>全部功能</Dialog.Title><Dialog.Close aria-label="关闭"
          ><Icon name="close" /></Dialog.Close
        >
      </header>
      <Dialog.Description class="sr">切换研究页面</Dialog.Description>
      <nav>{@render all()}</nav>
    </Dialog.Content>
  </Dialog.Portal>
</Dialog.Root>
