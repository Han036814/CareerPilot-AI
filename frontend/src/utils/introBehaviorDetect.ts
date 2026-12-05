/**
 * Intro-practice visual behavior detector (pure, no MediaPipe I/O).
 * Operates on pitch/yaw samples timed from recording start (ms).
 */

export const INTRO_BEHAVIOR_THRESHOLDS = {
  /** Pitch below this (deg) counts as looking down (MediaPipe convention). */
  lookDownPitchDeg: -15,
  /** Hysteresis exit for looking down. */
  lookDownExitPitchDeg: -10,
  /** Minimum sustained looking-down duration. */
  lookDownMinDurationMs: 1500,
  /** Window for repeated looking-down cycles. */
  repeatedLookDownWindowMs: 15000,
  /** Cycles inside window to emit repeated_looking_down. */
  repeatedLookDownMinCycles: 3,
  /** Fixed orientation max pitch span (deg). */
  fixedPitchRangeDeg: 5,
  /** Fixed orientation max yaw span (deg). */
  fixedYawRangeDeg: 8,
  /** Minimum duration for fixed head orientation. */
  fixedMinDurationMs: 8000,
  /** Minimum valid-face ratio inside a fixed window. */
  fixedMinValidRatio: 0.7,
  /** Min |yaw| step to count a lateral turn. */
  lateralYawStepDeg: 12,
  /** Lateral scan analysis window. */
  lateralWindowMs: 10000,
  /** Direction changes in window to emit lateral_scan. */
  lateralMinTurns: 4,
  /** Head-shake step threshold (pitch or yaw). */
  shakeStepDeg: 8,
  /** Min gap between shake ticks. */
  shakeCooldownMs: 300,
  /** Shake analysis window. */
  shakeWindowMs: 8000,
  /** Shake ticks in window to emit frequent_head_shake. */
  shakeMinCount: 8,
  /** Min hand-visible frame ratio to treat hands as in-frame. */
  handsInFrameMinRatio: 0.08,
  /** Gesture changes / minute above this → excessive (only when hands in frame). */
  excessiveGesturePerMin: 10,
  /** Min absolute gesture changes for excessive. */
  excessiveGestureMinChanges: 10,
  /** Same gesture share above this → repetitive. */
  repetitiveGestureShare: 0.7,
  /** Min samples of a single gesture for repetitive. */
  repetitiveGestureMinCount: 8,
  /** Appropriate gesture: min / max changes when hands visible. */
  appropriateGestureMinChanges: 2,
  appropriateGestureMaxChanges: 9,
  /** Natural head motion: min recording span. */
  naturalHeadMinDurationMs: 15000,
  /** Natural head motion pitch/yaw std healthy band (deg). */
  naturalPitchStdMin: 1.5,
  naturalPitchStdMax: 12,
  naturalYawStdMin: 2,
  naturalYawStdMax: 16,
} as const

export type IntroBehaviorType =
  | 'looking_down'
  | 'repeated_looking_down'
  | 'head_orientation_fixed'
  | 'lateral_scan'
  | 'frequent_head_shake'
  | 'appropriate_gesture'
  | 'excessive_gesture'
  | 'repetitive_gesture'
  | 'natural_head_motion'

export type IntroBehaviorSeverity = 'low' | 'medium' | 'high'

export type IntroBehaviorFrame = {
  tMs: number
  pitchDeg: number | null
  yawDeg: number | null
  faceValid: boolean
  /** True when GestureRecognizer sees at least one hand this frame. */
  handVisible?: boolean
  /** Primary non-None gesture name, or empty. */
  gestureName?: string
  /** Whether gesture model produced a usable result this frame. */
  gestureAvailable?: boolean
}

export type IntroBehaviorEvent = {
  type: IntroBehaviorType
  start_ms: number
  end_ms: number
  duration_ms: number
  count: number
  severity: IntroBehaviorSeverity
  signals: Record<string, number>
  evidence_level: 'observed'
  suggestion: string
}

export type IntroBehaviorCoverage = {
  frames_total: number
  valid_face_frames: number
  coverage_ratio: number
  gaze: { available: false; reason: string }
  hands: {
    available: boolean
    in_frame: boolean
    visible_ratio: number
    gesture_change_count: number
    reason?: string
  }
  head_motion: {
    available: boolean
    pitch_std: number | null
    yaw_std: number | null
    natural: boolean
    reason?: string
  }
}

