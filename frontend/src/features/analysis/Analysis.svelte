<script lang="ts">
  import { resource } from '$lib/resource.svelte'
  import Failure from '$lib/ui/Failure.svelte'
  import type {
    Predictions,
    MarketInsight,
    DragonPicks,
    MicroCapInsight,
    ActiveCapInsight,
  } from '../../types'
  import PredictionsPanel from './PredictionsPanel.svelte'
  import MarketInsightPanel from './MarketInsightPanel.svelte'
  import Pulse from './Pulse.svelte'
  import DragonPicksPanel from './DragonPicksPanel.svelte'
  import MicroCapPanel from './MicroCapPanel.svelte'
  import ActiveCapPanel from './ActiveCapPanel.svelte'
  const predictions = resource<Predictions>(() => '/api/v1/predictions')
  const insight = resource<MarketInsight>(() => '/api/v1/market-insight', 60000)
  let expanded = $state(false)
  const dragon = resource<DragonPicks>(() => (expanded ? '/api/v1/dragon-picks' : ''))
  const micro = resource<MicroCapInsight>(() => (expanded ? '/api/v1/micro-cap' : ''))
  const active = resource<ActiveCapInsight>(() => (expanded ? '/api/v1/active-cap' : ''), 60000)
</script>

<Failure query={predictions} />
<PredictionsPanel data={predictions.data} loading={predictions.loading} />
<Failure query={insight} />
<MarketInsightPanel data={insight.data} loading={insight.loading} />
<Pulse flow={insight.data?.capital_flow} loading={insight.loading} />
<details class="moreStats" bind:open={expanded}>
  <summary>实验性指标与历史评分（未经效果验证）</summary>
  {#if expanded}
    <Failure query={dragon} /><DragonPicksPanel data={dragon.data} loading={dragon.loading} />
    <Failure query={micro} /><MicroCapPanel data={micro.data} loading={micro.loading} />
    <Failure query={active} /><ActiveCapPanel data={active.data} loading={active.loading} />
  {/if}
</details>
