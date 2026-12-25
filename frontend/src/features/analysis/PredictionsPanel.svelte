<script lang="ts">
  import type { Predictions } from '../../types'
  let { data, loading }: { data: Predictions | null; loading: boolean } = $props()
  const m = $derived(data?.metrics)
</script>

<section class="lab panel">
  <h2>模型验证 · 收盘涨超 5% 后的次日涨跌</h2>
  {#if loading}<p>正在按交易日滚动验证…</p>{:else if m}
    <p>
      {m.sample_count} 条样本 · {m.folds} 折有效验证 · 训练标签早于验证起点 · 基线始终猜训练期多数类别
    </p>
    <div class="labstats">
      <div>历史上涨率<b>{(100 * m.positive_rate).toFixed(1)}%</b></div>
      <div>验证准确率<b>{(100 * m.cv_accuracy_mean).toFixed(1)}%</b></div>
      <div>基线准确率<b>{(100 * m.baseline).toFixed(1)}%</b></div>
      <div>验证 AUC<b>{m.cv_auc_mean}</b></div>
    </div>
  {:else}<p>{data?.meta.message || '暂无可用模型验证结果'}</p>{/if}
</section>
