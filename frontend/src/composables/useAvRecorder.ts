/**
 * Intro-practice only: synchronized camera + microphone MediaRecorder.
 * Does not modify interview useCamera / useAudioRecorder.
 * Never uploads video blobs.
 */
import { computed, onBeforeUnmount, ref, shallowRef, type Ref } from 'vue'
import {
  buildAvDownloadFilename,
  extensionForAvMime,
  pickAvMimeType,
} from '@/composables/avRecorderMime'
import {
  pickAudioMimeType,
  resolveAudioForUpload,
  type ExtractedAudio,
} from '@/composables/extractAvAudio'

export type AvRecorderState =
  | 'idle'
  | 'requesting'
  | 'ready'
  | 'recording'
  | 'recorded'
  | 'error'

export type AvRecordingResult = {
  blob: Blob
  mimeType: string
  extension: string
  durationMs: number
  objectUrl: string
  /** Audio-only MediaRecorder output from the same live stream (preferred for ASR). */
  audioBlob: Blob | null
  audioMimeType: string | null
}

function mapAvError(err: unknown): string {
  if (typeof window === 'undefined') return '当前环境不支持音视频录制'
  if (!window.isSecureContext) {
    return '摄像头与麦克风仅在 HTTPS 或 localhost 下可用，请改用安全访问地址后重试'
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    return '当前浏览器不支持摄像头/麦克风'
  }
  const name =
    err && typeof err === 'object' && 'name' in err ? String((err as { name?: string }).name) : ''
  if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
    return '摄像头或麦克风权限被拒绝，请在浏览器地址栏允许本站使用后重试'
  }
  if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
    return '未检测到摄像头或麦克风，请确认设备已连接后重试'
  }
  if (name === 'NotReadableError' || name === 'TrackStartError') {
    return '摄像头或麦克风被其他应用占用，请关闭占用后重试'
  }
  if (name === 'OverconstrainedError' || name === 'ConstraintNotSatisfiedError') {
    return '当前设备不满足录制要求，请更换设备后重试'
  }
  if (name === 'SecurityError') {
    return '摄像头与麦克风仅在 HTTPS 或 localhost 下可用，请改用安全访问地址后重试'
  }
  return '无法初始化音视频设备，请检查权限与设备后重试'
}

