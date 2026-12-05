/**
 * Extract uploadable audio from an intro-practice recording.
 * Prefer a parallel audio-only MediaRecorder blob; fall back to Web Audio decode → WAV.
 * Never renames a video container MIME to pretend it is audio-only.
 */

export type ExtractedAudio = {
  blob: Blob
  mimeType: string
  extension: string
  /** parallel_recorder | web_audio_wav */
  method: 'parallel_recorder' | 'web_audio_wav'
  durationMs: number | null
}

const AUDIO_MIME_CANDIDATES = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/ogg;codecs=opus',
  'audio/mp4',
] as const

export function pickAudioMimeType(
  isTypeSupported: (type: string) => boolean = (type) => {
    if (typeof MediaRecorder === 'undefined') return false
    try {
      return MediaRecorder.isTypeSupported(type)
    } catch {
      return false
    }
  },
): string {
  for (const type of AUDIO_MIME_CANDIDATES) {
    if (isTypeSupported(type)) return type
  }
  return ''
}

export function extensionForAudioMime(mime: string): string {
  const base = (mime || '').split(';')[0].trim().toLowerCase()
  if (base === 'audio/mp4' || base === 'video/mp4') return 'm4a'
  if (base === 'audio/ogg' || base === 'application/ogg') return 'ogg'
  if (base === 'audio/wav' || base === 'audio/x-wav' || base === 'audio/wave') return 'wav'
  if (base.includes('webm')) return 'webm'
  return 'webm'
}

function writeString(view: DataView, offset: number, str: string) {
  for (let i = 0; i < str.length; i += 1) view.setUint8(offset + i, str.charCodeAt(i))
}

/** Encode AudioBuffer as 16-bit PCM mono/stereo WAV (no external deps). */
export function audioBufferToWavBlob(buffer: AudioBuffer): Blob {
  const numChannels = buffer.numberOfChannels > 1 ? 2 : 1
  const sampleRate = buffer.sampleRate
  const samples = buffer.length
  const bytesPerSample = 2
  const blockAlign = numChannels * bytesPerSample
  const dataSize = samples * blockAlign
  const arrayBuffer = new ArrayBuffer(44 + dataSize)
  const view = new DataView(arrayBuffer)

  writeString(view, 0, 'RIFF')
  view.setUint32(4, 36 + dataSize, true)
  writeString(view, 8, 'WAVE')
  writeString(view, 12, 'fmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, numChannels, true)
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * blockAlign, true)
  view.setUint16(32, blockAlign, true)
  view.setUint16(34, 16, true)
  writeString(view, 36, 'data')
  view.setUint32(40, dataSize, true)

  const channels: Float32Array[] = []
  for (let c = 0; c < numChannels; c += 1) {
    channels.push(buffer.getChannelData(Math.min(c, buffer.numberOfChannels - 1)))
  }

  let offset = 44
  for (let i = 0; i < samples; i += 1) {
    for (let c = 0; c < numChannels; c += 1) {
      const s = Math.max(-1, Math.min(1, channels[c][i] || 0))
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true)
      offset += 2
    }
  }

  return new Blob([arrayBuffer], { type: 'audio/wav' })
}

/**
 * Decode media container via Web Audio and re-encode PCM WAV.
 * Fails loudly when decode is unsupported — does not spoof MIME on the video blob.
 */
export async function extractAudioViaWebAudio(
  mediaBlob: Blob,
  durationHintMs?: number | null,
): Promise<ExtractedAudio> {
  if (!mediaBlob || mediaBlob.size <= 0) {
    throw new Error('没有可提取的录制内容')
  }
  if (typeof window === 'undefined') {
    throw new Error('当前环境无法提取音频')
  }
  const AC =
    window.AudioContext ||
    (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
  if (!AC) {
    throw new Error('当前浏览器不支持 Web Audio，无法从录像中提取音频')
  }

  const ctx = new AC()
  try {
    const ab = await mediaBlob.arrayBuffer()
    let decoded: AudioBuffer
    try {
      decoded = await ctx.decodeAudioData(ab.slice(0))
    } catch {
      throw new Error(
        '无法解码录制文件中的音频。请使用 Chrome/Edge 重新录制，或确认录音包含有效人声。',
      )
    }
    if (!decoded.length || decoded.duration <= 0) {
      throw new Error('解码后的音频为空，请重新录制')
    }
    const wav = audioBufferToWavBlob(decoded)
    if (!wav.size) {
      throw new Error('音频转码结果为空，请重新录制')
    }
    const durationMs =
      durationHintMs != null && durationHintMs > 0
        ? durationHintMs
        : Math.round(decoded.duration * 1000)
    return {
      blob: wav,
      mimeType: 'audio/wav',
      extension: 'wav',
      method: 'web_audio_wav',
      durationMs,
    }
  } finally {
    try {
      await ctx.close()
    } catch {
      /* ignore */
    }
  }
}

/**
 * Resolve audio for ASR upload: prefer parallel audio-only recording, else Web Audio extract.
 */
export async function resolveAudioForUpload(opts: {
  audioBlob?: Blob | null
  audioMimeType?: string | null
  videoBlob?: Blob | null
  durationMs?: number | null
}): Promise<ExtractedAudio> {
  const audio = opts.audioBlob
  if (audio && audio.size > 0) {
    const mime = (opts.audioMimeType || audio.type || 'audio/webm').split(';')[0].trim() || 'audio/webm'
    // Guard: reject obvious video-only containers labeled as audio without size.
    if (mime.startsWith('video/') && !mime.includes('webm')) {
      // fall through to web audio
    } else {
      return {
        blob: audio,
        mimeType: opts.audioMimeType || audio.type || 'audio/webm',
        extension: extensionForAudioMime(opts.audioMimeType || audio.type || 'audio/webm'),
        method: 'parallel_recorder',
        durationMs: opts.durationMs ?? null,
      }
    }
  }

  if (!opts.videoBlob || opts.videoBlob.size <= 0) {
    throw new Error('没有可分析的录音，请先完成录制')
  }

  return extractAudioViaWebAudio(opts.videoBlob, opts.durationMs)
}
