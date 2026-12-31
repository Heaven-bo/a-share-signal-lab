<script lang="ts">
  import { Dialog } from 'bits-ui'
  import { onMount } from 'svelte'
  import StockPicker from '$lib/ui/StockPicker.svelte'
  import Icon from './Icon.svelte'
  let { openStock }: { openStock: (code: string) => void } = $props()
  let search = $state(false)
  const modes = [
    ['light', '浅色'],
    ['dark', '深色'],
    ['auto', '跟随系统'],
  ]
  let mode = $state(document.documentElement.dataset.mode || 'auto')
  function apply(value: string) {
    mode = value
    const dark =
      value === 'dark' || (value === 'auto' && matchMedia('(prefers-color-scheme: dark)').matches)
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    document.documentElement.dataset.mode = value
    document
      .querySelector('meta[name="theme-color"]')
      ?.setAttribute('content', dark ? '#10161f' : '#f5f7fa')
  }
  onMount(() => {
    const media = matchMedia('(prefers-color-scheme: dark)')
    const update = () => apply(mode)
    update()
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  })
  function choose(value: string) {
    apply(value)
    try {
      localStorage.setItem('radar-theme', value)
    } catch {
      /* session-only in private mode */
    }
  }
  function shortcut(e: KeyboardEvent) {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault()
      if (!document.querySelector('.moreMenu')) search = !search
    }
  }
</script>

<svelte:window onkeydown={shortcut} />
<Dialog.Root bind:open={search}>
  <Dialog.Trigger class="quickSearch" aria-label="搜索股票" title="搜索股票"
    ><Icon name="search" /><span>股票名称或代码</span><kbd
      >{navigator.platform.includes('Mac') ? '⌘' : 'Ctrl'} K</kbd
    ></Dialog.Trigger
  >
  <Dialog.Portal>
    <Dialog.Overlay class="menuShade" />
    <Dialog.Content
      class="finder"
      onOpenAutoFocus={(e) => {
        e.preventDefault()
        document.querySelector<HTMLInputElement>('.finder input[role=combobox]')?.focus()
      }}
    >
      <header>
        <Dialog.Title>搜索股票</Dialog.Title><Dialog.Close aria-label="关闭"
          ><Icon name="close" /></Dialog.Close
        >
      </header>
      <Dialog.Description>按名称或六位代码打开个股档案</Dialog.Description>
      <StockPicker
        inline
        onPick={(code) => {
          search = false
          openStock(code)
        }}
      />
    </Dialog.Content>
  </Dialog.Portal>
</Dialog.Root>
<div class="themeSwitch" role="group" aria-label="主题">
  {#each modes as [key, label]}<button
      title={label}
      aria-label={label}
      aria-pressed={mode === key}
      onclick={() => choose(key)}><Icon name={key} size={17} /></button
    >{/each}
</div>
