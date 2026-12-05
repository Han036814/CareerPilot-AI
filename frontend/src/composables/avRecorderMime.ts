/** Pure MIME / filename helpers for intro-practice AV recorder (no MediaStream). */

export const AV_MIME_CANDIDATES = [
  'video/webm;codecs=vp9,opus',
  'video/webm;codecs=vp8,opus',
  'video/webm;codecs=vp9',
  'video/webm;codecs=vp8',
  'video/webm',
  'video/mp4',
] as const

export function pickAvMimeType(
  isTypeSupported: (type: string) => boolean = (type) => {
    if (typeof MediaRecorder === 'undefined') return false
    try {
      return MediaRecorder.isTypeSupported(type)
    } catch {
      return false
    }
  },
): string {
  for (const type of AV_MIME_CANDIDATES) {
    if (isTypeSupported(type)) return type
  }
  return ''
}

export function extensionForAvMime(mime: string): string {
  const base = (mime || '').split(';')[0].trim().toLowerCase()
  if (base === 'video/mp4' || base === 'audio/mp4') return 'mp4'
  if (base.includes('webm')) return 'webm'
  if (base.includes('ogg')) return 'ogv'
  return 'webm'
}

export function buildAvDownloadFilename(mime: string, at: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  const stamp =
    `${at.getFullYear()}${pad(at.getMonth() + 1)}${pad(at.getDate())}` +
    `-${pad(at.getHours())}${pad(at.getMinutes())}${pad(at.getSeconds())}`
  return `intro-practice-${stamp}.${extensionForAvMime(mime)}`
}