export function useAvRecorder() {
  const state = ref<AvRecorderState>('idle')
  const error = ref<string | null>(null)
  const stream = shallowRef<MediaStream | null>(null)
  const recorded = shallowRef<AvRecordingResult | null>(null)
  const elapsedMs = ref(0)
  const mimeType = ref('')
  const previewEl: Ref<HTMLVideoElement | null> = ref(null)

  let recorder: MediaRecorder | null = null
  let chunks: BlobPart[] = []
  let audioRecorder: MediaRecorder | null = null
  let audioChunks: BlobPart[] = []
  let audioMime = ''
  let startedAt = 0
  let endedAt = 0
  let tickTimer: ReturnType<typeof setInterval> | null = null
  let disposed = false
  let initSeq = 0

  const supported = computed(
    () =>
      typeof window !== 'undefined' &&
      typeof MediaRecorder !== 'undefined' &&
      !!navigator.mediaDevices?.getUserMedia,
  )

  const isLive = computed(
    () => state.value === 'ready' || state.value === 'recording' || state.value === 'requesting',
  )
  const canStart = computed(() => state.value === 'ready')
  const canStop = computed(() => state.value === 'recording')
  const canReRecord = computed(() => state.value === 'recorded')
  const canDownload = computed(() => state.value === 'recorded' && !!recorded.value?.blob?.size)
  const playbackUrl = computed(() => recorded.value?.objectUrl ?? null)
  const durationMs = computed(() => recorded.value?.durationMs ?? 0)

  function clearTick() {
    if (tickTimer != null) {
      clearInterval(tickTimer)
      tickTimer = null
    }
  }

  function stopTracks() {
    const s = stream.value
    if (!s) return
    for (const track of s.getTracks()) {
      try {
        track.stop()
      } catch {
        /* ignore */
      }
    }
    stream.value = null
  }

  function revokeRecorded() {
    const prev = recorded.value
    if (prev?.objectUrl) {
      try {
        URL.revokeObjectURL(prev.objectUrl)
      } catch {
        /* ignore */
      }
    }
    recorded.value = null
  }

  function detachPreview() {
    const el = previewEl.value
    if (!el) return
    try {
      el.pause()
    } catch {
      /* ignore */
    }
    try {
      el.srcObject = null
    } catch {
      /* ignore */
    }
  }

  function attachPreview() {
    const el = previewEl.value
    const s = stream.value
    if (!el || !s) return
    if (el.srcObject !== s) {
      el.srcObject = s
    }
    el.muted = true
    el.playsInline = true
    void el.play().catch(() => {
      /* autoplay may be blocked briefly; user gesture will recover */
    })
  }

  function bindPreview(el: HTMLVideoElement | null) {
    previewEl.value = el
    if (el && stream.value && state.value !== 'recorded') {
      attachPreview()
    }
  }

  function resetRecorderOnly() {
    recorder = null
    chunks = []
    audioRecorder = null
    audioChunks = []
    audioMime = ''
    startedAt = 0
    endedAt = 0
    clearTick()
  }

  function stopAudioRecorderSoft() {
    try {
      if (audioRecorder && audioRecorder.state !== 'inactive') {
        audioRecorder.ondataavailable = null
        audioRecorder.onstop = null
        audioRecorder.onerror = null
        audioRecorder.stop()
      }
    } catch {
      /* ignore */
    }
    audioRecorder = null
  }

  async function initDevices(): Promise<boolean> {
    if (disposed) return false
    if (state.value === 'recording') {
      error.value = '录制进行中，无法重新初始化设备'
      return false
    }
    if (state.value === 'requesting') return false

    error.value = null
    if (!supported.value) {
      state.value = 'error'
      error.value = '当前浏览器不支持音视频录制，请使用 Chrome / Edge'
      return false
    }
    if (typeof window !== 'undefined' && !window.isSecureContext) {
      state.value = 'error'
      error.value = mapAvError({ name: 'SecurityError' })
      return false
    }

    const seq = ++initSeq
    state.value = 'requesting'
    revokeRecorded()
    detachPreview()
    stopTracks()
    resetRecorderOnly()
    elapsedMs.value = 0

    try {
      const next = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user' },
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
        },
      })
      if (disposed || seq !== initSeq) {
        for (const track of next.getTracks()) {
          try {
            track.stop()
          } catch {
            /* ignore */
          }
        }
        return false
      }
      if (!next.getVideoTracks().length) {
        for (const track of next.getTracks()) track.stop()
        state.value = 'error'
        error.value = '未获取到摄像头画面，请检查摄像头后重试'
        return false
      }
      if (!next.getAudioTracks().length) {
        for (const track of next.getTracks()) track.stop()
        state.value = 'error'
        error.value = '未获取到麦克风音频，请检查麦克风后重试'
        return false
      }
      stream.value = next
      mimeType.value = pickAvMimeType()
      state.value = 'ready'
      error.value = null
      attachPreview()
      return true
    } catch (err) {
      if (disposed || seq !== initSeq) return false
      stopTracks()
      state.value = 'error'
      error.value = mapAvError(err)
      return false
    }
  }

  async function startRecording(): Promise<boolean> {
    error.value = null
    if (state.value === 'recording') return true
    if (state.value !== 'ready' || !stream.value) {
      error.value = '请先完成摄像头与麦克风授权'
      return false
    }
    if (typeof MediaRecorder === 'undefined') {
      state.value = 'error'
      error.value = '当前浏览器不支持 MediaRecorder'
      return false
    }

    // Never re-init MediaRecorder mid-session unexpectedly.
    if (recorder && recorder.state !== 'inactive') {
      error.value = '录制器已在运行'
      return false
    }

    revokeRecorded()
    chunks = []
    const preferred = mimeType.value || pickAvMimeType()
    try {
      recorder = preferred
        ? new MediaRecorder(stream.value, { mimeType: preferred })
        : new MediaRecorder(stream.value)
    } catch {
      try {
        recorder = new MediaRecorder(stream.value)
      } catch {
        state.value = 'error'
        error.value = '无法启动录制（MediaRecorder 初始化失败）'
        recorder = null
        return false
      }
    }

    mimeType.value = recorder.mimeType || preferred || 'video/webm'
    recorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) chunks.push(ev.data)
    }
    recorder.onerror = () => {
      error.value = '录制过程中发生错误，请重试'
      clearTick()
      if (state.value === 'recording') state.value = 'error'
    }

    // Parallel audio-only recorder on the same live audio tracks (for ASR upload).
    audioChunks = []
    audioMime = ''
    audioRecorder = null
    try {
      const audioTracks = stream.value.getAudioTracks()
      if (audioTracks.length) {
        const audioStream = new MediaStream(audioTracks)
        const aPreferred = pickAudioMimeType()
        audioRecorder = aPreferred
          ? new MediaRecorder(audioStream, { mimeType: aPreferred })
          : new MediaRecorder(audioStream)
        audioMime = audioRecorder.mimeType || aPreferred || 'audio/webm'
        audioRecorder.ondataavailable = (ev) => {
          if (ev.data && ev.data.size > 0) audioChunks.push(ev.data)
        }
      }
    } catch {
      audioRecorder = null
      audioChunks = []
      audioMime = ''
    }

    try {
      recorder.start(250)
      if (audioRecorder) {
        try {
          audioRecorder.start(250)
        } catch {
          audioRecorder = null
          audioChunks = []
          audioMime = ''
        }
      }
    } catch {
      stopAudioRecorderSoft()
      state.value = 'error'
      error.value = '无法开始录制'
      resetRecorderOnly()
      return false
    }

    startedAt = performance.now()
    endedAt = 0
    elapsedMs.value = 0
    state.value = 'recording'
    clearTick()
    tickTimer = setInterval(() => {
      if (startedAt) elapsedMs.value = Math.max(0, Math.round(performance.now() - startedAt))
    }, 200)
    attachPreview()
    return true
  }

  function stopRecording(): Promise<AvRecordingResult | null> {
    return new Promise((resolve) => {
      if (!recorder || recorder.state === 'inactive') {
        clearTick()
        resolve(null)
        return
      }
      if (state.value !== 'recording') {
        resolve(null)
        return
      }

      const rec = recorder
      const aRec = audioRecorder
      let avStopped = false
      let audioStopped = !aRec || aRec.state === 'inactive'
      let settled = false

      const finish = () => {
        if (settled || !avStopped || !audioStopped) return
        settled = true
        clearTick()
        endedAt = performance.now()
        const duration = Math.max(0, Math.round(endedAt - startedAt))
        elapsedMs.value = duration
        const type = mimeType.value || rec.mimeType || 'video/webm'
        const blob = new Blob(chunks, { type })
        const aType = audioMime || aRec?.mimeType || 'audio/webm'
        const audioBlob =
          audioChunks.length > 0 ? new Blob(audioChunks, { type: aType }) : null
        resetRecorderOnly()

        if (!blob.size) {
          error.value = '录制结果为空，请重新录制'
          state.value = stream.value ? 'ready' : 'error'
          resolve(null)
          return
        }

        revokeRecorded()
        const objectUrl = URL.createObjectURL(blob)
        const result: AvRecordingResult = {
          blob,
          mimeType: type,
          extension: extensionForAvMime(type),
          durationMs: duration,
          objectUrl,
          audioBlob: audioBlob && audioBlob.size > 0 ? audioBlob : null,
          audioMimeType: audioBlob && audioBlob.size > 0 ? aType : null,
        }
        recorded.value = result
        mimeType.value = type
        state.value = 'recorded'
        detachPreview()
        resolve(result)
      }

      rec.onstop = () => {
        avStopped = true
        finish()
      }
      if (aRec && aRec.state !== 'inactive') {
        aRec.onstop = () => {
          audioStopped = true
          finish()
        }
      } else {
        audioStopped = true
      }

      try {
        if (rec.state === 'recording') {
          try {
            rec.requestData()
          } catch {
            /* optional */
          }
        }
        if (aRec && aRec.state === 'recording') {
          try {
            aRec.requestData()
          } catch {
            /* optional */
          }
        }
        rec.stop()
        if (aRec && aRec.state !== 'inactive') {
          try {
            aRec.stop()
          } catch {
            audioStopped = true
            finish()
          }
        }
      } catch {
        clearTick()
        stopAudioRecorderSoft()
        resetRecorderOnly()
        state.value = stream.value ? 'ready' : 'error'
        error.value = '停止录制失败，请重试'
        resolve(null)
      }
    })
  }

  /** Build an uploadable audio Blob without sending the video. */
  async function extractAudioForUpload(): Promise<ExtractedAudio> {
    const cur = recorded.value
    if (!cur?.blob?.size) {
      throw new Error('请先完成录制再进行语音分析')
    }
    return resolveAudioForUpload({
      audioBlob: cur.audioBlob,
      audioMimeType: cur.audioMimeType,
      videoBlob: cur.blob,
      durationMs: cur.durationMs,
    })
  }

  async function reRecord(): Promise<boolean> {
    if (state.value === 'recording') {
      error.value = '请先停止当前录制'
      return false
    }
    revokeRecorded()
    resetRecorderOnly()
    elapsedMs.value = 0
    error.value = null
    if (!stream.value || stream.value.getTracks().every((t) => t.readyState === 'ended')) {
      return initDevices()
    }
    state.value = 'ready'
    attachPreview()
    return true
  }

  function downloadRecording(): boolean {
    const cur = recorded.value
    if (!cur?.objectUrl || !cur.blob.size) {
      error.value = '没有可下载的视频'
      return false
    }
    try {
      const a = document.createElement('a')
      a.href = cur.objectUrl
      a.download = buildAvDownloadFilename(cur.mimeType)
      a.rel = 'noopener'
      a.style.display = 'none'
      document.body.appendChild(a)
      a.click()
      a.remove()
      return true
    } catch {
      error.value = '下载失败，请重试'
      return false
    }
  }

  /** Soft release: stop tracks / revoke URLs, keep composable reusable. */
  function releaseDevices() {
    initSeq += 1
    clearTick()
    try {
      if (recorder && recorder.state !== 'inactive') {
        recorder.ondataavailable = null
        recorder.onstop = null
        recorder.onerror = null
        recorder.stop()
      }
    } catch {
      /* ignore */
    }
    stopAudioRecorderSoft()
    resetRecorderOnly()
    revokeRecorded()
    detachPreview()
    stopTracks()
    elapsedMs.value = 0
    mimeType.value = ''
    error.value = null
    state.value = 'idle'
  }

  function dispose() {
    if (disposed) return
    disposed = true
    releaseDevices()
    previewEl.value = null
  }

  onBeforeUnmount(() => {
    dispose()
  })

  return {
    state,
    error,
    supported,
    stream,
    recorded,
    elapsedMs,
    durationMs,
    mimeType,
    playbackUrl,
    isLive,
    canStart,
    canStop,
    canReRecord,
    canDownload,
    bindPreview,
    initDevices,
    startRecording,
    stopRecording,
    reRecord,
    downloadRecording,
    extractAudioForUpload,
    releaseDevices,
    dispose,
  }
}
