import { onUnmounted, ref } from 'vue'
import {
  FaceLandmarker,
  FilesetResolver,
  GestureRecognizer,
  type FaceLandmarkerResult,
  type GestureRecognizerResult,
} from '@mediapipe/tasks-vision'
import {
  FacialAccumulator,
  type FacialMetricSnapshot,
} from '@/utils/facialBlendshapes'

export type ModelStatus = 'idle' | 'loading' | 'ready' | 'error'
export type ModelDelegate = 'GPU' | 'CPU'
export type { FacialMetricSnapshot }

function clamp(n: number, min: number, max: number) {
  return Math.min(max, Math.max(min, n))
}

function radToDeg(rad: number) {
  return (rad * 180) / Math.PI
}

function gestureKeySet(result: GestureRecognizerResult | null): string {
  const names = new Set<string>()
  for (const cats of result?.gestures || []) {
    const name = cats?.[0]?.categoryName
    if (name) names.add(name)
  }
  return Array.from(names).sort().join('|')
}

export function useBehaviorMonitor() {
  const modelStatus = ref<ModelStatus>('idle')
  const modelError = ref<string | null>(null)
  const modelDelegate = ref<ModelDelegate | null>(null)
  /** Instantaneous pitch (deg); null when no valid face pose on current frame. */
  const headPitchDeg = ref<number | null>(null)
  /** Instantaneous yaw (deg); null when no valid face pose on current frame. */
  const headYawDeg = ref<number | null>(null)
  const lookDownRatio = ref(0)
  const headShakeCount = ref(0)
  const handRatio = ref(0)
  const gestureChangeCount = ref(0)
  const framesProcessed = ref(0)
  const faceDetected = ref(false)
  const facialSnapshot = ref<FacialMetricSnapshot>({
    available: false,
    sample_count: null,
    sample_ratio: null,
    smile_mean: null,
    smile_range: null,
    brow_activity_mean: null,
    brow_activity_range: null,
    mouth_activity_mean: null,
    mouth_activity_range: null,
    blendshape_keys: [],
  })

  let faceLandmarker: FaceLandmarker | null = null
  let gestureRecognizer: GestureRecognizer | null = null
  let timer: ReturnType<typeof setInterval> | null = null
  let lastDetectAt = 0
  let lastYawDeg: number | null = null
  let lastShakeAt = 0
  let lastGestureKey = ''
  let lookDownFrames = 0
  let handFrames = 0
  let activeVideo: HTMLVideoElement | null = null
  let gesturePrimed = false
  const facialAcc = new FacialAccumulator()

  // MediaPipe 面部变换：低头时 pitch 通常为负。若实测低头为正，将 LOOK_DOWN_SIGN 改为 -1
  const LOOK_DOWN_SIGN = 1

  function publishFacial() {
    facialSnapshot.value = facialAcc.snapshot()
  }

  function resetStats() {
    headPitchDeg.value = null
    headYawDeg.value = null
    lookDownRatio.value = 0
    headShakeCount.value = 0
    handRatio.value = 0
    gestureChangeCount.value = 0
    framesProcessed.value = 0
    faceDetected.value = false
    lastYawDeg = null
    lastShakeAt = 0
    lastGestureKey = ''
    lookDownFrames = 0
    handFrames = 0
    gesturePrimed = false
    facialAcc.reset()
    publishFacial()
  }

  async function createDetectors(
    wasm: Awaited<ReturnType<typeof FilesetResolver.forVisionTasks>>,
    delegate: ModelDelegate,
  ) {
    const face = await FaceLandmarker.createFromOptions(wasm, {
      baseOptions: {
        modelAssetPath: '/mediapipe/models/face_landmarker.task',
        delegate,
      },
      runningMode: 'VIDEO',
      numFaces: 1,
      outputFacialTransformationMatrixes: true,
      outputFaceBlendshapes: true,
    })
    const gesture = await GestureRecognizer.createFromOptions(wasm, {
      baseOptions: {
        modelAssetPath: '/mediapipe/models/gesture_recognizer.task',
        delegate,
      },
      runningMode: 'VIDEO',
      numHands: 2,
    })
    return { face, gesture }
  }

  async function init() {
    if (faceLandmarker && gestureRecognizer && modelStatus.value === 'ready') return
    modelStatus.value = 'loading'
    modelError.value = null
    modelDelegate.value = null
    try {
      const wasm = await FilesetResolver.forVisionTasks('/mediapipe/wasm')
      try {
        const created = await createDetectors(wasm, 'GPU')
        faceLandmarker = created.face
        gestureRecognizer = created.gesture
        modelDelegate.value = 'GPU'
      } catch {
        const created = await createDetectors(wasm, 'CPU')
        faceLandmarker = created.face
        gestureRecognizer = created.gesture
        modelDelegate.value = 'CPU'
      }
      modelStatus.value = 'ready'
    } catch (err) {
      faceLandmarker = null
      gestureRecognizer = null
      modelDelegate.value = null
      modelStatus.value = 'error'
      const msg = err instanceof Error ? err.message : String(err || '')
      if (/fetch|404|Failed to fetch|Load|model/i.test(msg)) {
        modelError.value = '行为模型文件加载失败，请确认 /mediapipe/models 下模型可用'
      } else {
        modelError.value = '行为模型初始化失败，请刷新后重试'
      }
      faceDetected.value = false
      headPitchDeg.value = null
      headYawDeg.value = null
      facialAcc.reset()
      publishFacial()
    }
  }

  function processFrame(video: HTMLVideoElement) {
    if (!faceLandmarker || !gestureRecognizer) return
    const now = performance.now()
    if (now - lastDetectAt < 60) return
    lastDetectAt = now

    let faceResult: FaceLandmarkerResult
    let gestureResult: GestureRecognizerResult
    try {
      faceResult = faceLandmarker.detectForVideo(video, now)
      gestureResult = gestureRecognizer.recognizeForVideo(video, now)
    } catch {
      // Detection failure must not wipe prior posture/gesture counters for this question.
      return
    }

    framesProcessed.value += 1
    const total = framesProcessed.value

    const matrix = faceResult.facialTransformationMatrixes?.[0]
    const m = matrix?.data
    const hasFacePose = !!(m && m.length >= 11)
    const hasLandmarks = (faceResult.faceLandmarks?.[0]?.length || 0) > 0
    faceDetected.value = hasFacePose || hasLandmarks
    if (hasFacePose || hasLandmarks) {
      facialAcc.noteFaceFrame()
    }

    if (hasFacePose && m) {
      const r00 = m[0]
      const r10 = m[1]
      const r21 = m[6]
      const pitchRad = Math.asin(clamp(-r21, -1, 1)) * LOOK_DOWN_SIGN
      const yawRad = Math.atan2(r10, r00)
      const pitchDeg = radToDeg(pitchRad)
      const yawDeg = radToDeg(yawRad)
      headPitchDeg.value = pitchDeg
      headYawDeg.value = yawDeg

      if (pitchDeg < -15) lookDownFrames += 1
      lookDownRatio.value = lookDownFrames / total

      if (lastYawDeg != null) {
        const delta = Math.abs(yawDeg - lastYawDeg)
        if (delta > 6 && now - lastShakeAt > 500) {
          headShakeCount.value += 1
          lastShakeAt = now
        }
      }
      lastYawDeg = yawDeg
    } else {
      headPitchDeg.value = null
      headYawDeg.value = null
    }

    // Facial blendshapes: isolated try so failure never blocks posture/gesture.
    try {
      const blend = faceResult.faceBlendshapes?.[0]
      const cats = blend?.categories
      if (cats && cats.length) {
        facialAcc.addBlendshapeSample(cats)
      }
    } catch {
      // ignore facial-only errors
    }
    publishFacial()

    const hasHand = (gestureResult.gestures?.length || 0) > 0
    if (hasHand) handFrames += 1
    handRatio.value = handFrames / total

    const gKey = gestureKeySet(gestureResult)
    if (!gesturePrimed) {
      lastGestureKey = gKey
      gesturePrimed = true
    } else if (gKey !== lastGestureKey) {
      gestureChangeCount.value += 1
      lastGestureKey = gKey
    }
  }

  async function waitVideoReady(video: HTMLVideoElement) {
    if (video.readyState >= 2) return
    await new Promise<void>((resolve) => {
      const onReady = () => {
        video.removeEventListener('loadeddata', onReady)
        resolve()
      }
      video.addEventListener('loadeddata', onReady)
    })
  }

  async function start(video: HTMLVideoElement) {
    activeVideo = video
    await waitVideoReady(video)
    if (!faceLandmarker || !gestureRecognizer || modelStatus.value !== 'ready') {
      await init()
    }
    if (modelStatus.value !== 'ready' || !faceLandmarker || !gestureRecognizer) return
    if (timer) clearInterval(timer)
    timer = setInterval(() => {
      if (!activeVideo) return
      processFrame(activeVideo)
    }, 100)
  }

  function stop() {
    if (timer) {
      clearInterval(timer)
      timer = null
    }
    activeVideo = null
    try {
      faceLandmarker?.close()
    } catch {
      // ignore
    }
    try {
      gestureRecognizer?.close()
    } catch {
      // ignore
    }
    faceLandmarker = null
    gestureRecognizer = null
    lastDetectAt = 0
    modelStatus.value = 'idle'
    modelError.value = null
    modelDelegate.value = null
    faceDetected.value = false
    headPitchDeg.value = null
    headYawDeg.value = null
  }

  function getFacialSnapshot(): FacialMetricSnapshot {
    return facialAcc.snapshot()
  }

  onUnmounted(stop)

  return {
    modelStatus,
    modelError,
    modelDelegate,
    headPitchDeg,
    headYawDeg,
    lookDownRatio,
    headShakeCount,
    handRatio,
    gestureChangeCount,
    framesProcessed,
    faceDetected,
    facialSnapshot,
    getFacialSnapshot,
    init,
    start,
    stop,
    resetStats,
  }
}
