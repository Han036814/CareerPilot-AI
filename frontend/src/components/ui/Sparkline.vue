<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    data: number[]
    color?: string
    width?: number
    height?: number
  }>(),
  {
    color: '#2456F6',
    width: 96,
    height: 38,
  },
)

const path = computed(() => {
  const pts = props.data.length ? props.data : [0]
  const max = Math.max(...pts, 1)
  const min = Math.min(...pts, 0)
  const span = Math.max(max - min, 1)
  const n = pts.length
  return pts
    .map((v, i) => {
      const x = n <= 1 ? props.width / 2 : (i / (n - 1)) * props.width
      const y = props.height - ((v - min) / span) * (props.height - 4) - 2
      return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`
    })
    .join(' ')
})
</script>

<template>
  <svg class="kpi-spark" :viewBox="`0 0 ${width} ${height}`" :width="width" :height="height" aria-hidden="true">
    <path :d="path" fill="none" :stroke="color" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
  </svg>
</template>
