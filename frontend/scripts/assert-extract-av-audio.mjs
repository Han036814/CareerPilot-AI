/**
 * Assert pure WAV header / mime helpers for intro-practice audio extract.
 * Run: node scripts/assert-extract-av-audio.mjs
 */
import assert from 'node:assert/strict'

function extensionForAudioMime(mime) {
  const base = (mime || '').split(';')[0].trim().toLowerCase()
  if (base === 'audio/mp4' || base === 'video/mp4') return 'm4a'
  if (base === 'audio/ogg' || base === 'application/ogg') return 'ogg'
  if (base === 'audio/wav' || base === 'audio/x-wav' || base === 'audio/wave') return 'wav'
  if (base.includes('webm')) return 'webm'
  return 'webm'
}

function pickAudioMimeType(isTypeSupported) {
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/ogg;codecs=opus',
    'audio/mp4',
  ]
  for (const type of candidates) {
    if (isTypeSupported(type)) return type
  }
  return ''
}

function writeString(view, offset, str) {
  for (let i = 0; i < str.length; i += 1) view.setUint8(offset + i, str.charCodeAt(i))
}

function audioBufferLikeToWavBytes({ sampleRate, length, channels }) {
  const numChannels = channels.length > 1 ? 2 : 1
  const samples = length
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
  let offset = 44
  for (let i = 0; i < samples; i += 1) {
    for (let c = 0; c < numChannels; c += 1) {
      const s = Math.max(-1, Math.min(1, channels[c][i] || 0))
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true)
      offset += 2
    }
  }
  return new Uint8Array(arrayBuffer)
}

assert.equal(extensionForAudioMime('audio/webm;codecs=opus'), 'webm')
assert.equal(extensionForAudioMime('audio/wav'), 'wav')
assert.equal(extensionForAudioMime('audio/mp4'), 'm4a')
assert.equal(pickAudioMimeType(() => false), '')
assert.equal(pickAudioMimeType((t) => t === 'audio/webm'), 'audio/webm')

const pcm = audioBufferLikeToWavBytes({
  sampleRate: 16000,
  length: 4,
  channels: [new Float32Array([0, 0.5, -0.5, 0])],
})
assert.equal(String.fromCharCode(...pcm.slice(0, 4)), 'RIFF')
assert.equal(String.fromCharCode(...pcm.slice(8, 12)), 'WAVE')
assert.ok(pcm.byteLength > 44)

console.log('assert-extract-av-audio: OK')
