import { onUnmounted, ref, type Ref } from 'vue'

export type UseCameraReturn = {
  cameraOn: Ref<boolean>
  cameraError: Ref<string | null>
  stream: Ref<MediaStream | null>
  startCamera: () => Promise<void>
  stopCamera: () => void
}

function mapCameraError(err: unknown): string {
  if (typeof window === 'undefined') return '当前环境不支持摄像头'
  if (!window.isSecureContext) {
    return '摄像头仅在 HTTPS 或 localhost 下可用，请改用安全访问地址后重试'
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    return '当前浏览器不支持摄像头'
  }
  const name =
    err && typeof err === 'object' && 'name' in err ? String((err as { name?: string }).name) : ''
  if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
    return '摄像头权限被拒绝，请在浏览器地址栏允许本站使用摄像头'
  }
  if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
    return '未检测到摄像头，请确认设备已连接'
  }
  if (name === 'NotReadableError' || name === 'TrackStartError') {
    return '摄像头被其他应用占用，请关闭占用后重试'
  }
  if (name === 'OverconstrainedError' || name === 'ConstraintNotSatisfiedError') {
    return '当前设备不满足摄像头要求，请更换设备后重试'
  }
  if (name === 'SecurityError') {
    return '摄像头仅在 HTTPS 或 localhost 下可用，请改用安全访问地址后重试'
  }
  return '无法开启摄像头，请检查权限与设备后重试'
}

export function useCamera(): UseCameraReturn {
  const cameraOn = ref(false)
  const cameraError = ref<string | null>(null)
  const stream = ref<MediaStream | null>(null)

  function stopCamera() {
    const s = stream.value
    if (s) {
      for (const track of s.getTracks()) {
        try {
          track.stop()
        } catch {
          // ignore
        }
      }
    }
    stream.value = null
    cameraOn.value = false
  }

  async function startCamera() {
    cameraError.value = null
    if (typeof window === 'undefined' || !window.isSecureContext) {
      stopCamera()
      cameraError.value = mapCameraError({ name: 'SecurityError' })
      return
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      stopCamera()
      cameraError.value = '当前浏览器不支持摄像头'
      return
    }
    try {
      const next = await navigator.mediaDevices.getUserMedia({ video: true, audio: false })
      stopCamera()
      stream.value = next
      cameraOn.value = true
      cameraError.value = null
    } catch (err) {
      stopCamera()
      cameraError.value = mapCameraError(err)
    }
  }

  onUnmounted(stopCamera)

  return {
    cameraOn,
    cameraError,
    stream,
    startCamera,
    stopCamera,
  }
}