export type IntroBehaviorReport = {
  version: 1
  coverage: IntroBehaviorCoverage
  events: IntroBehaviorEvent[]
}

type Sample = {
  tMs: number
  pitch: number
  yaw: number
}

function severityByDuration(ms: number, low: number, mid: number): IntroBehaviorSeverity {
  if (ms >= mid) return 'high'
  if (ms >= low) return 'medium'
  return 'low'
}

function suggestionFor(type: IntroBehaviorType): string {
  switch (type) {
    case 'looking_down':
      return '抬头面向镜头，减少长时间低头；可把提示词放在镜头附近。'
    case 'repeated_looking_down':
      return '避免频繁低头看稿，尝试分段记忆要点，保持与镜头的交流感。'
    case 'head_orientation_fixed':
      return '头部朝向长时间固定，可适当自然点头或轻微调整朝向，保持表达生动。'
    case 'lateral_scan':
      return '减少左右反复转头扫视，尽量正对镜头完成介绍。'
    case 'frequent_head_shake':
      return '晃头偏多，放慢节奏，稳住头部后再表达重点。'
    case 'appropriate_gesture':
      return '手势幅度适中，继续用自然动作辅助关键表达即可。'
    case 'excessive_gesture':
      return '手部动作偏频繁，可放慢节奏，只在强调重点时辅助手势。'
    case 'repetitive_gesture':
      return '同一手势重复偏多，尝试变化动作或双手自然下垂休息。'
    case 'natural_head_motion':
      return '头部有自然活动，保持即可，无需刻意摇头。'
    default:
      return '保持自然、稳定的头部姿态。'
  }
}

export class IntroBehaviorDetector {
  private readonly cfg = { ...INTRO_BEHAVIOR_THRESHOLDS }
  private framesTotal = 0
  private validFaceFrames = 0
  private samples: Sample[] = []

  private lookDownActive = false
  private lookDownStartMs = 0
  private lookDownPitchSum = 0
  private lookDownPitchMin = 0
  private lookDownFrames = 0
  private lookDownEpisodes: Array<{ start: number; end: number; duration: number }> = []

  private yawAnchor: number | null = null
  private yawDir: -1 | 0 | 1 = 0
  private lateralTurns: Array<{ tMs: number }> = []

  private lastShakeAt = -Infinity
  private lastShakePitch: number | null = null
  private lastShakeYaw: number | null = null
  private shakeTicks: Array<{ tMs: number }> = []

  private handVisibleFrames = 0
  private gestureModelFrames = 0
  private gestureChangeCount = 0
  private lastGestureKey = ''
  private gesturePrimed = false
  private gestureNameCounts: Record<string, number> = {}
  private firstTMs: number | null = null
  private lastTMs = 0

  reset() {
    this.framesTotal = 0
    this.validFaceFrames = 0
    this.samples = []
    this.lookDownActive = false
    this.lookDownStartMs = 0
    this.lookDownPitchSum = 0
    this.lookDownPitchMin = 0
    this.lookDownFrames = 0
    this.lookDownEpisodes = []
    this.yawAnchor = null
    this.yawDir = 0
    this.lateralTurns = []
    this.lastShakeAt = -Infinity
    this.lastShakePitch = null
    this.lastShakeYaw = null
    this.shakeTicks = []
    this.handVisibleFrames = 0
    this.gestureModelFrames = 0
    this.gestureChangeCount = 0
    this.lastGestureKey = ''
    this.gesturePrimed = false
    this.gestureNameCounts = {}
    this.firstTMs = null
    this.lastTMs = 0
  }

