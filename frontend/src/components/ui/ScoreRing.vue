<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    value: number
    size?: number
    stroke?: number
    color?: string
    label?: string
    lightTrack?: boolean
    display?: string | number
    caption?: string
  }>(),
  {
    size: 104,
    stroke: 8,
    color: '#7FB2FF',
    label: 'MATCH',
    lightTrack: false,
  },
)

const r = computed(() => (props.size - props.stroke) / 2)
const c = computed(() => 2 * Math.PI * r.value)
const offset = computed(() => c.value * (1 - Math.min(100, Math.max(0, props.value)) / 100))
const track = computed(() => (props.lightTrack ? 'rgba(10,23,48,.08)' : 'rgba(255,255,255,.18)'))
const textFill = computed(() => (props.lightTrack ? '#0A1730' : '#fff'))
const labelFill = computed(() => (props.lightTrack ? '#93A1B8' : 'rgba(255,255,255,.6)'))
</script>

<template>
  <svg
    :viewBox="`0 0 ${size} ${size}`"
    :width="size"
    :height="size"
    role="img"
    :aria-label="caption || `${value}%`"
  >
    <circle
      :cx="size / 2"
      :cy="size / 2"
      :r="r"
      fill="none"
      :stroke="track"
      :stroke-width="stroke"
    />
    <circle
      :cx="size / 2"
      :cy="size / 2"
      :r="r"
      fill="none"
      :stroke="color"
      :stroke-width="stroke"
      stroke-linecap="round"
      :stroke-dasharray="c"
      :stroke-dashoffset="offset"
      :transform="`rotate(-90 ${size / 2} ${size / 2})`"
    />
    <text
      x="50%"
      y="48%"
      text-anchor="middle"
      dominant-baseline="middle"
      :fill="textFill"
      :font-size="size * 0.26"
      font-weight="600"
      letter-spacing="-1"
    >
      {{ display ?? value }}
    </text>
    <text
      x="50%"
      y="64%"
      text-anchor="middle"
      :fill="labelFill"
      :font-size="size * 0.085"
      letter-spacing="1"
    >
      {{ label }}
    </text>
  </svg>
</template>
