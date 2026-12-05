<script setup lang="ts">
import { computed } from 'vue'
import type { ModelStatus, ModelDelegate, FacialMetricSnapshot } from '@/composables/useBehaviorMonitor'
import { buildBehaviorDashboardView } from '@/utils/behaviorDashboard'

const props = withDefaults(
  defineProps<{
    cameraOn: boolean
    cameraError?: string | null
    modelStatus: ModelStatus
    modelError?: string | null
    modelDelegate?: ModelDelegate | null
    faceDetected: boolean
    framesProcessed: number
    headPitchDeg: number | null
    headYawDeg: number | null
    lookDownRatio: number
    headShakeCount: number
    handRatio: number
    gestureChangeCount: number
    facial: FacialMetricSnapshot | null
    /** Tighter spacing for sidebar monitor card */
    compact?: boolean
  }>(),
  { compact: false },
)

const view = computed(() =>
  buildBehaviorDashboardView({
    cameraOn: props.cameraOn,
    cameraError: props.cameraError,
    modelStatus: props.modelStatus,
    modelError: props.modelError,
    modelDelegate: props.modelDelegate ?? null,
    faceDetected: props.faceDetected,
    framesProcessed: props.framesProcessed,
    headPitchDeg: props.headPitchDeg,
    headYawDeg: props.headYawDeg,
    lookDownRatio: props.lookDownRatio,
    headShakeCount: props.headShakeCount,
    handRatio: props.handRatio,
    gestureChangeCount: props.gestureChangeCount,
    facial: props.facial,
  }),
)

const toneClass = computed(() => {
  const tone = view.value.deviceStatus.tone
  if (tone === 'ok') return 'tone-ok'
  if (tone === 'warn') return 'tone-warn'
  if (tone === 'danger') return 'tone-danger'
  return 'tone-muted'
})

</script>

<template>
  <div class="behavior-dashboard" :class="{ compact }">
    <div class="dash-title tiny faint">实时行为仪表盘</div>

    <div class="dash-status" :class="toneClass">
      <span class="dash-status-label">设备状态</span>
      <span class="dash-status-text">{{ view.deviceStatus.label }}</span>
    </div>

    <div class="dash-grid">
      <div class="dash-block">
        <div class="dash-block-title">头部行为</div>
        <div class="list-row dash-row">
          <span class="badge">Pitch</span>
          <span class="tiny mono">{{ view.head.pitch.text }}</span>
        </div>
        <div class="list-row dash-row">
          <span class="badge">Yaw</span>
          <span class="tiny mono">{{ view.head.yaw.text }}</span>
        </div>
        <div class="list-row dash-row">
          <span class="badge">低头</span>
          <span class="tiny mono">{{ view.head.lookDownRatio.text }}</span>
        </div>
        <div class="list-row dash-row">
          <span class="badge">晃头</span>
          <span class="tiny mono">{{ view.head.headShakeCount.text }}</span>
        </div>
      </div>

      <div class="dash-block">
        <div class="dash-block-title">手势行为</div>
        <div class="list-row dash-row">
          <span class="badge">手势占比</span>
          <span class="tiny mono">{{ view.hand.handRatio.text }}</span>
        </div>
        <div class="list-row dash-row">
          <span class="badge">手势变化</span>
          <span class="tiny mono">{{ view.hand.gestureChangeCount.text }}</span>
        </div>
      </div>
    </div>

    <details class="dash-facial">
      <summary class="dash-facial-summary">
        <span>面部特征活动度</span>
        <span class="tiny faint">{{ view.facial.available ? '已采样' : view.facial.statusText }}</span>
      </summary>
      <div class="dash-block dash-block-facial">
        <div class="list-row dash-row">
          <span class="badge">微笑</span>
          <span class="tiny mono">{{ view.facial.smile.text }}</span>
        </div>
        <div class="list-row dash-row">
          <span class="badge">眉部</span>
          <span class="tiny mono">{{ view.facial.brow.text }}</span>
        </div>
        <div class="list-row dash-row">
          <span class="badge">嘴部</span>
          <span class="tiny mono">{{ view.facial.mouth.text }}</span>
        </div>
        <div class="list-row dash-row">
          <span class="badge">采样</span>
          <span class="tiny mono">
            {{ view.facial.sampleCount.text }}
            <template v-if="view.facial.available"> · {{ view.facial.sampleRatio.text }}</template>
          </span>
        </div>
        <p class="tiny faint dash-note">
          仅反映本地面部动作强度，不代表心理状态、情绪或自信程度。
        </p>
      </div>
    </details>
  </div>
</template>

<style scoped>
.behavior-dashboard {
  width: 100%;
  margin-top: 2px;
}
.behavior-dashboard.compact {
  margin-top: 0;
}
.dash-title {
  font-weight: 600;
  margin-bottom: 6px;
}
.dash-status {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 10px;
  border: 1px solid var(--line-2);
  border-radius: 8px;
  margin-bottom: 8px;
  background: #f8fafc;
}
.compact .dash-status {
  padding: 6px 8px;
  margin-bottom: 6px;
}
.dash-status-label {
  font-size: 11px;
  color: var(--muted, #64748b);
}
.dash-status-text {
  font-size: 12.5px;
  line-height: 1.4;
  word-break: break-word;
}
.tone-ok {
  border-color: rgba(14, 159, 110, 0.35);
}
.tone-warn {
  border-color: rgba(217, 119, 6, 0.35);
}
.tone-danger {
  border-color: rgba(185, 28, 28, 0.35);
}
.tone-muted {
  border-color: var(--line-2);
}
.dash-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
}
.dash-block {
  border: 1px solid var(--line-2);
  border-radius: 8px;
  padding: 6px 8px;
  min-width: 0;
}
.dash-block-title {
  font-size: 12px;
  font-weight: 600;
  margin-bottom: 4px;
  color: var(--text, #0f172a);
}
.dash-row {
  padding: 3px 0;
  gap: 8px;
}
.dash-facial {
  margin-top: 6px;
}
.dash-facial-summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
  list-style: none;
  font-size: 12px;
  font-weight: 600;
  padding: 4px 0;
}
.dash-facial-summary::-webkit-details-marker {
  display: none;
}
.dash-block-facial {
  margin-top: 4px;
}
.dash-note {
  margin: 6px 0 0;
  line-height: 1.45;
}
.mono {
  font-variant-numeric: tabular-nums;
}

@media (max-width: 768px) {
  .dash-grid {
    grid-template-columns: 1fr 1fr;
  }
}
</style>
