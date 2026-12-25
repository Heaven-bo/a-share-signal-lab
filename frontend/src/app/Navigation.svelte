<script lang="ts">
  import { Dialog } from 'bits-ui'
  import { routes } from './routes'
  let { page }: { page: string } = $props()
  let open = $state(false)
  const active = $derived(page.startsWith('study/') ? 'research' : page.split('/')[0])
  $effect(() => {
    void page
    open = false
  })
</script>

{#snippet links(count = Object.keys(routes).length)}
  {#each Object.entries(routes).slice(0, count) as [id, label] (id)}
    <a href={'#' + id} aria-current={active === id ? 'page' : undefined} onclick={() => (open = false)}
      >{label}</a
    >
  {/each}
{/snippet}
<nav class="routebar" aria-label="功能导航">{@render links()}</nav>
<Dialog.Root bind:open>
  <nav class="mobilebar" aria-label="快捷导航">
    {@render links(4)}<Dialog.Trigger>更多</Dialog.Trigger>
  </nav>
  <Dialog.Portal>
    <Dialog.Overlay class="menuShade" />
    <Dialog.Content class="moreMenu">
      <div>
        <header><Dialog.Title>全部功能</Dialog.Title><Dialog.Close>关闭</Dialog.Close></header>
        <Dialog.Description class="sr">切换研究页面</Dialog.Description>
        <nav>{@render links()}</nav>
      </div>
    </Dialog.Content>
  </Dialog.Portal>
</Dialog.Root>
