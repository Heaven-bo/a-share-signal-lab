<script lang="ts">
  import Icon from '../../app/Icon.svelte'
  import { remember } from '../recent'
  import type { Stock } from '../symbols'
  let { code, view, stock }: { code: string; view: 'chart' | 'research'; stock?: Stock } = $props()
  $effect(() => {
    if (code) remember(code, stock)
  })
</script>

<div class="stockIdentity">
  <div>
    <strong>{stock?.name || '个股档案'}</strong><span>当前个股 · {code}</span>{#if stock?.industry}<small
        >{stock.industry}</small
      >{/if}
  </div>
  <div class="stockShortcuts">
    {#if view === 'chart'}<a href={'#research/' + code}><Icon name="research" size={16} />查看异动</a
      >{:else}<a href={'#chart/' + code}><Icon name="chart" size={16} />查看日 K</a>{/if}
    <a href={'#test/' + code}><Icon name="test" size={16} />策略回测</a>
  </div>
</div>