  push(frame: IntroBehaviorFrame) {
    this.framesTotal += 1
    this.lastTMs = frame.tMs
    if (this.firstTMs == null) this.firstTMs = frame.tMs

    if (frame.gestureAvailable) {
      this.gestureModelFrames += 1
      if (frame.handVisible) this.handVisibleFrames += 1
      const gKey = (frame.gestureName || '').trim()
      if (!this.gesturePrimed) {
        this.lastGestureKey = gKey
        this.gesturePrimed = true
      } else if (gKey !== this.lastGestureKey) {
        this.gestureChangeCount += 1
        this.lastGestureKey = gKey
      }
      if (gKey && gKey.toLowerCase() !== 'none') {
        this.gestureNameCounts[gKey] = (this.gestureNameCounts[gKey] || 0) + 1
      }
    }

    if (!frame.faceValid || frame.pitchDeg == null || frame.yawDeg == null) {
      this._endLookDown(frame.tMs, null)
      return
    }
    this.validFaceFrames += 1
    const pitch = frame.pitchDeg
    const yaw = frame.yawDeg
    this.samples.push({ tMs: frame.tMs, pitch, yaw })

    // --- looking down state machine ---
    if (!this.lookDownActive) {
      if (pitch < this.cfg.lookDownPitchDeg) {
        this.lookDownActive = true
        this.lookDownStartMs = frame.tMs
        this.lookDownPitchSum = pitch
        this.lookDownPitchMin = pitch
        this.lookDownFrames = 1
      }
    } else if (pitch >= this.cfg.lookDownExitPitchDeg) {
      this._endLookDown(frame.tMs, { pitch, yaw })
    } else {
      this.lookDownPitchSum += pitch
      this.lookDownPitchMin = Math.min(this.lookDownPitchMin, pitch)
      this.lookDownFrames += 1
    }

    // --- lateral turns (yaw direction changes) ---
    if (this.yawAnchor == null) {
      this.yawAnchor = yaw
      this.yawDir = 0
    } else {
      const delta = yaw - this.yawAnchor
      if (Math.abs(delta) >= this.cfg.lateralYawStepDeg) {
        const dir: -1 | 1 = delta > 0 ? 1 : -1
        if (this.yawDir !== 0 && dir !== this.yawDir) {
          this.lateralTurns.push({ tMs: frame.tMs })
        }
        this.yawDir = dir
        this.yawAnchor = yaw
      }
    }

    // --- frequent shake ticks ---
    if (this.lastShakePitch == null || this.lastShakeYaw == null) {
      this.lastShakePitch = pitch
      this.lastShakeYaw = yaw
    } else if (frame.tMs - this.lastShakeAt >= this.cfg.shakeCooldownMs) {
      const dp = Math.abs(pitch - this.lastShakePitch)
      const dy = Math.abs(yaw - this.lastShakeYaw)
      if (dp >= this.cfg.shakeStepDeg || dy >= this.cfg.shakeStepDeg) {
        this.shakeTicks.push({ tMs: frame.tMs })
        this.lastShakeAt = frame.tMs
        this.lastShakePitch = pitch
        this.lastShakeYaw = yaw
      }
    }
  }

  private _endLookDown(endMs: number, _last: { pitch: number; yaw: number } | null) {
    if (!this.lookDownActive) return
    const start = this.lookDownStartMs
    const duration = Math.max(0, endMs - start)
    this.lookDownActive = false
    if (duration >= this.cfg.lookDownMinDurationMs && this.lookDownFrames > 0) {
      this.lookDownEpisodes.push({ start, end: endMs, duration })
    }
    this.lookDownFrames = 0
  }

  coverage(): IntroBehaviorCoverage {
    const ratio = this.framesTotal > 0 ? this.validFaceFrames / this.framesTotal : 0
    const handRatio =
      this.framesTotal > 0 ? this.handVisibleFrames / this.framesTotal : 0
    const handsAvailable = this.gestureModelFrames > 0
    const handsInFrame =
      handsAvailable && handRatio >= this.cfg.handsInFrameMinRatio
    const headStats = this._headMotionStats()
    return {
      frames_total: this.framesTotal,
      valid_face_frames: this.validFaceFrames,
      coverage_ratio: Math.round(ratio * 1000) / 1000,
      gaze: {
        available: false,
        reason: 'no_reliable_iris_gaze; head pose must not be treated as eye gaze',
      },
      hands: {
        available: handsAvailable,
        in_frame: handsInFrame,
        visible_ratio: Math.round(handRatio * 1000) / 1000,
        gesture_change_count: this.gestureChangeCount,
        reason: handsAvailable
          ? handsInFrame
            ? undefined
            : 'hands_not_reliably_in_frame; cannot judge missing gestures'
          : 'gesture_recognizer_unavailable',
      },
      head_motion: {
        available: this.validFaceFrames >= 10,
        pitch_std: headStats.pitchStd,
        yaw_std: headStats.yawStd,
        natural: false,
        reason: this.validFaceFrames >= 10 ? undefined : 'insufficient_face_samples',
      },
    }
  }

