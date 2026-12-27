<script setup lang="ts">
const PATHS = {
  search: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14Zm5 12 4.5 4.5',
  play: 'M8 5.2v13.6L19 12 8 5.2Z',
  pause: 'M8.5 5.5v13M15.5 5.5v13',
  chevron: 'm6 9.5 6 6 6-6',
  close: 'm6 6 12 12M18 6 6 18',
  external: 'M14 5h5v5M19 5l-8.5 8.5M17 14v4a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1h4',
  swap: 'M4 8.5h14m-3.5-3.5L18 8.5 14.5 12M20 15.5H6M9.5 12 6 15.5 9.5 19',
  refresh: 'M19.5 12a7.5 7.5 0 1 1-2.2-5.3L19.5 9M19.5 4.5V9H15',
  sliders: 'M4 7h9m4 0h3M4 17h3m4 0h9M15 4.7v4.6M9 14.7v4.6',
  bookmark: 'M7 4.5h10a.8.8 0 0 1 .8.8V20L12 15.8 6.200 20V5.300a.8.8 0 0 1 .8-.8Z',
  next: 'M6 6v12l8.500-6L6 6ZM18 6v12',
  previous: 'M18 6v12l-8.500-6L18 6ZM6 6v12',
  chain: 'M4 7h11M4 12h7M4 17h7M15 12v7l5.500-3.500L15 12Z',
  volume: 'M4 9.500v5h3.500L12 18.500v-13L7.500 9.500H4ZM15.500 9a4.200 4.200 0 0 1 0 6M18 6.500a7.700 7.700 0 0 1 0 11',
  muted: 'M4 9.500v5h3.500L12 18.500v-13L7.500 9.500H4ZM16 9.500l5 5m0-5-5 5',
  copy: 'M9 9h9.500v10.500H9V9ZM15 9V4.500H5.500V15H9',
  download: 'M12 4.500v10m-4-4 4 4 4-4M5 19h14',
  trash: 'M5 7h14M10 7V4.500h4V7m-7.500 0 1 12.500h9l1-12.500M10.500 11v5m3-5v5',
  user: 'M12 4.200a3.800 3.800 0 1 0 0 7.600 3.800 3.800 0 0 0 0-7.600ZM4.800 19.800c.6-3.600 3.500-5.600 7.200-5.600s6.600 2 7.200 5.600',
  playlist: 'M4 6.500h11M4 11.500h7M4 16.500h6M17 11v7m-3.500-3.500h7',
  full: 'M4 5.500h16v13H4v-13ZM10 9.200v5.600l4.800-2.800L10 9.200Z',
  book: 'M12 6.500C10 5 7 4.700 4 5v13.500c3-.3 6 0 8 1.500 2-1.500 5-1.800 8-1.500V5c-3-.3-6 0-8 1.500Zm0 0V20',
  plus: 'M12 5v14M5 12h14',
  heart: 'M12 19.500S4.500 15 4.500 9.600A3.900 3.900 0 0 1 12 8a3.900 3.900 0 0 1 7.500 1.600C19.500 15 12 19.500 12 19.500Z',
  like: 'M7.500 11v8.500h-3V11h3Zm0 0 3.800-7a2 2 0 0 1 2.200 2.300L13 9.500h5a1.800 1.800 0 0 1 1.800 2.200l-1.300 6.200a2 2 0 0 1-2 1.600h-9',
  dislike: 'M16.500 13V4.500h3V13h-3Zm0 0-3.800 7a2 2 0 0 1-2.200-2.300l.500-3.200H6a1.800 1.800 0 0 1-1.800-2.200l1.300-6.200a2 2 0 0 1 2-1.600h9',
  infinite: 'M12 12c-2-2.700-3.500-4-5.300-4a4 4 0 0 0 0 8c1.800 0 3.300-1.300 5.300-4Zm0 0c2 2.700 3.500 4 5.300 4a4 4 0 0 0 0-8c-1.800 0-3.300 1.300-5.300 4Z',
  window: 'M4 5.500h16v13H4v-13Zm8.500 6.500H20v6.500h-7.500V12Z',
  share: 'M12 14.500V4m0 0L8.500 7.500M12 4l3.500 3.500M6 11v8.500h12V11',
  clock: 'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16Zm0 3.500V12l3 2',
  check: 'm5 12.500 4.500 4.500L19 7.500',
} as const
const FILLED = ['play', 'next', 'previous']

defineProps<{ name: keyof typeof PATHS; size?: number; filled?: boolean }>()
</script>

<template>
  <svg
    :width="size ?? 20"
    :height="size ?? 20"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.8"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <path :d="PATHS[name]" :fill="filled || FILLED.includes(name) ? 'currentColor' : 'none'" />
  </svg>
</template>
