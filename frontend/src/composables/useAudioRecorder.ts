import { onBeforeUnmount, ref } from 'vue'

export type RecordedAudio = {
  blob: Blob
  mimeType: string
  extension: string
  durationMs: number
}

function pickMimeType(): string {
  if (typeof MediaRecorder === 'undefined') return ''
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/ogg;codecs=opus',
    'audio/mp4',
  ]
  for (const type of candidates) {
    try {
      if (MediaRecorder.isTypeSupported(type)) return type
    } catch {
      /* ignore */
    }
  }
  return ''
}

function extensionForMime(mime: string): string {
  const base = (mime || '').split(';')[0].trim().toLowerCase()
  if (base === 'audio/mp4' || base === 'video/mp4') return 'm4a'
  if (base === 'audio/ogg' || base === 'application/ogg') return 'ogg'
  if (base.includes('webm')) return 'webm'
  return 'webm'
}

function mapMicError(err: unknown): string {
  if (typeof window !== 'undefined' && !window.isSecureContext) {
    return '麦克风仅在 HTTPS 或 localhost 下可用'
  }
  const name =
    err && typeof err === 'object' && 'name' in err ? String((err as { name?: string }).name) : ''
  if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
    return '麦克风权限被拒绝，请在浏览器地址栏允许本站使用麦克风'
  }
  if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
    return '未检测到麦克风，请确认设备已连接'
  }
  if (name === 'NotReadableError' || name === 'TrackStartError') {
    return '麦克风被其他应用占用，请关闭占用后重试'
  }
  if (name === 'SecurityError') {
    return '麦克风仅在 HTTPS 或 localhost 下可用'
  }
  return '无法启动录音，请检查麦克风权限后重试'
}

/**
 * Independent microphone recorder (MediaRecorder). Does not touch camera stream.
 */
export function useAudioRecorder() {
  const recording = ref(false)
  const supported = ref(
    typeof window !== 'undefined' &&
      typeof MediaRecorder !== 'undefined' &&
      !!navigator.mediaDevices?.getUserMedia,
  )
  const error = ref<string | null>(null)

  let mediaStream: MediaStream | null = null
  let recorder: MediaRecorder | null = null
  let chunks: BlobPart[] = []
  let startedAt = 0
  let mimeType = ''

  function releaseStream() {
    if (mediaStream) {
      for (const track of mediaStream.getTracks()) {
        try {
          track.stop()
        } catch {
          /* ignore */
        }
      }
    }
    mediaStream = null
  }

  function resetRecorder() {
    recorder = null
    chunks = []
    startedAt = 0
    recording.value = false
  }

  async function start(): Promise<boolean> {
    error.value = null
    if (!supported.value) {
      error.value = '当前浏览器不支持录音，请使用 Chrome / Edge'
      return false
    }
    if (recording.value) return true

    mimeType = pickMimeType()
    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
        },
        video: false,
      })
    } catch (err) {
      error.value = mapMicError(err)
      releaseStream()
      return false
    }

    try {
      chunks = []
      recorder = mimeType
        ? new MediaRecorder(mediaStream, { mimeType })
        : new MediaRecorder(mediaStream)
      mimeType = recorder.mimeType || mimeType || 'audio/webm'
      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data)
      }
      recorder.start(250)
      startedAt = performance.now()
      recording.value = true
      return true
    } catch {
      error.value = '无法启动录音（MediaRecorder 初始化失败）'
      releaseStream()
      resetRecorder()
      return false
    }
  }

  function stop(): Promise<RecordedAudio | null> {
    return new Promise((resolve) => {
      if (!recorder || recorder.state === 'inactive') {
        releaseStream()
        resetRecorder()
        resolve(null)
        return
      }

      const rec = recorder
      const finish = () => {
        const durationMs = Math.max(0, Math.round(performance.now() - startedAt))
        const type = mimeType || rec.mimeType || 'audio/webm'
        const blob = new Blob(chunks, { type })
        releaseStream()
        resetRecorder()
        if (!blob.size) {
          error.value = '录音为空，请重新录制'
          resolve(null)
          return
        }
        resolve({
          blob,
          mimeType: type,
          extension: extensionForMime(type),
          durationMs,
        })
      }

      rec.onstop = () => finish()
      try {
        rec.stop()
      } catch {
        releaseStream()
        resetRecorder()
        resolve(null)
      }
    })
  }

  function cancel() {
    try {
      if (recorder && recorder.state !== 'inactive') recorder.stop()
    } catch {
      /* ignore */
    }
    releaseStream()
    resetRecorder()
  }

  onBeforeUnmount(() => {
    cancel()
  })

  return {
    recording,
    supported,
    error,
    start,
    stop,
    cancel,
  }
}