  finalize(endMs?: number): IntroBehaviorReport {
    const tEnd =
      endMs ??
      (this.samples.length ? this.samples[this.samples.length - 1].tMs : this.lastTMs)
    this._endLookDown(tEnd, null)

    const events: IntroBehaviorEvent[] = []
    const cov = this.coverage()

    if (cov.valid_face_frames <= 0 && !cov.hands.available) {
      return { version: 1, coverage: cov, events: [] }
    }

    if (cov.valid_face_frames > 0) {
      // 1) sustained looking_down
      for (const ep of this.lookDownEpisodes) {
        const pitchMean = this._pitchStats(ep.start, ep.end)
        events.push({
          type: 'looking_down',
          start_ms: ep.start,
          end_ms: ep.end,
          duration_ms: ep.duration,
          count: 1,
          severity: severityByDuration(ep.duration, 2500, 5000),
          signals: {
            pitch_mean: pitchMean.mean,
            pitch_max: pitchMean.min, // more negative = deeper look-down
            yaw_range: pitchMean.yawRange,
            valid_frames: pitchMean.n,
          },
          evidence_level: 'observed',
          suggestion: suggestionFor('looking_down'),
        })
      }

      // 2) repeated looking_down
      events.push(...this._detectRepeatedLookDown())

      // 3) fixed head orientation
      events.push(...this._detectFixedOrientation())

      // 4) lateral scan
      events.push(...this._detectLateralScan())

      // 5) frequent head shake
      events.push(...this._detectFrequentShake(events))

      // 6) natural head motion (positive; never invents if band not met)
      events.push(...this._detectNaturalHeadMotion(events, tEnd, cov))
    }

    // 7) gesture events — only when hands reliably in frame
    events.push(...this._detectGestureEvents(tEnd, cov))

    // Refresh natural flag on coverage after detection.
    const natural = events.some((e) => e.type === 'natural_head_motion')
    cov.head_motion.natural = natural
    if (cov.head_motion.available && !natural) {
      cov.head_motion.reason = 'motion_outside_natural_band_or_negative_events'
    }

    events.sort((a, b) => a.start_ms - b.start_ms || a.end_ms - b.end_ms)

    return { version: 1, coverage: cov, events }
  }

  private _headMotionStats() {
    const n = this.samples.length
    if (n < 10) return { pitchStd: null as number | null, yawStd: null as number | null }
    let pSum = 0
    let ySum = 0
    for (const s of this.samples) {
      pSum += s.pitch
      ySum += s.yaw
    }
    const pMean = pSum / n
    const yMean = ySum / n
    let pVar = 0
    let yVar = 0
    for (const s of this.samples) {
      pVar += (s.pitch - pMean) ** 2
      yVar += (s.yaw - yMean) ** 2
    }
    return {
      pitchStd: Math.round(Math.sqrt(pVar / n) * 10) / 10,
      yawStd: Math.round(Math.sqrt(yVar / n) * 10) / 10,
    }
  }

  private _detectNaturalHeadMotion(
    existing: IntroBehaviorEvent[],
    tEnd: number,
    cov: IntroBehaviorCoverage,
  ): IntroBehaviorEvent[] {
    const span = Math.max(0, tEnd - (this.firstTMs ?? 0))
    if (span < this.cfg.naturalHeadMinDurationMs) return []
    if (existing.some((e) => e.type === 'head_orientation_fixed' || e.type === 'frequent_head_shake')) {
      return []
    }
    const { pitchStd, yawStd } = this._headMotionStats()
    if (pitchStd == null || yawStd == null) return []
    const natural =
      pitchStd >= this.cfg.naturalPitchStdMin &&
      pitchStd <= this.cfg.naturalPitchStdMax &&
      yawStd >= this.cfg.naturalYawStdMin &&
      yawStd <= this.cfg.naturalYawStdMax
    if (!natural) return []
    return [
      {
        type: 'natural_head_motion',
        start_ms: this.firstTMs ?? 0,
        end_ms: tEnd,
        duration_ms: span,
        count: 1,
        severity: 'low',
        signals: {
          pitch_std: pitchStd,
          yaw_std: yawStd,
          valid_frames: cov.valid_face_frames,
        },
        evidence_level: 'observed',
        suggestion: suggestionFor('natural_head_motion'),
      },
    ]
  }

