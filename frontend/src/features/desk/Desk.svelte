<script lang="ts">
  import MapView from '$features/desk/MapView.svelte'
  import Scanner from '$features/desk/Scanner.svelte'
  import Auction from '$features/desk/Auction.svelte'
  import Chart from '$features/desk/Chart.svelte'
  import Paper from '$features/desk/Paper.svelte'
  import Quality from '$features/desk/Quality.svelte'
  let { page }: { page: string } = $props()
  const [name, code] = $derived(page.split('/'))
</script>

<section class="panel lab desk">
  <p class="eyebrow">SIGNAL LAB / 主板研究</p>
  {#if name === 'chart'}<Chart code={code || ''} />{:else if name === 'heat'}<MapView
    />{:else if name === 'opening'}<Auction />{:else if name === 'paper'}<Paper
    />{:else if name === 'quality'}<Quality />{:else}<Scanner ladder={name === 'ladder'} />{/if}
</section>
