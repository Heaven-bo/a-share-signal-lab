<script lang="ts">
  import { remember } from '../recent'
  import { Combobox } from 'bits-ui'
  import { resource } from '../resource.svelte'
  import { candidates, normalize, type Stock } from '../symbols'
  let {
    initial = '',
    identity = $bindable(),
    inline = false,
    actionLabel = '查档案',
    onPick,
    onEdit,
  }: {
    initial?: string
    identity?: Stock
    inline?: boolean
    actionLabel?: string
    onPick?: (value: string) => void
    onEdit?: () => void
  } = $props()
  const stocks = resource<Stock[]>(() => '/api/v1/symbols', 120000)
  let input = $state(''),
    selected = $state(''),
    open = $state(false)
  $effect(() => {
    input = initial
    selected = initial
  })
  $effect(() => {
    identity = initial ? stocks.data?.find((s) => s.code === initial) : undefined
  })
  const options = $derived(candidates(stocks.data ?? [], input))
  const q = $derived(normalize(input))
  const code = $derived(/^\d{6}$/.test(q) ? q : (options[0]?.code ?? ''))
  function choose(value: string) {
    if (!value) return
    input = selected = value
    open = false
    remember(
      value,
      stocks.data?.find((s) => s.code === value),
    )
    onEdit?.()
    onPick?.(value)
  }
</script>

<div class="picker">
  <input type="hidden" name="code" value={code} />
  <Combobox.Root
    type="single"
    bind:open
    inputValue={input}
    value={selected}
    onValueChange={choose}
    allowDeselect={false}
  >
    <Combobox.Input
      onfocus={(e) => {
        if (selected) e.currentTarget.select()
      }}
      aria-label="股票名称或代码"
      placeholder="名称或代码，如 生益"
      autocomplete="off"
      maxlength={24}
      oninput={(e) => {
        input = e.currentTarget.value
        open = !!input
        selected = ''
        onEdit?.()
      }}
      onkeydown={(e) => {
        if (!e.isComposing && e.key === 'Enter' && (!open || !options.length)) {
          e.preventDefault()
          choose(code)
        }
      }}
    />
    <Combobox.Portal disabled={inline}>
      <Combobox.Content class="stockOptions" sideOffset={4} align="start">
        {#each options as stock (stock.code)}
          <Combobox.Item value={stock.code} label={stock.code}
            ><span><strong>{stock.name}</strong> {stock.code}</span><small>{stock.industry ?? ''}</small
            ></Combobox.Item
          >
        {:else}
          <span
            >{stocks.error
              ? '股票池不可用，可输入代码'
              : stocks.loading
                ? '读取中…'
                : input
                  ? '未找到匹配股票'
                  : '输入名称或代码'}</span
          >
        {/each}
      </Combobox.Content>
    </Combobox.Portal>
  </Combobox.Root>
  {#if onPick}<button type="button" disabled={!code} onclick={() => choose(code)}>{actionLabel}</button>
  {:else if code}<small>{options[0]?.code === code ? options[0].name : ''} {code}</small>{/if}
</div>