  private _detectGestureEvents(tEnd: number, cov: IntroBehaviorCoverage): IntroBehaviorEvent[] {
    if (!cov.hands.available) return []
    // Hands never reliably in frame → do NOT emit "no gesture" / missing-gesture events.
    if (!cov.hands.in_frame) return []

    const spanMs = Math.max(1, tEnd - (this.firstTMs ?? 0))
    const perMin = (this.gestureChangeCount * 60_000) / spanMs
    const out: IntroBehaviorEvent[] = []

    const namedEntries = Object.entries(this.gestureNameCounts)
    const namedTotal = namedEntries.reduce((s, [, c]) => s + c, 0)
    let topName = ''
    let topCount = 0
    for (const [name, count] of namedEntries) {
      if (count > topCount) {
        topName = name
        topCount = count
      }
    }
    const topShare = namedTotal > 0 ? topCount / namedTotal : 0

    const excessive =
      this.gestureChangeCount >= this.cfg.excessiveGestureMinChanges &&
      perMin >= this.cfg.excessiveGesturePerMin
    if (excessive) {
      out.push({
        type: 'excessive_gesture',
        start_ms: this.firstTMs ?? 0,
        end_ms: tEnd,
        duration_ms: spanMs,
        count: this.gestureChangeCount,
        severity: perMin >= 16 ? 'high' : 'medium',
        signals: {
          gesture_change_count: this.gestureChangeCount,
          gesture_per_min: Math.round(perMin * 10) / 10,
          hand_visible_ratio: cov.hands.visible_ratio,
        },
        evidence_level: 'observed',
        suggestion: suggestionFor('excessive_gesture'),
      })
    }

    if (
      topCount >= this.cfg.repetitiveGestureMinCount &&
      topShare >= this.cfg.repetitiveGestureShare
    ) {
      out.push({
        type: 'repetitive_gesture',
        start_ms: this.firstTMs ?? 0,
        end_ms: tEnd,
        duration_ms: spanMs,
        count: topCount,
        severity: topShare >= 0.85 ? 'high' : 'medium',
        signals: {
          gesture_top_count: topCount,
          gesture_top_share: Math.round(topShare * 1000) / 1000,
          hand_visible_ratio: cov.hands.visible_ratio,
        },
        evidence_level: 'observed',
        suggestion: suggestionFor('repetitive_gesture'),
      })
    }

    // Positive appropriate gesture only when not excessive/repetitive.
    if (
      !out.length &&
      this.gestureChangeCount >= this.cfg.appropriateGestureMinChanges &&
      this.gestureChangeCount <= this.cfg.appropriateGestureMaxChanges &&
      spanMs >= 12_000
    ) {
      out.push({
        type: 'appropriate_gesture',
        start_ms: this.firstTMs ?? 0,
        end_ms: tEnd,
        duration_ms: spanMs,
        count: this.gestureChangeCount,
        severity: 'low',
        signals: {
          gesture_change_count: this.gestureChangeCount,
          hand_visible_ratio: cov.hands.visible_ratio,
        },
        evidence_level: 'observed',
        suggestion: suggestionFor('appropriate_gesture'),
      })
    }

    // Encode top gesture name length as a numeric signal only (no string fields in signals).
    void topName
    return out
  }

  private _pitchStats(start: number, end: number) {
    let sum = 0
    let min = Number.POSITIVE_INFINITY
    let yawMin = Number.POSITIVE_INFINITY
    let yawMax = Number.NEGATIVE_INFINITY
    let n = 0
    for (const s of this.samples) {
      if (s.tMs < start || s.tMs > end) continue
      sum += s.pitch
      min = Math.min(min, s.pitch)
      yawMin = Math.min(yawMin, s.yaw)
      yawMax = Math.max(yawMax, s.yaw)
      n += 1
    }
    return {
      mean: n ? Math.round((sum / n) * 10) / 10 : 0,
      min: n ? Math.round(min * 10) / 10 : 0,
      yawRange: n ? Math.round((yawMax - yawMin) * 10) / 10 : 0,
      n,
    }
  }

