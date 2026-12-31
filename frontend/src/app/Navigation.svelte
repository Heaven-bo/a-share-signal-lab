<script lang="ts">
  import { Dialog } from 'bits-ui'
  import { routes } from './routes'
  import Icon from './Icon.svelte'
  let { page }: { page: string } = $props()
  let open = $state(false)
  const active = $derived(page.startsWith('study/') ? 'research' : page.split('/')[0])
  const groups = [
    ['行情监测', 'overview', 'research', 'heat', 'ladder', 'opening', 'cycle'],
    ['选股与研究', 'screen', 'chart', 'lab', 'analysis', 'test', 'paper'],
    ['系统', 'quality', 'system'],
  ]
  $effect(() => {
    void page
    open = false
  })
</script>

{#snippet link(id: string)}
  <a href={'#' + id} aria-current={active === id ? 'page' : undefined} onclick={() => (open = false)}
    ><Icon name={id} />{routes[id as keyof typeof routes]}</a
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
<aside class="sidebar">
  <a href="#overview" class="brand" aria-label="信号雷达首页"
    ><span><Icon name="mark" size={26} /></span>
    <div>信号雷达<small>A-SHARE LAB</small></div></a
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
