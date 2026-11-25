import { onBeforeUnmount, ref } from 'vue'
import { ElMessage } from 'element-plus'

type SpeechRecognitionLike = {
  lang: string
  continuous: boolean
  interimResults: boolean
  start: () => void
  stop: () => void
  abort: () => void
  onresult: ((event: SpeechRecognitionEventLike) => void) | null
  onerror: ((event: { error?: string }) => void) | null
  onend: (() => void) | null
}

type SpeechRecognitionEventLike = {
  resultIndex: number
  results: ArrayLike<{
    isFinal: boolean
    0: { transcript: string }
  }>
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  const w = window as Window & {
    SpeechRecognition?: SpeechRecognitionCtor
    webkitSpeechRecognition?: SpeechRecognitionCtor
  }
  return w.SpeechRecognition || w.webkitSpeechRecognition || null
}

function explainError(err: string): string {
  switch (err) {
    case 'network':
      return '网络异常：浏览器语音识别需联网访问云端服务（Chrome/Edge）。请检查网络、代理或防火墙后重试；也可先用键盘输入。'
    case 'not-allowed':
    case 'service-not-allowed':
      return '麦克风权限被拒绝，请在浏览器地址栏允许本站使用麦克风。'
    case 'no-speech':
      return '未检测到语音，请靠近麦克风再说一次。'
    case 'audio-capture':
      return '找不到可用麦克风，请检查系统录音设备是否已连接。'
    case 'bad-grammar':
    case 'language-not-supported':
      return '当前环境不支持中文语音识别，请换 Chrome/Edge 或改用键盘。'
    case 'aborted':
      return ''
    default:
      return err ? `语音识别中断：${err}` : '语音识别已中断'
  }
}

/**
 * Browser speech-to-text (Chrome/Edge Web Speech API).
 * Note: recognition audio is sent to the browser vendor's cloud service — needs network.
 */
export function useSpeechInput(getText: () => string, setText: (v: string) => void) {
  const listening = ref(false)
  const supported = ref(!!getSpeechRecognitionCtor())
  let recognition: SpeechRecognitionLike | null = null
  let baseBeforeSession = ''
  let wantListen = false
  let networkRetries = 0
  let retryTimer: ReturnType<typeof setTimeout> | null = null

  function clearRetry() {
    if (retryTimer != null) {
      clearTimeout(retryTimer)
      retryTimer = null
    }
  }

  function stop() {
    wantListen = false
    networkRetries = 0
    clearRetry()
    if (!recognition) {
      listening.value = false
      return
    }
    try {
      recognition.stop()
    } catch {
      /* ignore */
    }
    listening.value = false
  }

  function bindHandlers(rec: SpeechRecognitionLike) {
    rec.onresult = (event) => {
      networkRetries = 0
      let finalChunk = ''
      let interim = ''
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const piece = event.results[i][0]?.transcript || ''
        if (event.results[i].isFinal) finalChunk += piece
        else interim += piece
      }
      if (finalChunk) {
        const next = [baseBeforeSession, finalChunk.trim()].filter(Boolean).join(baseBeforeSession ? ' ' : '')
        baseBeforeSession = next
        setText(next)
      } else if (interim) {
        const preview = [baseBeforeSession, interim.trim()].filter(Boolean).join(baseBeforeSession ? ' ' : '')
        setText(preview)
      }
    }

    rec.onerror = (event) => {
      const err = event.error || ''
      listening.value = false

      if (err === 'network' && wantListen && networkRetries < 2) {
        networkRetries += 1
        ElMessage.warning(`语音云服务暂时连不上，正在自动重试（${networkRetries}/2）…`)
        clearRetry()
        retryTimer = setTimeout(() => {
          if (wantListen) startInternal(false)
        }, 800)
        return
      }

      wantListen = false
      networkRetries = 0
      const msg = explainError(err)
      if (!msg) return
      if (err === 'network') ElMessage.error(msg)
      else if (err === 'no-speech') ElMessage.info(msg)
      else if (err === 'not-allowed' || err === 'service-not-allowed' || err === 'audio-capture') {
        ElMessage.error(msg)
      } else ElMessage.warning(msg)
    }

    rec.onend = () => {
      listening.value = false
      // continuous mode often ends after a pause; auto-restart while user still wants listening
      if (wantListen) {
        clearRetry()
        retryTimer = setTimeout(() => {
          if (wantListen) startInternal(false)
        }, 280)
      }
    }
  }

  function startInternal(showToast: boolean) {
    const Ctor = getSpeechRecognitionCtor()
    if (!Ctor) {
      supported.value = false
      wantListen = false
      ElMessage.warning('当前浏览器不支持语音输入，请使用 Chrome / Edge，或改为键盘输入')
      return
    }

    try {
      if (recognition) {
        try {
          recognition.abort()
        } catch {
          /* ignore */
        }
      }
      recognition = new Ctor()
      recognition.lang = 'zh-CN'
      recognition.continuous = true
      recognition.interimResults = true
      bindHandlers(recognition)
      recognition.start()
      listening.value = true
      if (showToast) {
        ElMessage.success('正在听写（需联网）。说完后点「停止语音」结束')
      }
    } catch {
      listening.value = false
      wantListen = false
      ElMessage.error('无法启动语音识别')
    }
  }

  function start() {
    if (listening.value) {
      stop()
      return
    }
    wantListen = true
    networkRetries = 0
    baseBeforeSession = getText().trim()
    startInternal(true)
  }

  function toggle() {
    if (listening.value || wantListen) stop()
    else start()
  }

  onBeforeUnmount(() => {
    wantListen = false
    clearRetry()
    if (recognition) {
      try {
        recognition.abort()
      } catch {
        /* ignore */
      }
    }
  })

  return { listening, supported, start, stop, toggle }
}
