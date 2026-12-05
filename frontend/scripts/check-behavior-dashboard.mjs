/**
 * Phase 3.3 dashboard display checks (no new test framework).
 * Run: node scripts/check-behavior-dashboard.mjs
 */
import assert from 'node:assert/strict'
import {
  buildBehaviorDashboardView,
  formatFeatureMean,
  formatFacialBlock,
} from '../src/utils/behaviorDashboardDisplay.mjs'

function base(overrides = {}) {
  return {
    cameraOn: true,
    cameraError: null,
    modelStatus: 'ready',
    modelError: null,
    modelDelegate: 'GPU',
    faceDetected: true,
    framesProcessed: 40,
    headPitchDeg: -12.5,
    headYawDeg: 3.2,
    lookDownRatio: 0.25,
    headShakeCount: 2,
    handRatio: 0.4,
    gestureChangeCount: 5,
    facial: {
      available: true,
      sample_count: 30,
      sample_ratio: 0.75,
      smile_mean: 0.42,
      smile_range: 0.1,
      brow_activity_mean: 0.18,
      brow_activity_range: 0.05,
      mouth_activity_mean: 0.22,
      mouth_activity_range: 0.08,
      blendshape_keys: [],
    },
    ...overrides,
  }
}

// 1. Valid behavior data displays
{
  const v = buildBehaviorDashboardView(base())
  assert.equal(v.deviceStatus.code, 'ready')
  assert.equal(v.head.pitch.kind, 'value')
  assert.match(v.head.pitch.text, /°/)
  assert.equal(v.head.lookDownRatio.text, '25%')
  assert.equal(v.head.headShakeCount.text, '2')
  assert.equal(v.hand.handRatio.text, '40%')
  assert.equal(v.hand.gestureChangeCount.text, '5')
}

// 2. facial available=true shows feature means
{
  const v = buildBehaviorDashboardView(base())
  assert.equal(v.facial.available, true)
  assert.equal(v.facial.smile.text, '0.420')
  assert.equal(v.facial.brow.text, '0.180')
  assert.equal(v.facial.mouth.text, '0.220')
  assert.equal(v.facial.sampleCount.text, '30')
}

// 3. facial available=false → unavailable
{
  const v = buildBehaviorDashboardView(
    base({ facial: { available: false, sample_count: null, smile_mean: null } }),
  )
  assert.equal(v.facial.available, false)
  assert.equal(v.facial.statusText, '面部特征暂不可用')
  assert.equal(v.facial.smile.value, null)
  assert.notEqual(v.facial.smile.text, '0')
  assert.notEqual(v.facial.smile.text, '0.000')
}

// 4. sample_count=0 must not fake zeros
{
  const v = buildBehaviorDashboardView(
    base({
      facial: {
        available: true,
        sample_count: 0,
        smile_mean: 0,
        brow_activity_mean: 0,
        mouth_activity_mean: 0,
        sample_ratio: 0,
      },
    }),
  )
  assert.equal(v.facial.available, false)
  assert.equal(v.facial.smile.value, null)
  assert.equal(v.facial.smile.text, '暂无有效数据')
}

// 5. camera off → 未采集
{
  const v = buildBehaviorDashboardView(base({ cameraOn: false, faceDetected: false, framesProcessed: 0 }))
  assert.equal(v.deviceStatus.code, 'camera_off')
  assert.equal(v.head.pitch.text, '未采集')
  assert.equal(v.head.lookDownRatio.text, '未采集')
  assert.equal(v.hand.handRatio.text, '未采集')
  assert.equal(v.facial.smile.text, '未采集')
  assert.equal(v.head.pitch.value, null)
}

// 6. model load error
{
  const v = buildBehaviorDashboardView(
    base({
      modelStatus: 'error',
      modelError: '行为模型文件加载失败',
      faceDetected: false,
      framesProcessed: 0,
      facial: { available: false },
    }),
  )
  assert.equal(v.deviceStatus.code, 'model_error')
  assert.match(v.deviceStatus.label, /失败/)
}

// 7. question switch isolation: empty stats after reset look like fresh question
{
  const prev = buildBehaviorDashboardView(base())
  assert.equal(prev.head.headShakeCount.value, 2)
  const next = buildBehaviorDashboardView(
    base({
      framesProcessed: 0,
      faceDetected: false,
      headPitchDeg: null,
      headYawDeg: null,
      lookDownRatio: 0,
      headShakeCount: 0,
      handRatio: 0,
      gestureChangeCount: 0,
      facial: { available: false, sample_count: null, smile_mean: null },
    }),
  )
  assert.equal(next.head.headShakeCount.text, '未采集')
  assert.equal(next.facial.available, false)
  assert.notEqual(next.head.headShakeCount.value, prev.head.headShakeCount.value)
}

// 8. missing facial (legacy) — page view still builds
{
  const v = buildBehaviorDashboardView(base({ facial: null }))
  assert.equal(v.facial.available, false)
  assert.equal(v.head.pitch.kind, 'value')
  assert.equal(v.deviceStatus.code, 'ready')
}

// 9. view builder is pure — does not mutate input / scoring payload
{
  const input = base()
  const frozenFacial = { ...input.facial }
  const before = JSON.stringify(input)
  const v = buildBehaviorDashboardView(input)
  assert.equal(JSON.stringify(input), before)
  assert.equal(JSON.stringify(input.facial), JSON.stringify(frozenFacial))
  assert.ok(v._readonly)
  // scoring fields must not appear
  assert.equal('deductions' in v, false)
  assert.equal('overall_score' in v, false)
}

// no-face while collecting
{
  const v = buildBehaviorDashboardView(
    base({ faceDetected: false, headPitchDeg: null, headYawDeg: null }),
  )
  assert.equal(v.deviceStatus.code, 'no_face')
  assert.equal(v.head.pitch.text, '暂无数据')
  assert.equal(v.head.lookDownRatio.text, '25%') // cumulative still valid
}

// formatFeatureMean never fakes null as 0
{
  const cell = formatFeatureMean(null)
  assert.equal(cell.value, null)
  assert.equal(cell.text, '暂无数据')
}

{
  const block = formatFacialBlock(true, undefined)
  assert.equal(block.available, false)
  assert.equal(block.smile.value, null)
}

console.log('check-behavior-dashboard: all assertions passed')
