/**
 * Algorithm asserts for intro-practice behavior detector.
 * Mirrors frontend/src/utils/introBehaviorDetect.ts thresholds & rules.
 * Run: node scripts/assert-intro-behavior-detect.mjs
 */
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const __dirname = dirname(fileURLToPath(import.meta.url))
const tsPath = join(__dirname, '../src/utils/introBehaviorDetect.ts')
const tsSrc = readFileSync(tsPath, 'utf8')

// Ensure documented thresholds exist in source (drift guard).
assert.match(tsSrc, /lookDownPitchDeg:\s*-15/)
assert.match(tsSrc, /lookDownMinDurationMs:\s*1500/)
assert.match(tsSrc, /repeatedLookDownMinCycles:\s*3/)
assert.match(tsSrc, /fixedMinDurationMs:\s*8000/)
assert.match(tsSrc, /lateralMinTurns:\s*4/)
assert.match(tsSrc, /shakeMinCount:\s*8/)
assert.match(tsSrc, /handsInFrameMinRatio:\s*0\.08/)
assert.match(tsSrc, /naturalHeadMinDurationMs:\s*15000/)
assert.match(tsSrc, /available:\s*false/)
assert.match(tsSrc, /appropriate_gesture/)
assert.match(tsSrc, /natural_head_motion/)
assert.match(tsSrc, /hands_not_reliably_in_frame/)

const CFG = {
  lookDownPitchDeg: -15,
  lookDownExitPitchDeg: -10,
  lookDownMinDurationMs: 1500,
  repeatedLookDownWindowMs: 15000,
  repeatedLookDownMinCycles: 3,
  fixedPitchRangeDeg: 5,
  fixedYawRangeDeg: 8,
  fixedMinDurationMs: 8000,
  fixedMinValidRatio: 0.7,
  lateralYawStepDeg: 12,
  lateralWindowMs: 10000,
  lateralMinTurns: 4,
  shakeStepDeg: 8,
  shakeCooldownMs: 300,
  shakeWindowMs: 8000,
  shakeMinCount: 8,
}