  private _detectRepeatedLookDown(): IntroBehaviorEvent[] {
    const eps = this.lookDownEpisodes
    if (eps.length < this.cfg.repeatedLookDownMinCycles) return []
    const out: IntroBehaviorEvent[] = []
    let i = 0
    while (i < eps.length) {
      let j = i
      while (
        j + 1 < eps.length &&
        eps[j + 1].end - eps[i].start <= this.cfg.repeatedLookDownWindowMs
      ) {
        j += 1
      }
      const count = j - i + 1
      if (count >= this.cfg.repeatedLookDownMinCycles) {
        const start = eps[i].start
        const end = eps[j].end
        out.push({
          type: 'repeated_looking_down',
          start_ms: start,
          end_ms: end,
          duration_ms: Math.max(0, end - start),
          count,
          severity: count >= 5 ? 'high' : count >= 4 ? 'medium' : 'low',
          signals: {
            pitch_mean: this._pitchStats(start, end).mean,
            pitch_max: this._pitchStats(start, end).min,
            yaw_range: this._pitchStats(start, end).yawRange,
            valid_frames: this._pitchStats(start, end).n,
            cycle_count: count,
          },
          evidence_level: 'observed',
          suggestion: suggestionFor('repeated_looking_down'),
        })
        i = j + 1
      } else {
        i += 1
      }
    }
    return out
  }

  private _detectFixedOrientation(): IntroBehaviorEvent[] {
    const samples = this.samples
    if (samples.length < 2) return []
    const out: IntroBehaviorEvent[] = []
    let i = 0
    while (i < samples.length) {
      let j = i
      let pitchMin = samples[i].pitch
      let pitchMax = samples[i].pitch
      let yawMin = samples[i].yaw
      let yawMax = samples[i].yaw
      while (j + 1 < samples.length) {
        const next = samples[j + 1]
        const pMin = Math.min(pitchMin, next.pitch)
        const pMax = Math.max(pitchMax, next.pitch)
        const yMin = Math.min(yawMin, next.yaw)
        const yMax = Math.max(yawMax, next.yaw)
        if (
          pMax - pMin <= this.cfg.fixedPitchRangeDeg &&
          yMax - yMin <= this.cfg.fixedYawRangeDeg
        ) {
          pitchMin = pMin
          pitchMax = pMax
          yawMin = yMin
          yawMax = yMax
          j += 1
        } else {
          break
        }
      }
      const start = samples[i].tMs
      const end = samples[j].tMs
      const duration = end - start
      const n = j - i + 1
      if (
        duration >= this.cfg.fixedMinDurationMs &&
        n >= 5 &&
        n / Math.max(1, this.framesTotal) // soft guard
      ) {
        // Require enough samples relative to expected ~10fps
        const expected = duration / 100
        if (n / Math.max(1, expected) >= this.cfg.fixedMinValidRatio) {
          out.push({
            type: 'head_orientation_fixed',
            start_ms: start,
            end_ms: end,
            duration_ms: duration,
            count: 1,
            severity: severityByDuration(duration, 10000, 15000),
            signals: {
              pitch_mean: Math.round(((pitchMin + pitchMax) / 2) * 10) / 10,
              pitch_max: Math.round(pitchMax * 10) / 10,
              yaw_range: Math.round((yawMax - yawMin) * 10) / 10,
              valid_frames: n,
            },
            evidence_level: 'observed',
            suggestion: suggestionFor('head_orientation_fixed'),
          })
        }
      }
      i = Math.max(i + 1, j)
    }
    // Merge overlapping fixed events
    return mergeOverlapping(out)
  }

