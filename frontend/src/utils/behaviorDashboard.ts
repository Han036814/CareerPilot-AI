/** Phase 3.3 dashboard view-model (pure; no MediaPipe I/O). */

import type { FacialMetricSnapshot } from '@/utils/facialBlendshapes'
import type { ModelDelegate, ModelStatus } from '@/composables/useBehaviorMonitor'

export type DashboardMetricCell = {
  kind: 'value' | 'empty' | 'idle'
  text: string
  value: number | null
}

export type BehaviorDashboardInput = {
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
  facial: FacialMetricSnapshot | null | undefined
}

export type BehaviorDashboardView = {
  deviceStatus: {
    code: string
    label: string
    tone: 'ok' | 'warn' | 'danger' | 'muted'
  }
  head: {
    pitch: DashboardMetricCell
    yaw: DashboardMetricCell
    lookDownRatio: DashboardMetricCell
    headShakeCount: DashboardMetricCell
  }
  hand: {
    handRatio: DashboardMetricCell
    gestureChangeCount: DashboardMetricCell
  }
  facial: {
    available: boolean
    statusText: string
    smile: DashboardMetricCell
    brow: DashboardMetricCell
    mouth: DashboardMetricCell
    sampleCount: DashboardMetricCell
    sampleRatio: DashboardMetricCell
  }
  _readonly: true
}

export function buildBehaviorDashboardView(input: BehaviorDashboardInput): BehaviorDashboardView {
  const cameraOn = !!input.cameraOn
  const cameraError = input.cameraError ? String(input.cameraError) : null
  const modelStatus = input.modelStatus || 'idle'
  const modelError = input.modelError ? String(input.modelError) : null
  const faceDetected = !!input.faceDetected
  const frames = Number(input.framesProcessed) || 0
  const facial = input.facial && typeof input.facial === 'object' ? input.facial : null

  const deviceStatus = resolveDeviceStatus({
    cameraOn,
    cameraError,
    modelStatus,
    modelError,
    faceDetected,
    frames,
    modelDelegate: input.modelDelegate || null,
  })

  const collecting = cameraOn && !cameraError && modelStatus === 'ready'
  const hasFrameStats = collecting && frames > 0

  return {
    deviceStatus,
    head: {
      pitch: formatInstantAngle(collecting, faceDetected, input.headPitchDeg),
      yaw: formatInstantAngle(collecting, faceDetected, input.headYawDeg),
      lookDownRatio: formatRatio(hasFrameStats, input.lookDownRatio),
      headShakeCount: formatCount(hasFrameStats, input.headShakeCount),
    },
    hand: {
      handRatio: formatRatio(hasFrameStats, input.handRatio),
      gestureChangeCount: formatCount(hasFrameStats, input.gestureChangeCount),
    },
    facial: formatFacialBlock(collecting, facial),
    _readonly: true,
  }
}

function resolveDeviceStatus(args: {
  cameraOn: boolean
  cameraError: string | null
  modelStatus: ModelStatus
  modelError: string | null
  faceDetected: boolean
  frames: number
  modelDelegate: ModelDelegate | null
}) {
  const { cameraOn, cameraError, modelStatus, modelError, faceDetected, frames, modelDelegate } =
    args
  if (cameraError) {
    return { code: 'camera_error', label: cameraError, tone: 'danger' as const }
  }
  if (!cameraOn) {
    return { code: 'camera_off', label: '摄像头未开启', tone: 'muted' as const }
  }
  if (modelStatus === 'loading') {
    return { code: 'model_loading', label: 'MediaPipe 模型加载中', tone: 'warn' as const }
  }
  if (modelStatus === 'error') {
    return {
      code: 'model_error',
      label: modelError || 'MediaPipe 模型加载失败',
      tone: 'danger' as const,
    }
  }
  if (modelStatus === 'idle') {
    return { code: 'model_idle', label: '行为模型未启动', tone: 'muted' as const }
  }
  const delegateHint =
    modelDelegate === 'CPU' ? '（CPU）' : modelDelegate === 'GPU' ? '（GPU）' : ''
  if (frames > 0 && !faceDetected) {
    return {
      code: 'no_face',
      label: `摄像头正常 · 模型已就绪${delegateHint} · 当前未检测到有效人脸`,
      tone: 'warn' as const,
    }
  }
  return {
    code: 'ready',
    label: `摄像头正常运行 · 模型已就绪${delegateHint}`,
    tone: 'ok' as const,
  }
}

