<script lang="ts">
  let { name, size = 19 }: { name: string; size?: number } = $props()
  const paths: Record<string, string> = {
    watch: 'M12 2l3 6.5 7 1-5 5 1.2 7-6.2-3.4-6.2 3.4 1.2-7-5-5 7-1z',
    history: 'M4 5a8 3 0 1 0 16 0 8 3 0 1 0-16 0v14a8 3 0 0 0 16 0V5M4 12a8 3 0 0 0 16 0',
    back: 'M14 5l-7 7 7 7',
    time: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2',
    menu: 'M3 4h18v16H3z M9 4v16',
    overview: 'M3 3h7v9H3z M14 3h7v5h-7z M3 16h7v5H3z M14 12h7v9h-7z',
    research: 'M2 12h5l3-8 4 16 3-8h5',
    heat: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z M16 16l3 3m0-3-3 3',
    screen: 'M3 4h18l-7 9v6l-4 2v-8z',
    chart: 'M6 2v4m-2 0h4v10H4z M6 16v5 M17 3v6m-2 0h4v9h-4z M17 18v4',
    ladder: 'M3 20V14h6V9h6V4h6v16z',
    opening: 'M2 16h20M4 20h16 M6 16a6 6 0 0 1 12 0M12 2v4M4 6l2 2M20 6l-2 2',
    cycle: 'M4 9a8 8 0 0 1 14-3l2 3m0-5v5h-5 M20 15a8 8 0 0 1-14 3l-2-3m0 5v-5h5',
    lab: 'M9 3h6 M10 3v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3 M8 14h8',
    analysis: 'M3 3v18h18M7 16v-4m5 4V5m5 11V9',
    test: 'M3 4v6h6 M3 10a9 9 0 1 1 1 7 M12 7v5l3 2',
    paper: 'M20 7V4H5a2 2 0 0 0 0 4h16v12H5a2 2 0 0 1-2-2V6 M21 12h-5v4h5',
    quality: 'M12 2 4 5v6q0 7 8 11 8-4 8-11V5z M8 12l3 3 5-6',
    system: 'M12 2 2 7l10 5 10-5z M2 12l10 5 10-5 M2 17l10 5 10-5',
    more: 'M4 12h.1m7.9 0h.1m7.9 0h.1',
    light:
      'M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
    dark: 'M20.5 14A9 9 0 0 1 10 3.5 9 9 0 1 0 20.5 14z',
    auto: 'M3 4h18v13H3z M12 17v3m-4 0h8',
    close: 'M5 5l14 14M5 19 19 5',
    search: 'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0M15 15l6 6',
    refresh: 'M20 4v6h-6M4 20v-6h6M4.5 9a8 8 0 0 1 14-2L20 10M4 14l1.5 3a8 8 0 0 0 14-2',
    forward: 'M5 12h14m-6-6 6 6-6 6',
    mark: 'M2 13h5l3-9 4 16 3-10 2 3h3',
    up: 'M3 18l7-7 4 3 7-8m-6 0h6v6',
  }
</script>

<svg
  aria-hidden="true"
  width={size}
  height={size}
  viewBox="0 0 24 24"
  fill="none"
  stroke="currentColor"
  stroke-linecap="round"
  stroke-linejoin="round"
  stroke-width={name === 'more' ? 4 : name === 'mark' ? 2.5 : 1.7}><path d={paths[name]} /></svg
>