  private _detectLateralScan(): IntroBehaviorEvent[] {
    const turns = this.lateralTurns
    if (turns.length < this.cfg.lateralMinTurns) return []
    const out: IntroBehaviorEvent[] = []
    let i = 0
    while (i < turns.length) {
      let j = i
      while (
        j + 1 < turns.length &&
        turns[j + 1].tMs - turns[i].tMs <= this.cfg.lateralWindowMs
      ) {
        j += 1
      }
      const count = j - i + 1
      if (count >= this.cfg.lateralMinTurns) {
        const start = turns[i].tMs
        const end = turns[j].tMs
        out.push({
          type: 'lateral_scan',
          start_ms: start,
          end_ms: end,
          duration_ms: Math.max(0, end - start),
          count,
          severity: count >= 6 ? 'high' : count >= 5 ? 'medium' : 'low',
          signals: {
            pitch_mean: this._pitchStats(start, end).mean,
            pitch_max: this._pitchStats(start, end).min,
            yaw_range: this._pitchStats(start, end).yawRange,
            valid_frames: this._pitchStats(start, end).n,
            turn_count: count,
          },
          evidence_level: 'observed',
          suggestion: suggestionFor('lateral_scan'),
        })
        i = j + 1
      } else {
        i += 1
      }
    }
    return out
  }

  private _detectFrequentShake(existing: IntroBehaviorEvent[]): IntroBehaviorEvent[] {
    const ticks = this.shakeTicks
    if (ticks.length < this.cfg.shakeMinCount) return []
    const lateralWindows = existing
      .filter((e) => e.type === 'lateral_scan')
      .map((e) => [e.start_ms, e.end_ms] as const)
    const out: IntroBehaviorEvent[] = []
    let i = 0
    while (i < ticks.length) {
      let j = i
      while (
        j + 1 < ticks.length &&
        ticks[j + 1].tMs - ticks[i].tMs <= this.cfg.shakeWindowMs
      ) {
        j += 1
      }
      const count = j - i + 1
      if (count >= this.cfg.shakeMinCount) {
        const start = ticks[i].tMs
        const end = ticks[j].tMs
        const coveredByLateral = lateralWindows.some(
          ([a, b]) => start >= a - 200 && end <= b + 200,
        )
        // If almost entirely inside a lateral_scan, skip to avoid duplicate semantics.
        if (!coveredByLateral) {
          out.push({
            type: 'frequent_head_shake',
            start_ms: start,
            end_ms: end,
            duration_ms: Math.max(0, end - start),
            count,
            severity: count >= 12 ? 'high' : count >= 10 ? 'medium' : 'low',
            signals: {
              pitch_mean: this._pitchStats(start, end).mean,
              pitch_max: this._pitchStats(start, end).min,
              yaw_range: this._pitchStats(start, end).yawRange,
              valid_frames: this._pitchStats(start, end).n,
              shake_ticks: count,
            },
            evidence_level: 'observed',
            suggestion: suggestionFor('frequent_head_shake'),
          })
        }
        i = j + 1
      } else {
        i += 1
      }
    }
    return out
  }
}

function mergeOverlapping(events: IntroBehaviorEvent[]): IntroBehaviorEvent[] {
  if (!events.length) return []
  const sorted = [...events].sort((a, b) => a.start_ms - b.start_ms)
  const out: IntroBehaviorEvent[] = []
  let cur = { ...sorted[0] }
  for (let i = 1; i < sorted.length; i += 1) {
    const n = sorted[i]
    if (n.start_ms <= cur.end_ms + 500) {
      cur.end_ms = Math.max(cur.end_ms, n.end_ms)
      cur.duration_ms = cur.end_ms - cur.start_ms
      cur.severity =
        cur.severity === 'high' || n.severity === 'high'
          ? 'high'
          : cur.severity === 'medium' || n.severity === 'medium'
            ? 'medium'
            : 'low'
      cur.signals = {
        ...cur.signals,
        valid_frames: (cur.signals.valid_frames || 0) + (n.signals.valid_frames || 0),
      }
    } else {
      out.push(cur)
      cur = { ...n }
    }
  }
  out.push(cur)
  return out
}

export function behaviorTypeLabel(type: string): string {
  switch (type) {
    case 'looking_down':
      return '持续低头'
    case 'repeated_looking_down':
      return '反复低头'
    case 'head_orientation_fixed':
      return '头部朝向长时间固定'
    case 'lateral_scan':
      return '左右反复扫视'
    case 'frequent_head_shake':
      return '频繁晃头'
    case 'appropriate_gesture':
      return '适度手势辅助'
    case 'excessive_gesture':
      return '手势过于频繁'
    case 'repetitive_gesture':
      return '重复手势偏多'
    case 'natural_head_motion':
      return '头部自然活动'
    default:
      return type
  }
}
