/** Pure Face Blendshapes helpers for Phase 3.2 (no MediaPipe I/O). */

export const FACIAL_BLENDSHAPE_KEYS = [
  'mouthSmileLeft',
  'mouthSmileRight',
  'browInnerUp',
  'browDownLeft',
  'browDownRight',
  'jawOpen',
] as const

export type FacialBlendshapeKey = (typeof FACIAL_BLENDSHAPE_KEYS)[number]

export type FacialCategory = {
  categoryName?: string
  score?: number
}

export type FacialMetricSnapshot = {
  available: boolean
  sample_count: number | null
  sample_ratio: number | null
  smile_mean: number | null
  smile_range: number | null
  brow_activity_mean: number | null
  brow_activity_range: number | null
  mouth_activity_mean: number | null
  mouth_activity_range: number | null
  blendshape_keys: string[]
}

export function categoriesToScoreMap(
  categories: FacialCategory[] | null | undefined,
): Record<string, number> {
  const map: Record<string, number> = {}
  if (!Array.isArray(categories)) return map
  for (const c of categories) {
    const name = String(c?.categoryName || '').trim()
    if (!name) continue
    const score = Number(c?.score)
    if (!Number.isFinite(score)) continue
    map[name] = Math.min(1, Math.max(0, score))
  }
  return map
}

/** Smile intensity = (mouthSmileLeft + mouthSmileRight) / 2 */
export function smileIntensity(scores: Record<string, number>): number | null {
  if (!('mouthSmileLeft' in scores) || !('mouthSmileRight' in scores)) return null
  return (scores.mouthSmileLeft + scores.mouthSmileRight) / 2
}

/**
 * Brow activity = mean of browInnerUp, browDownLeft, browDownRight.
 * Fixed口径: always average these three when all present.
 */
export function browActivity(scores: Record<string, number>): number | null {
  if (
    !('browInnerUp' in scores) ||
    !('browDownLeft' in scores) ||
    !('browDownRight' in scores)
  ) {
    return null
  }
  return (scores.browInnerUp + scores.browDownLeft + scores.browDownRight) / 3
}

/** Mouth activity = jawOpen */
export function mouthActivity(scores: Record<string, number>): number | null {
  if (!('jawOpen' in scores)) return null
  return scores.jawOpen
}

export function extractFacialFrameFeatures(
  categories: FacialCategory[] | null | undefined,
): { smile: number; brow: number; mouth: number } | null {
  const map = categoriesToScoreMap(categories)
  const smile = smileIntensity(map)
  const brow = browActivity(map)
  const mouth = mouthActivity(map)
  if (smile == null || brow == null || mouth == null) return null
  return { smile, brow, mouth }
}

export class FacialAccumulator {
  private faceFrames = 0
  private sampleCount = 0
  private smileSum = 0
  private smileMin = Number.POSITIVE_INFINITY
  private smileMax = Number.NEGATIVE_INFINITY
  private browSum = 0
  private browMin = Number.POSITIVE_INFINITY
  private browMax = Number.NEGATIVE_INFINITY
  private mouthSum = 0
  private mouthMin = Number.POSITIVE_INFINITY
  private mouthMax = Number.NEGATIVE_INFINITY

  reset() {
    this.faceFrames = 0
    this.sampleCount = 0
    this.smileSum = 0
    this.smileMin = Number.POSITIVE_INFINITY
    this.smileMax = Number.NEGATIVE_INFINITY
    this.browSum = 0
    this.browMin = Number.POSITIVE_INFINITY
    this.browMax = Number.NEGATIVE_INFINITY
    this.mouthSum = 0
    this.mouthMin = Number.POSITIVE_INFINITY
    this.mouthMax = Number.NEGATIVE_INFINITY
  }

  /** Count a frame where a face was detected (matrix/landmarks). */
  noteFaceFrame() {
    this.faceFrames += 1
  }

  addBlendshapeSample(categories: FacialCategory[] | null | undefined) {
    const feat = extractFacialFrameFeatures(categories)
    if (!feat) return false
    this.sampleCount += 1
    this.smileSum += feat.smile
    this.smileMin = Math.min(this.smileMin, feat.smile)
    this.smileMax = Math.max(this.smileMax, feat.smile)
    this.browSum += feat.brow
    this.browMin = Math.min(this.browMin, feat.brow)
    this.browMax = Math.max(this.browMax, feat.brow)
    this.mouthSum += feat.mouth
    this.mouthMin = Math.min(this.mouthMin, feat.mouth)
    this.mouthMax = Math.max(this.mouthMax, feat.mouth)
    return true
  }

  snapshot(): FacialMetricSnapshot {
    if (this.sampleCount <= 0) {
      return {
        available: false,
        sample_count: null,
        sample_ratio: null,
        smile_mean: null,
        smile_range: null,
        brow_activity_mean: null,
        brow_activity_range: null,
        mouth_activity_mean: null,
        mouth_activity_range: null,
        blendshape_keys: [...FACIAL_BLENDSHAPE_KEYS],
      }
    }
    const n = this.sampleCount
    const ratio =
      this.faceFrames > 0 ? Math.min(1, Math.max(0, n / this.faceFrames)) : null
    return {
      available: true,
      sample_count: n,
      sample_ratio: ratio == null ? null : Math.round(ratio * 1000) / 1000,
      smile_mean: Math.round((this.smileSum / n) * 1000) / 1000,
      smile_range: Math.round((this.smileMax - this.smileMin) * 1000) / 1000,
      brow_activity_mean: Math.round((this.browSum / n) * 1000) / 1000,
      brow_activity_range: Math.round((this.browMax - this.browMin) * 1000) / 1000,
      mouth_activity_mean: Math.round((this.mouthSum / n) * 1000) / 1000,
      mouth_activity_range: Math.round((this.mouthMax - this.mouthMin) * 1000) / 1000,
      blendshape_keys: [...FACIAL_BLENDSHAPE_KEYS],
    }
  }
}