/** Instantaneous pose: only when currently detecting a face. Never coerce missing → 0. */
export function formatInstantAngle(
  collecting: boolean,
  faceDetected: boolean,
  value: number | null | undefined,
): DashboardMetricCell {
  if (!collecting) return { kind: 'idle', text: '未采集', value: null }
  if (!faceDetected) return { kind: 'empty', text: '暂无数据', value: null }
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return { kind: 'empty', text: '暂无数据', value: null }
  }
  const n = Number(value)
  return { kind: 'value', text: `${n.toFixed(1)}°`, value: n }
}

export function formatRatio(hasStats: boolean, value: number | null | undefined): DashboardMetricCell {
  if (!hasStats) return { kind: 'idle', text: '未采集', value: null }
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return { kind: 'empty', text: '暂无数据', value: null }
  }
  const n = Number(value)
  return { kind: 'value', text: `${Math.round(n * 100)}%`, value: n }
}

export function formatCount(hasStats: boolean, value: number | null | undefined): DashboardMetricCell {
  if (!hasStats) return { kind: 'idle', text: '未采集', value: null }
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return { kind: 'empty', text: '暂无数据', value: null }
  }
  return { kind: 'value', text: String(Math.trunc(Number(value))), value: Math.trunc(Number(value)) }
}

export function formatFeatureMean(value: number | null | undefined): DashboardMetricCell {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return { kind: 'empty', text: '暂无数据', value: null }
  }
  return { kind: 'value', text: Number(value).toFixed(3), value: Number(value) }
}

export function formatFacialBlock(
  collecting: boolean,
  facial: FacialMetricSnapshot | null | undefined,
): BehaviorDashboardView['facial'] {
  if (!collecting) {
    return {
      available: false,
      statusText: '未采集',
      smile: { kind: 'idle', text: '未采集', value: null },
      brow: { kind: 'idle', text: '未采集', value: null },
      mouth: { kind: 'idle', text: '未采集', value: null },
      sampleCount: { kind: 'idle', text: '未采集', value: null },
      sampleRatio: { kind: 'idle', text: '未采集', value: null },
    }
  }
  if (!facial || facial.available !== true) {
    return {
      available: false,
      statusText: '面部特征暂不可用',
      smile: { kind: 'empty', text: '暂不可用', value: null },
      brow: { kind: 'empty', text: '暂不可用', value: null },
      mouth: { kind: 'empty', text: '暂不可用', value: null },
      sampleCount: { kind: 'empty', text: '暂不可用', value: null },
      sampleRatio: { kind: 'empty', text: '暂不可用', value: null },
    }
  }
  const sampleCount = facial.sample_count
  if (sampleCount === null || sampleCount === undefined || Number(sampleCount) <= 0) {
    return {
      available: false,
      statusText: '暂无有效采样',
      smile: { kind: 'empty', text: '暂无有效数据', value: null },
      brow: { kind: 'empty', text: '暂无有效数据', value: null },
      mouth: { kind: 'empty', text: '暂无有效数据', value: null },
      sampleCount: { kind: 'empty', text: '暂无有效数据', value: null },
      sampleRatio: { kind: 'empty', text: '暂无有效数据', value: null },
    }
  }
  return {
    available: true,
    statusText: '面部特征活动度（非情绪诊断）',
    smile: formatFeatureMean(facial.smile_mean),
    brow: formatFeatureMean(facial.brow_activity_mean),
    mouth: formatFeatureMean(facial.mouth_activity_mean),
    sampleCount: {
      kind: 'value',
      text: String(Math.trunc(Number(sampleCount))),
      value: Math.trunc(Number(sampleCount)),
    },
    sampleRatio: formatRatio(true, facial.sample_ratio),
  }
}