class Detector {
  constructor() {
    this.reset()
  }
  reset() {
    this.framesTotal = 0
    this.validFaceFrames = 0
    this.samples = []
    this.lookDownActive = false
    this.lookDownStartMs = 0
    this.lookDownFrames = 0
    this.lookDownEpisodes = []
    this.yawAnchor = null
    this.yawDir = 0
    this.lateralTurns = []
    this.lastShakeAt = -Infinity
    this.lastShakePitch = null
    this.lastShakeYaw = null
    this.shakeTicks = []
  }
  push(frame) {
    this.framesTotal += 1
    if (!frame.faceValid || frame.pitchDeg == null || frame.yawDeg == null) {
      this._endLookDown(frame.tMs)
      return
    }
    this.validFaceFrames += 1
    const { pitchDeg: pitch, yawDeg: yaw, tMs } = frame
    this.samples.push({ tMs, pitch, yaw })
    if (!this.lookDownActive) {
      if (pitch < CFG.lookDownPitchDeg) {
        this.lookDownActive = true
        this.lookDownStartMs = tMs
        this.lookDownFrames = 1
      }
    } else if (pitch >= CFG.lookDownExitPitchDeg) {
      this._endLookDown(tMs)
    } else {
      this.lookDownFrames += 1
    }
    if (this.yawAnchor == null) {
      this.yawAnchor = yaw
      this.yawDir = 0
    } else {
      const delta = yaw - this.yawAnchor
      if (Math.abs(delta) >= CFG.lateralYawStepDeg) {
        const dir = delta > 0 ? 1 : -1
        if (this.yawDir !== 0 && dir !== this.yawDir) this.lateralTurns.push({ tMs })
        this.yawDir = dir
        this.yawAnchor = yaw
      }
    }
    if (this.lastShakePitch == null) {
      this.lastShakePitch = pitch
      this.lastShakeYaw = yaw
    } else if (tMs - this.lastShakeAt >= CFG.shakeCooldownMs) {
      if (
        Math.abs(pitch - this.lastShakePitch) >= CFG.shakeStepDeg ||
        Math.abs(yaw - this.lastShakeYaw) >= CFG.shakeStepDeg
      ) {
        this.shakeTicks.push({ tMs })
        this.lastShakeAt = tMs
        this.lastShakePitch = pitch
        this.lastShakeYaw = yaw
      }
    }
  }
  _endLookDown(endMs) {
    if (!this.lookDownActive) return
    const duration = Math.max(0, endMs - this.lookDownStartMs)
    this.lookDownActive = false
    if (duration >= CFG.lookDownMinDurationMs && this.lookDownFrames > 0) {
      this.lookDownEpisodes.push({
        start: this.lookDownStartMs,
        end: endMs,
        duration,
      })
    }
    this.lookDownFrames = 0
  }
  finalize(endMs) {
    this._endLookDown(endMs ?? 0)
    const events = []
    if (this.validFaceFrames <= 0) return { events, coverage: { valid_face_frames: 0 } }
    for (const ep of this.lookDownEpisodes) {
      events.push({ type: 'looking_down', start_ms: ep.start, end_ms: ep.end, duration_ms: ep.duration })
    }
    // repeated
    const eps = this.lookDownEpisodes
    let i = 0
    while (i < eps.length) {
      let j = i
      while (j + 1 < eps.length && eps[j + 1].end - eps[i].start <= CFG.repeatedLookDownWindowMs) j++
      const count = j - i + 1
      if (count >= CFG.repeatedLookDownMinCycles) {
        events.push({
          type: 'repeated_looking_down',
          start_ms: eps[i].start,
          end_ms: eps[j].end,
          count,
        })
        i = j + 1
      } else i++
    }
    // fixed
    const samples = this.samples
    let fi = 0
    while (fi < samples.length) {
      let fj = fi
      let pMin = samples[fi].pitch
      let pMax = samples[fi].pitch
      let yMin = samples[fi].yaw
      let yMax = samples[fi].yaw
      while (fj + 1 < samples.length) {
        const n = samples[fj + 1]
        const npMin = Math.min(pMin, n.pitch)
        const npMax = Math.max(pMax, n.pitch)
        const nyMin = Math.min(yMin, n.yaw)
        const nyMax = Math.max(yMax, n.yaw)
        if (npMax - npMin <= CFG.fixedPitchRangeDeg && nyMax - nyMin <= CFG.fixedYawRangeDeg) {
          pMin = npMin
          pMax = npMax
          yMin = nyMin
          yMax = nyMax
          fj++
        } else break
      }
      const start = samples[fi].tMs
      const end = samples[fj].tMs
      const duration = end - start
      const n = fj - fi + 1
      const expected = duration / 100
      if (duration >= CFG.fixedMinDurationMs && n >= 5 && n / Math.max(1, expected) >= CFG.fixedMinValidRatio) {
        events.push({ type: 'head_orientation_fixed', start_ms: start, end_ms: end, duration_ms: duration })
      }
      fi = Math.max(fi + 1, fj)
    }
    // lateral
    const turns = this.lateralTurns
    i = 0
    while (i < turns.length) {
      let j = i
      while (j + 1 < turns.length && turns[j + 1].tMs - turns[i].tMs <= CFG.lateralWindowMs) j++
      const count = j - i + 1
      if (count >= CFG.lateralMinTurns) {
        events.push({
          type: 'lateral_scan',
          start_ms: turns[i].tMs,
          end_ms: turns[j].tMs,
          count,
        })
        i = j + 1
      } else i++
    }
    // shake
    const ticks = this.shakeTicks
    i = 0
    while (i < ticks.length) {
      let j = i
      while (j + 1 < ticks.length && ticks[j + 1].tMs - ticks[i].tMs <= CFG.shakeWindowMs) j++
      const count = j - i + 1
      if (count >= CFG.shakeMinCount) {
        events.push({
          type: 'frequent_head_shake',
          start_ms: ticks[i].tMs,
          end_ms: ticks[j].tMs,
          count,
        })
        i = j + 1
      } else i++
    }
    return { events, coverage: { valid_face_frames: this.validFaceFrames, frames_total: this.framesTotal } }
  }
}

function pushRange(d, { t0, t1, step, pitch, yaw, faceValid = true }) {
  for (let t = t0; t <= t1; t += step) {
    d.push({ tMs: t, pitchDeg: pitch, yawDeg: yaw, faceValid })
  }
}

