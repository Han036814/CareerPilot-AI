/**
 * Intro-practice only: FaceLandmarker + GestureRecognizer monitor.
 * Does not modify interview useBehaviorMonitor.
 */
import { computed, onBeforeUnmount, ref, shallowRef } from 'vue'
import {
  FaceLandmarker,
  FilesetResolver,
  GestureRecognizer,
  type FaceLandmarkerResult,
  type GestureRecognizerResult,
} from '@mediapipe/tasks-vision'
import {
  IntroBehaviorDetector,
  type IntroBehaviorEvent,
  type IntroBehaviorReport,
} from '@/utils/introBehaviorDetect'

export type IntroModelStatus = 'idle' | 'loading' | 'ready' | 'error'
export type IntroModelDelegate = 'GPU' | 'CPU'

function clamp(n: number, min: number, max: number) {
  return Math.min(max, Math.max(min, n))
}

function radToDeg(rad: number) {
  return (rad * 180) / Math.PI
}

function primaryGestureName(result: GestureRecognizerResult | null): string {
  for (const cats of result?.gestures || []) {
    const name = cats?.[0]?.categoryName
    if (name && name.toLowerCase() !== 'none') return name
  }
  return ''
}

export function useIntroBehaviorMonitor() {
  const modelStatus = ref<IntroModelStatus>('idle')
  const modelError = ref<string | null>(null)
  const modelDelegate = ref<IntroModelDelegate | null>(null)
  const headPitchDeg = ref<number | null>(null)
  const headYawDeg = ref<number | null>(null)
  const faceDetected = ref(false)
  const framesProcessed = ref(0)
  const validFaceFrames = ref(0)
  const handVisibleRatio = ref(0)
  const gestureChangeCount = ref(0)
  const monitoring = ref(false)
  const report = shallowRef<IntroBehaviorReport | null>(null)
  const liveEvents = shallowRef<IntroBehaviorEvent[]>([])

  const coverageRatio = computed(() => {
    if (framesProcessed.value <= 0) return 0
    return Math.round((validFaceFrames.value / framesProcessed.value) * 1000) / 1000
  })

  let faceLandmarker: FaceLandmarker | null = null
  let gestureRecognizer: GestureRecognizer | null = null
  let gestureReady = false
  let timer: ReturnType<typeof setInterval> | null = null
  let lastDetectAt = 0
  let activeVideo: HTMLVideoElement | null = null
  let recordingStartedAt: number | null = null
  let detector = new IntroBehaviorDetector()
  let handFrames = 0
  // Same convention as interview monitor: looking down → negative pitch.
  const LOOK_DOWN_SIGN = 1

  async function createFace(
    wasm: Awaited<ReturnType<typeof FilesetResolver.forVisionTasks>>,
    delegate: IntroModelDelegate,
  ) {
    return FaceLandmarker.createFromOptions(wasm, {
      baseOptions: {
        modelAssetPath: '/mediapipe/models/face_landmarker.task',
        delegate,
      },
      runningMode: 'VIDEO',
      numFaces: 1,
      outputFacialTransformationMatrixes: true,
      outputFaceBlendshapes: false,
    })
  }

  async function createGesture(
    wasm: Awaited<ReturnType<typeof FilesetResolver.forVisionTasks>>,
    delegate: IntroModelDelegate,
  ) {
    return GestureRecognizer.createFromOptions(wasm, {
      baseOptions: {
        modelAssetPath: '/mediapipe/models/gesture_recognizer.task',
        delegate,
      },
      runningMode: 'VIDEO',
      numHands: 2,
    })
  }

  async function init() {
    if (faceLandmarker && modelStatus.value === 'ready') return true
    modelStatus.value = 'loading'
    modelError.value = null
    modelDelegate.value = null
    gestureReady = false
    try {
      const wasm = await FilesetResolver.forVisionTasks('/mediapipe/wasm')
      try {
        faceLandmarker = await createFace(wasm, 'GPU')
        modelDelegate.value = 'GPU'
      } catch {
        faceLandmarker = await createFace(wasm, 'CPU')
        modelDelegate.value = 'CPU'
      }
      // Gesture is best-effort: face head-pose must still work if gesture model fails.
      try {
        const delegate = modelDelegate.value || 'CPU'
        gestureRecognizer = await createGesture(wasm, delegate)
        gestureReady = true
      } catch (gestureErr) {
        gestureRecognizer = null
        gestureReady = false
        console.warn('[intro-behavior] GestureRecognizer unavailable', gestureErr)
      }
      modelStatus.value = 'ready'
      return true
    } catch (err) {
      faceLandmarker = null
      gestureRecognizer = null
      gestureReady = false
      modelDelegate.value = null
      modelStatus.value = 'error'
      const msg = err instanceof Error ? err.message : String(err || '')
      if (/fetch|404|Failed to fetch|Load|model/i.test(msg)) {
        modelError.value = '行为模型文件加载失败，请确认 /mediapipe/models 下模型可用'
      } else {
        modelError.value = '行为模型初始化失败，请刷新后重试'
      }
      return false
    }
  }

  function processFrame(video: HTMLVideoElement) {
    if (!faceLandmarker || recordingStartedAt == null) return
    const now = performance.now()
    if (now - lastDetectAt < 90) return
    lastDetectAt = now
    const tMs = Math.max(0, Math.round(now - recordingStartedAt))

    let faceResult: FaceLandmarkerResult
    try {
      faceResult = faceLandmarker.detectForVideo(video, now)
    } catch {
      return
    }

    let gestureResult: GestureRecognizerResult | null = null
    let gestureAvailable = false
    if (gestureReady && gestureRecognizer) {
      try {
        gestureResult = gestureRecognizer.recognizeForVideo(video, now)
        gestureAvailable = true
      } catch {
        gestureResult = null
        gestureAvailable = false
      }
    }

    framesProcessed.value += 1
    const matrix = faceResult.facialTransformationMatrixes?.[0]
    const m = matrix?.data
    const hasFacePose = !!(m && m.length >= 11)
    faceDetected.value = hasFacePose

    const handVisible = (gestureResult?.gestures?.length || 0) > 0
    if (handVisible) handFrames += 1
    handVisibleRatio.value =
      framesProcessed.value > 0
        ? Math.round((handFrames / framesProcessed.value) * 1000) / 1000
        : 0
    const gestureName = primaryGestureName(gestureResult)

    if (hasFacePose && m) {
      validFaceFrames.value += 1
      const r00 = m[0]
      const r10 = m[1]
      const r21 = m[6]
      const pitchRad = Math.asin(clamp(-r21, -1, 1)) * LOOK_DOWN_SIGN
      const yawRad = Math.atan2(r10, r00)
      const pitchDeg = radToDeg(pitchRad)
      const yawDeg = radToDeg(yawRad)
      headPitchDeg.value = pitchDeg
      headYawDeg.value = yawDeg
      detector.push({
        tMs,
        pitchDeg,
        yawDeg,
        faceValid: true,
        handVisible,
        gestureName,
        gestureAvailable,
      })
    } else {
      headPitchDeg.value = null
      headYawDeg.value = null
      detector.push({
        tMs,
        pitchDeg: null,
        yawDeg: null,
        faceValid: false,
        handVisible,
        gestureName,
        gestureAvailable,
      })
    }
  }

  async function startMonitoring(video: HTMLVideoElement) {
    activeVideo = video
    report.value = null
    liveEvents.value = []
    detector.reset()
    framesProcessed.value = 0
    validFaceFrames.value = 0
    handFrames = 0
    handVisibleRatio.value = 0
    gestureChangeCount.value = 0
    headPitchDeg.value = null
    headYawDeg.value = null
    faceDetected.value = false
    recordingStartedAt = performance.now()

    if (!faceLandmarker || modelStatus.value !== 'ready') {
      const ok = await init()
      if (!ok) {
        monitoring.value = false
        return false
      }
    }

    if (timer) clearInterval(timer)
    monitoring.value = true
    timer = setInterval(() => {
      if (!activeVideo || !monitoring.value) return
      processFrame(activeVideo)
    }, 100)
    return true
  }

  function stopMonitoring(): IntroBehaviorReport {
    monitoring.value = false
    if (timer) {
      clearInterval(timer)
      timer = null
    }
    const endMs =
      recordingStartedAt != null
        ? Math.max(0, Math.round(performance.now() - recordingStartedAt))
        : undefined
    const finalized = detector.finalize(endMs)
    report.value = finalized
    liveEvents.value = finalized.events
    gestureChangeCount.value = finalized.coverage.hands.gesture_change_count
    handVisibleRatio.value = finalized.coverage.hands.visible_ratio
    recordingStartedAt = null
    activeVideo = null
    lastDetectAt = 0
    return finalized
  }

  function clearReport() {
    report.value = null
    liveEvents.value = []
    detector.reset()
    framesProcessed.value = 0
    validFaceFrames.value = 0
    handFrames = 0
    handVisibleRatio.value = 0
    gestureChangeCount.value = 0
  }

  function dispose() {
    stopMonitoring()
    clearReport()
    try {
      faceLandmarker?.close()
    } catch {
      /* ignore */
    }
    try {
      gestureRecognizer?.close()
    } catch {
      /* ignore */
    }
    faceLandmarker = null
    gestureRecognizer = null
    gestureReady = false
    modelStatus.value = 'idle'
    modelError.value = null
    modelDelegate.value = null
  }

  onBeforeUnmount(() => {
    dispose()
  })

  return {
    modelStatus,
    modelError,
    modelDelegate,
    headPitchDeg,
    headYawDeg,
    faceDetected,
    framesProcessed,
    validFaceFrames,
    handVisibleRatio,
    gestureChangeCount,
    coverageRatio,
    monitoring,
    report,
    liveEvents,
    init,
    startMonitoring,
    stopMonitoring,
    clearReport,
    dispose,
  }
}
