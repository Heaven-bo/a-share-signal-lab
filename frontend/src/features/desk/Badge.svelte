<script lang="ts">
  let { code, name }: { code: string; name: string } = $props()
</script>

<a class="badgeLink" href={'#chart/' + code}><b>{name}</b> <small>{code} ›</small></a>
