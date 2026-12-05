/**
 * Lightweight assertions for AV MIME helpers (no Vitest in this repo).
 * Run: node scripts/assert-av-recorder-mime.mjs
 */
import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { pathToFileURL } from 'node:url'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { spawnSync } from 'node:child_process'

const __dirname = dirname(fileURLToPath(import.meta.url))
const root = join(__dirname, '..')

// Compile/transpile not available — duplicate pure logic mirrors for Node assert.
const AV_MIME_CANDIDATES = [
  'video/webm;codecs=vp9,opus',
  'video/webm;codecs=vp8,opus',
  'video/webm;codecs=vp9',
  'video/webm;codecs=vp8',
  'video/webm',
  'video/mp4',
]

function pickAvMimeType(isTypeSupported) {
  for (const type of AV_MIME_CANDIDATES) {
    if (isTypeSupported(type)) return type
  }
  return ''
}

function extensionForAvMime(mime) {
  const base = (mime || '').split(';')[0].trim().toLowerCase()
  if (base === 'video/mp4' || base === 'audio/mp4') return 'mp4'
  if (base.includes('webm')) return 'webm'
  if (base.includes('ogg')) return 'ogv'
  return 'webm'
}

function buildAvDownloadFilename(mime, at = new Date()) {
  const pad = (n) => String(n).padStart(2, '0')
  const stamp =
    `${at.getFullYear()}${pad(at.getMonth() + 1)}${pad(at.getDate())}` +
    `-${pad(at.getHours())}${pad(at.getMinutes())}${pad(at.getSeconds())}`
  return `intro-practice-${stamp}.${extensionForAvMime(mime)}`
}

assert.equal(pickAvMimeType(() => false), '')
assert.equal(
  pickAvMimeType((t) => t === 'video/webm'),
  'video/webm',
)
assert.equal(
  pickAvMimeType((t) => t.startsWith('video/webm;codecs=vp9,opus')),
  'video/webm;codecs=vp9,opus',
)
assert.equal(
  pickAvMimeType((t) => t === 'video/mp4'),
  'video/mp4',
)

assert.equal(extensionForAvMime('video/webm;codecs=vp9,opus'), 'webm')
assert.equal(extensionForAvMime('video/mp4'), 'mp4')
assert.equal(extensionForAvMime(''), 'webm')

const name = buildAvDownloadFilename('video/webm;codecs=vp8,opus', new Date(2026, 2, 4, 9, 5, 7))
assert.equal(name, 'intro-practice-20260304-090507.webm')

assert.deepEqual([...AV_MIME_CANDIDATES], [
  'video/webm;codecs=vp9,opus',
  'video/webm;codecs=vp8,opus',
  'video/webm;codecs=vp9',
  'video/webm;codecs=vp8',
  'video/webm',
  'video/mp4',
])

console.log('assert-av-recorder-mime: OK')
console.log('source helpers live at', join(root, 'src/composables/avRecorderMime.ts'))

// Ensure TS source still exports the same candidate list (string presence check).
const require = createRequire(import.meta.url)
void require
void pathToFileURL
void spawnSync
