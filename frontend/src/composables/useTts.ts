import { onBeforeUnmount, ref } from 'vue'

/**
 * Browser speechSynthesis TTS for reading interview questions aloud.
 * No backend / third-party cost in Phase 1.
 */
export function useTts() {
  const speaking = ref(false)
  const supported = ref(
    typeof window !== 'undefined' && typeof window.speechSynthesis !== 'undefined',
  )

  function stop() {
    if (!supported.value) {
      speaking.value = false
      return
    }
    try {
      window.speechSynthesis.cancel()
    } catch {
      /* ignore */
    }
    speaking.value = false
  }

  function speak(text: string) {
    const content = String(text || '').trim()
    if (!supported.value) {
      speaking.value = false
      return false
    }
    if (!content) return false
    stop()
    try {
      const utter = new SpeechSynthesisUtterance(content)
      utter.lang = 'zh-CN'
      utter.rate = 1
      utter.onstart = () => {
        speaking.value = true
      }
      utter.onend = () => {
        speaking.value = false
      }
      utter.onerror = () => {
        speaking.value = false
      }
      window.speechSynthesis.speak(utter)
      speaking.value = true
      return true
    } catch {
      speaking.value = false
      return false
    }
  }

  onBeforeUnmount(() => {
    stop()
  })

  return { speaking, supported, speak, stop }
}