// 1) sustained looking_down
{
  const d = new Detector()
  pushRange(d, { t0: 0, t1: 3000, step: 100, pitch: -20, yaw: 0 })
  pushRange(d, { t0: 3100, t1: 4000, step: 100, pitch: 0, yaw: 0 })
  const { events } = d.finalize(4000)
  assert.equal(events.filter((e) => e.type === 'looking_down').length, 1)
  assert.equal(events.find((e) => e.type === 'looking_down').duration_ms >= 1500, true)
}

// 2) brief looking_down ignored
{
  const d = new Detector()
  pushRange(d, { t0: 0, t1: 800, step: 100, pitch: -20, yaw: 0 })
  pushRange(d, { t0: 900, t1: 2000, step: 100, pitch: 0, yaw: 0 })
  const { events } = d.finalize(2000)
  assert.equal(events.filter((e) => e.type === 'looking_down').length, 0)
}

// 3) repeated looking_down
{
  const d = new Detector()
  for (const [a, b] of [
    [0, 1600],
    [2500, 4100],
    [5000, 6600],
  ]) {
    pushRange(d, { t0: a, t1: b, step: 100, pitch: -22, yaw: 0 })
    pushRange(d, { t0: b + 100, t1: b + 600, step: 100, pitch: 0, yaw: 0 })
  }
  const { events } = d.finalize(8000)
  assert.ok(events.some((e) => e.type === 'repeated_looking_down' && e.count >= 3))
}

// 4) fixed head orientation
{
  const d = new Detector()
  pushRange(d, { t0: 0, t1: 9000, step: 100, pitch: 2, yaw: 1 })
  const { events } = d.finalize(9000)
  assert.ok(events.some((e) => e.type === 'head_orientation_fixed' && e.duration_ms >= 8000))
}

// 5) lateral scan
{
  const d = new Detector()
  const yaws = [0, 15, -15, 15, -15, 15, -15]
  let t = 0
  for (const y of yaws) {
    pushRange(d, { t0: t, t1: t + 400, step: 100, pitch: 0, yaw: y })
    t += 500
  }
  const { events } = d.finalize(t)
  assert.ok(events.some((e) => e.type === 'lateral_scan' && e.count >= 4))
}

// 6) frequent head shake
{
  const d = new Detector()
  let pitch = 0
  for (let t = 0; t <= 5000; t += 350) {
    pitch = pitch === 0 ? 10 : 0
    d.push({ tMs: t, pitchDeg: pitch, yawDeg: 0, faceValid: true })
  }
  const { events } = d.finalize(5000)
  assert.ok(events.some((e) => e.type === 'frequent_head_shake' && e.count >= 8))
}

// 7) invalid face frames filtered (no events)
{
  const d = new Detector()
  for (let t = 0; t <= 5000; t += 100) {
    d.push({ tMs: t, pitchDeg: null, yawDeg: null, faceValid: false })
  }
  const { events, coverage } = d.finalize(5000)
  assert.equal(coverage.valid_face_frames, 0)
  assert.equal(events.length, 0)
}

// 8) event merge: one continuous look-down → single event
{
  const d = new Detector()
  pushRange(d, { t0: 0, t1: 4000, step: 100, pitch: -18, yaw: 0 })
  pushRange(d, { t0: 4100, t1: 5000, step: 100, pitch: 0, yaw: 0 })
  const downs = d.finalize(5000).events.filter((e) => e.type === 'looking_down')
  assert.equal(downs.length, 1)
}

// 9) timestamps use recording-relative ms
{
  const d = new Detector()
  pushRange(d, { t0: 12000, t1: 17000, step: 100, pitch: -20, yaw: 0 })
  pushRange(d, { t0: 17100, t1: 18000, step: 100, pitch: 0, yaw: 0 })
  const ev = d.finalize(18000).events.find((e) => e.type === 'looking_down')
  assert.equal(ev.start_ms, 12000)
  assert.ok(ev.end_ms >= 16500)
}

// 10) no valid data → empty
{
  const d = new Detector()
  const { events } = d.finalize(0)
  assert.equal(events.length, 0)
}

void createRequire
console.log('assert-intro-behavior-detect: OK')
