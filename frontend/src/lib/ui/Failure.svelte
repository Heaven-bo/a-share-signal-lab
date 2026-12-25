<script lang="ts">
  let { query }: { query: { error: string; reload: () => void } } = $props()
</script>

{#if query.error}<div class="notice error" role="alert">
    {query.error}<button onclick={query.reload}>重试</button>
  </div>{/if}
