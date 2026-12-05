<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  analyzeIntroPracticeAudioApi,
  clearIntroBehaviorEventsApi,
  createIntroPracticeApi,
  getIntroPracticeApi,
  saveIntroBehaviorEventsApi,
  scoreIntroPracticeApi,
  updateIntroPracticeApi,
  type IntroBehaviorEvent,
  type IntroPracticeItem,
  type IntroPracticeScore,
  type IntroScoreDimension,
} from '@/api/introPractice'
import { listResumesApi, type ResumeListItem } from '@/api/resume'
import { listJobsApi, type JobItem } from '@/api/job'
import { useAvRecorder } from '@/composables/useAvRecorder'
import { useIntroBehaviorMonitor } from '@/composables/useIntroBehaviorMonitor'
import { behaviorTypeLabel } from '@/utils/introBehaviorDetect'

const route = useRoute()
const router = useRouter()

const loading = ref(false)
const creating = ref(false)
const resumesFailed = ref(false)
const jobsFailed = ref(false)
const sessionFailed = ref(false)
const savingMeta = ref(false)
const analyzing = ref(false)
const analyzePhase = ref<'idle' | 'extracting' | 'uploading' | 'done' | 'error'>('idle')
const analyzeError = ref<string | null>(null)
const scoring = ref(false)
const scoreError = ref<string | null>(null)

const SESSION_DIM_ORDER = [
  'content',
  'structure',
  'fluency',
  'naturalness',
  'camera',
  'time',
] as const

const SESSION_DIM_LABELS: Record<(typeof SESSION_DIM_ORDER)[number], string> = {
  content: '内容完整度',
  structure: '逻辑与结构',
  fluency: '口语化表达',
  naturalness: '自然表达能力',
  camera: '镜头与肢体表现',
  time: '时间控制',
}

const STATUS_LABELS: Record<string, string> = {
  ready: '待开始',
  in_progress: '进行中',
  completed: '已录制',
  analyzing: '分析中',
  transcribed: '已转写',
  analyzed: '已评分',
  abandoned: '已放弃',
  failed: '分析失败',
}

const resumes = ref<ResumeListItem[]>([])
const jobs = ref<JobItem[]>([])
const session = ref<IntroPracticeItem | null>(null)

const form = ref({
  resume_id: null as number | null,
  job_id: null as number | null,
  target_duration_ms: 90_000 as number,
})

const TARGET_DURATION_OPTIONS = [
  { label: '60 秒', value: 60_000 },
  { label: '90 秒（默认）', value: 90_000 },
  { label: '120 秒', value: 120_000 },
  { label: '180 秒', value: 180_000 },
]

const liveVideoEl = ref<HTMLVideoElement | null>(null)
const playbackVideoEl = ref<HTMLVideoElement | null>(null)

const {
  state: avState,
  error: avError,
  supported: avSupported,
  elapsedMs,
  durationMs,
  playbackUrl,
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
} = useAvRecorder()

const {
  modelStatus: behModelStatus,
  modelError: behModelError,
  modelDelegate: behModelDelegate,
  headPitchDeg,
  headYawDeg,
  faceDetected,
  framesProcessed,
  validFaceFrames,
  coverageRatio,
  monitoring: behMonitoring,
  init: initBehaviorModel,
  startMonitoring,
  stopMonitoring,
  clearReport: clearBehaviorReport,
} = useIntroBehaviorMonitor()

const timelineEvents = ref<IntroBehaviorEvent[]>([])
const selectedEventId = ref<string | null>(null)
const savingBehavior = ref(false)

const sessionId = computed(() => {
  const raw = route.params.id
  if (raw == null || raw === '') return null
  const n = Number(raw)
  return Number.isFinite(n) && n > 0 ? n : null
})

const isPrep = computed(() => sessionId.value == null)

const selectedResume = computed(() =>
  resumes.value.find((r) => r.id === form.value.resume_id) || null,
)
const selectedJob = computed(() => jobs.value.find((j) => j.id === form.value.job_id) || null)

const deviceStatusLabel = computed(() => {
  switch (avState.value) {
    case 'idle':
      return '未初始化'
    case 'requesting':
      return '正在请求摄像头与麦克风权限…'
    case 'ready':
      return '设备已就绪，可开始录制'
    case 'recording':
      return '正在同步录制音视频'
    case 'recorded':
      return '录制完成（仅本地预览）'
    case 'error':
      return avError.value || '设备异常'
    default:
      return avState.value
  }
})

const deviceBadgeClass = computed(() => {
  if (avState.value === 'error') return 'badge-amber'
  if (avState.value === 'recording') return 'badge-violet'
  if (avState.value === 'recorded') return 'badge-green'
  if (avState.value === 'ready') return 'badge-blue'
  return 'badge'
})

const canAnalyzeVoice = computed(
  () => !!session.value && avState.value === 'recorded' && !analyzing.value,
)

const expression = computed(() => session.value?.expression || null)
const transcriptText = computed(() => session.value?.transcript_text || '')
const practiceScore = computed<IntroPracticeScore | null>(() => session.value?.score || null)
const gazeAvailable = computed(() => session.value?.behavior?.coverage?.gaze?.available === true)

const gestureSummary = computed(() => {
  const hands = session.value?.behavior?.coverage?.hands
  if (!hands?.available) {
    return '手势模型暂不可用；不判定「无手势」'
  }
  if (!hands.in_frame) {
    return '手部未稳定进入画面；不判定「无手势」'
  }
  if (eventsOf('excessive_gesture').length) return summarizeEvents('excessive_gesture')
  if (eventsOf('repetitive_gesture').length) return summarizeEvents('repetitive_gesture')
  if (eventsOf('appropriate_gesture').length) return '适度手势辅助 · 表现自然'
  const changes = hands.gesture_change_count ?? 0
  return `手部可见约 ${Math.round((hands.visible_ratio || 0) * 100)}% · 手势变化 ${changes} 次`
})

const headMotionSummary = computed(() => {
  const hm = session.value?.behavior?.coverage?.head_motion
  if (eventsOf('natural_head_motion').length) return '检测到自然头部活动'
  if (!hm?.available) return '面部样本不足，暂不评价头部自然活动'
  const p = hm.pitch_std == null ? '—' : hm.pitch_std
  const y = hm.yaw_std == null ? '—' : hm.yaw_std
  if (eventsOf('head_orientation_fixed').length) return `活动偏少（固定朝向）· pitchσ ${p} / yawσ ${y}`
  if (eventsOf('frequent_head_shake').length) return `晃动偏多 · pitchσ ${p} / yawσ ${y}`
  return `活动幅度一般 · pitchσ ${p} / yawσ ${y}`
})

const targetDurationLabel = computed(() => {
  const ms = form.value.target_duration_ms || 90_000
  const opt = TARGET_DURATION_OPTIONS.find((o) => o.value === ms)
  return opt?.label || `${Math.round(ms / 1000)} 秒`
})

const trainingDurationLabel = computed(() => {
  if (avState.value === 'recording') return formatClock(elapsedMs.value)
  if (avState.value === 'recorded') return formatClock(durationMs.value)
  if (session.value?.duration_ms != null) return formatClock(session.value.duration_ms)
  return '00:00'
})

const sessionStatusLabel = computed(() => {
  const st = session.value?.status || ''
  return STATUS_LABELS[st] || st || '—'
})

const canGenerateScore = computed(
  () =>
    !!session.value &&
    !scoring.value &&
    !analyzing.value &&
    !!(session.value.expression_ready || session.value.transcript_text?.trim()),
)

const dimRows = computed(() => {
  const dims = practiceScore.value?.dimensions
  if (!dims) return []
  return SESSION_DIM_ORDER.map((key) => {
    const dim = dims[key] as IntroScoreDimension | undefined
    return {
      key,
      label: SESSION_DIM_LABELS[key],
      dim: dim || null,
    }
  })
})

const topDeductions = computed(() => {
  const score = practiceScore.value
  if (!score?.dimensions) return []
  const rows: Array<{ title: string; points: number; dim: string; start_ms?: number | null }> = []
  for (const key of SESSION_DIM_ORDER) {
    const dim = score.dimensions[key]
    if (!dim?.deductions?.length) continue
    for (const d of dim.deductions) {
      rows.push({
        title: d.title,
        points: d.points,
        dim: SESSION_DIM_LABELS[key],
        start_ms: d.start_ms,
      })
    }
  }
  return rows.sort((a, b) => b.points - a.points).slice(0, 6)
})

const positiveNotes = computed(() => {
  const score = practiceScore.value
  if (!score?.dimensions) return []
  const notes: string[] = []
  for (const key of SESSION_DIM_ORDER) {
    const dim = score.dimensions[key]
    if (!dim?.positive_notes?.length) continue
    for (const n of dim.positive_notes) {
      if (n && !notes.includes(n)) notes.push(n)
    }
  }
  return notes.slice(0, 6)
})

const behaviorByType = computed(() => {
  const map = new Map<string, IntroBehaviorEvent[]>()
  for (const ev of timelineEvents.value) {
    const list = map.get(ev.type) || []
    list.push(ev)
    map.set(ev.type, list)
  }
  return map
})

const analyzeStatusLabel = computed(() => {
  if (analyzing.value) {
    if (analyzePhase.value === 'extracting') return '正在提取音频…'
    if (analyzePhase.value === 'uploading') return '正在上传并识别…'
    return '分析中…'
  }
  if (analyzePhase.value === 'error') return analyzeError.value || '分析失败'
  if (session.value?.status === 'failed') return '上次分析失败，可重新分析'
  if (session.value?.expression_ready || session.value?.status === 'transcribed') {
    return '语音表达分析已完成'
  }
  return '录制完成后可进行 AI 语音分析'
})

function loadTargetDuration(id: number) {
  try {
    const raw = localStorage.getItem(`intro_target_duration_${id}`)
    const n = raw ? Number(raw) : NaN
    if (Number.isFinite(n) && n > 0) {
      form.value.target_duration_ms = n
      return
    }
  } catch {
    /* ignore */
  }
  form.value.target_duration_ms = 90_000
}

function logBehaviorDiagnostics(tag: string) {
  // Keep developer diagnostics in console only — never surface MediaPipe/GPU/frame counts in UI.
  console.info('[intro-behavior]', tag, {
    modelStatus: behModelStatus.value,
    modelDelegate: behModelDelegate.value,
    modelError: behModelError.value,
    monitoring: behMonitoring.value,
    framesProcessed: framesProcessed.value,
    validFaceFrames: validFaceFrames.value,
    coverageRatio: coverageRatio.value,
    headPitchDeg: headPitchDeg.value,
    headYawDeg: headYawDeg.value,
    faceDetected: faceDetected.value,
    hands: session.value?.behavior?.coverage?.hands || null,
    headMotion: session.value?.behavior?.coverage?.head_motion || null,
    eventCount: timelineEvents.value.length,
    eventTypes: timelineEvents.value.map((e) => e.type),
  })
}

function formatClock(ms: number) {
  const total = Math.max(0, Math.floor(ms / 1000))
  const m = Math.floor(total / 60)
  const s = total % 60
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

function pauseText() {
  const p = expression.value?.pause
  if (!p?.available) return '无可用时间戳，未计算停顿'
  return `${p.count ?? 0} 次 · 最长 ${p.max_ms ?? '—'} ms`
}

function fillerText() {
  const f = expression.value?.fillers
  if (!f) return '—'
  const per = f.per_minute == null ? '—' : `${f.per_minute}/分`
  return `${f.total ?? 0} 次 · ${per}`
}

function severityBadge(sev: string) {
  if (sev === 'high') return 'badge-amber'
  if (sev === 'medium') return 'badge-violet'
  if (sev === 'low') return 'badge-blue'
  return 'badge'
}

function syncTimelineFromSession() {
  const events = session.value?.behavior?.events
  timelineEvents.value = Array.isArray(events) ? events : []
}

function seekPlayback(ms: number) {
  const el = playbackVideoEl.value
  if (!el) return
  try {
    el.currentTime = Math.max(0, ms / 1000)
    void el.play()
  } catch {
    /* ignore */
  }
}

function onSelectEvent(ev: IntroBehaviorEvent, idx: number) {
  selectedEventId.value = `${ev.type}-${ev.start_ms}-${idx}`
  seekPlayback(ev.start_ms)
}

function onResumeChange(e: Event) {
  const v = (e.target as HTMLSelectElement).value
  form.value.resume_id = v ? Number(v) : null
}

function onJobChange(e: Event) {
  const v = (e.target as HTMLSelectElement).value
  form.value.job_id = v ? Number(v) : null
}

async function loadOptions() {
  resumesFailed.value = false
  jobsFailed.value = false
  const [r, j] = await Promise.allSettled([
    listResumesApi(),
    listJobsApi({ page: 1, page_size: 50 }),
  ])
  if (r.status === 'fulfilled') {
    resumes.value = Array.isArray(r.value.data.data) ? r.value.data.data : []
  } else {
    resumes.value = []
    resumesFailed.value = true
  }
  if (j.status === 'fulfilled') {
    jobs.value = j.value.data.data.items || []
  } else {
    jobs.value = []
    jobsFailed.value = true
  }
}

async function loadSession(id: number) {
  sessionFailed.value = false
  session.value = null
  scoreError.value = null
  try {
    const { data } = await getIntroPracticeApi(id)
    session.value = data.data
    loadTargetDuration(id)
    syncTimelineFromSession()
  } catch {
    sessionFailed.value = true
    timelineEvents.value = []
  }
}

async function ensureDevices() {
  await nextTick()
  bindPreview(liveVideoEl.value)
  const [camOk] = await Promise.all([initDevices(), initBehaviorModel()])
  await nextTick()
  bindPreview(liveVideoEl.value)
  if (!camOk && avError.value) {
    ElMessage.warning(avError.value)
  }
  if (behModelStatus.value === 'error' && behModelError.value) {
    ElMessage.warning(behModelError.value)
  }
  logBehaviorDiagnostics('devices-ready')
}

async function load() {
  loading.value = true
  try {
    if (isPrep.value) {
      releaseDevices()
      await loadOptions()
    } else if (sessionId.value != null) {
      await Promise.all([loadOptions(), loadSession(sessionId.value)])
      if (session.value) {
        await ensureDevices()
      }
    }
  } finally {
    loading.value = false
  }
}

async function startPractice() {
  creating.value = true
  try {
    const payload: { resume_id?: number; job_id?: number } = {}
    if (form.value.resume_id != null) payload.resume_id = form.value.resume_id
    if (form.value.job_id != null) payload.job_id = form.value.job_id
    const { data } = await createIntroPracticeApi(payload)
    try {
      localStorage.setItem(
        `intro_target_duration_${data.data.id}`,
        String(form.value.target_duration_ms || 90_000),
      )
    } catch {
      /* ignore */
    }
    ElMessage.success('训练记录已创建')
    router.replace(`/intro-practice/${data.data.id}`)
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '创建失败')
  } finally {
    creating.value = false
  }
}

async function onStartRecord() {
  const ok = await startRecording()
  if (!ok) {
    ElMessage.error(avError.value || '无法开始录制')
    return
  }
  clearBehaviorReport()
  timelineEvents.value = []
  selectedEventId.value = null
  await nextTick()
  if (liveVideoEl.value) {
    await startMonitoring(liveVideoEl.value)
  }
}

async function onStopRecord() {
  const result = await stopRecording()
  if (!result) {
    ElMessage.error(avError.value || '停止录制失败')
    return
  }
  const shouldFinalizeBehavior = behMonitoring.value || framesProcessed.value > 0
  const localReport = shouldFinalizeBehavior ? stopMonitoring() : null
  await nextTick()
  if (playbackVideoEl.value) {
    try {
      playbackVideoEl.value.load()
    } catch {
      /* ignore */
    }
  }
  if (session.value) {
    savingMeta.value = true
    try {
      const { data } = await updateIntroPracticeApi(session.value.id, {
        duration_ms: result.durationMs,
        status: 'completed',
      })
      session.value = data.data
    } catch {
      /* 元数据更新失败不阻断本地预览 */
    } finally {
      savingMeta.value = false
    }

    if (localReport) {
      timelineEvents.value = localReport.events
      logBehaviorDiagnostics('record-stopped')
      savingBehavior.value = true
      try {
        const { data } = await saveIntroBehaviorEventsApi(session.value.id, {
          version: localReport.version,
          coverage: localReport.coverage,
          events: localReport.events,
          replace: true,
        })
        session.value = data.data
        syncTimelineFromSession()
      } catch {
        // Keep local timeline; do not invent server events.
        ElMessage.warning('行为事件本地已生成，但保存到服务器失败，可稍后重试')
      } finally {
        savingBehavior.value = false
      }
    } else {
      timelineEvents.value = []
      logBehaviorDiagnostics('record-stopped-no-events')
    }
  }
}

async function onReRecord() {
  if (behMonitoring.value) stopMonitoring()
  clearBehaviorReport()
  timelineEvents.value = []
  selectedEventId.value = null
  if (session.value) {
    try {
      const { data } = await clearIntroBehaviorEventsApi(session.value.id)
      session.value = data.data
    } catch {
      /* ignore clear failure */
    }
  }
  const ok = await reRecord()
  await nextTick()
  bindPreview(liveVideoEl.value)
  if (!ok) {
    ElMessage.error(avError.value || '无法重新录制')
  }
}

async function onDownload() {
  const ok = downloadRecording()
  if (!ok) {
    ElMessage.error(avError.value || '下载失败')
    return
  }
  ElMessage.success('已开始本地下载（不会上传到服务器）')
  if (session.value && !session.value.local_video_kept) {
    try {
      const { data } = await updateIntroPracticeApi(session.value.id, { local_video_kept: true })
      session.value = data.data
    } catch {
      /* ignore */
    }
  }
}

async function onAnalyzeVoice() {
  if (!session.value) return
  if (avState.value !== 'recorded') {
    ElMessage.warning('请先完成录制再进行语音分析')
    return
  }
  analyzing.value = true
  analyzeError.value = null
  analyzePhase.value = 'extracting'
  try {
    const audio = await extractAudioForUpload()
    analyzePhase.value = 'uploading'
    const { data } = await analyzeIntroPracticeAudioApi(session.value.id, {
      file: audio.blob,
      filename: `intro-audio.${audio.extension}`,
    })
    session.value = data.data
    analyzePhase.value = 'done'
    ElMessage.success('语音分析完成。如需百分制评分，请在右侧「训练结果」中手动生成。')
  } catch (err: unknown) {
    analyzePhase.value = 'error'
    const detail = (err as { response?: { data?: { detail?: string } }; message?: string })?.response
      ?.data?.detail
    const msg =
      typeof detail === 'string'
        ? detail
        : err instanceof Error
          ? err.message
          : '语音分析失败，请重试'
    analyzeError.value = msg
    // Refresh session so failed status / preserved transcript show up.
    if (sessionId.value != null) {
      try {
        const { data } = await getIntroPracticeApi(sessionId.value)
        session.value = data.data
      } catch {
        /* ignore */
      }
    }
  } finally {
    analyzing.value = false
  }
}

async function onGenerateScore() {
  if (!session.value) return
  if (!canGenerateScore.value) {
    ElMessage.warning('请先完成语音分析后再生成评分')
    return
  }
  scoring.value = true
  scoreError.value = null
  try {
    const { data } = await scoreIntroPracticeApi(session.value.id, {
      target_duration_ms: form.value.target_duration_ms || 90_000,
    })
    session.value = data.data
    ElMessage.success('评分已生成')
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } }; message?: string })?.response
      ?.data?.detail
    const msg =
      typeof detail === 'string'
        ? detail
        : err instanceof Error
          ? err.message
          : '评分失败，请重试'
    scoreError.value = msg
    ElMessage.error(msg)
  } finally {
    scoring.value = false
  }
}

function eventsOf(type: string): IntroBehaviorEvent[] {
  return behaviorByType.value.get(type) || []
}

function summarizeEvents(type: string): string {
  const list = eventsOf(type)
  if (!list.length) return '未检测到'
  const totalMs = list.reduce((sum, ev) => sum + (ev.duration_ms || 0), 0)
  return `${list.length} 次 · 合计 ${formatClock(totalMs)}`
}

watch(liveVideoEl, (el) => {
  if (avState.value !== 'recorded') bindPreview(el)
})

watch(sessionId, () => {
  load()
})

onMounted(load)
</script>

<template>
  <div class="intro-session-page">
    <div v-if="loading" class="tiny faint">加载中…</div>

    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">INTRO PRACTICE</span></div>
        <h1>{{ isPrep ? '准备自我介绍训练' : '自我介绍训练' }}</h1>
        <p class="sub">
          {{
            isPrep
              ? '可选择简历与目标岗位，也可不选进行自由练习。开始后进入音视频同步录制。'
              : '摄像头与麦克风同步录制；视频仅在浏览器本地处理，不会上传完整视频。'
          }}
        </p>
      </div>
      <div class="page-actions">
        <button class="btn btn-outline" type="button" @click="router.push('/intro-practice')">
          返回列表
        </button>
      </div>
    </div>

    <template v-if="isPrep">
      <div class="grid g-2-1 intro-prep-grid">
        <div class="card">
          <div class="card-head">
            <div>
              <h3>训练设置</h3>
              <div class="tiny faint">简历与岗位均为可选</div>
            </div>
            <span class="badge">自由练习可用</span>
          </div>
          <div class="card-body">
            <div class="form-grid">
              <div class="field full">
                <label>参考简历（可选）</label>
                <select class="select" :value="form.resume_id ?? ''" @change="onResumeChange">
                  <option value="">不选择（自由练习）</option>
                  <option v-for="r in resumes" :key="r.id" :value="r.id">{{ r.title }}</option>
                </select>
                <div v-if="resumesFailed" class="hint">简历列表加载失败</div>
                <div v-else-if="!resumes.length" class="hint">暂无简历，可直接自由练习</div>
              </div>
              <div class="field full">
                <label>目标岗位（可选）</label>
                <select class="select" :value="form.job_id ?? ''" @change="onJobChange">
                  <option value="">不选择（自由练习）</option>
                  <option v-for="j in jobs" :key="j.id" :value="j.id">
                    {{ j.title }} · {{ j.company_name }}
                  </option>
                </select>
                <div v-if="jobsFailed" class="hint">岗位列表加载失败</div>
                <div v-else-if="!jobs.length" class="hint">暂无岗位，可直接自由练习</div>
              </div>
              <div class="field full">
                <label>目标时长（评分用）</label>
                <select v-model.number="form.target_duration_ms" class="select">
                  <option v-for="opt in TARGET_DURATION_OPTIONS" :key="opt.value" :value="opt.value">
                    {{ opt.label }}
                  </option>
                </select>
                <div class="hint">默认 90 秒；仅影响时间控制维度，保存在本机并随评分提交</div>
              </div>
            </div>
          </div>
          <div class="card-foot row-between">
            <span class="tiny faint">进入后将请求摄像头与麦克风权限</span>
            <button class="btn btn-primary" type="button" :disabled="creating" @click="startPractice">
              {{ creating ? '创建中…' : '开始训练' }}
            </button>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h3>已选信息</h3></div>
          <div class="card-body">
            <div class="def-list">
              <div class="def-row">
                <dt>简历</dt>
                <dd>{{ selectedResume?.title || '未选择 · 自由练习' }}</dd>
              </div>
              <div class="def-row">
                <dt>目标岗位</dt>
                <dd>{{ selectedJob?.title || '未选择 · 自由练习' }}</dd>
              </div>
              <div class="def-row">
                <dt>公司</dt>
                <dd>{{ selectedJob?.company_name || '—' }}</dd>
              </div>
            </div>
            <div class="banner banner-info mt-12">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
              </svg>
              <div>
                本次训练视频仅在当前浏览器本地处理，不会上传完整视频到服务器。点击下载后可保存到自己的电脑。
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>

    <template v-else>
      <div v-if="sessionFailed" class="card">
        <div class="card-body">
          <div class="empty">训练记录不存在或无权访问</div>
        </div>
      </div>
      <div v-else-if="session" class="grid g-2-1 intro-session-grid">
        <!-- Left: training / recording -->
        <div class="card">
          <div class="card-head">
            <div>
              <h3>训练录制</h3>
              <div class="tiny faint">{{ session.title }} · {{ sessionStatusLabel }}</div>
            </div>
            <span class="badge" :class="deviceBadgeClass">{{ deviceStatusLabel }}</span>
          </div>
          <div class="card-body intro-record-body">
            <div class="banner banner-info">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
              </svg>
              <div>
                完整视频仅保存在本机浏览器，不会上传服务器。仅在主动「AI 语音分析」时上传音频。
              </div>
            </div>

            <div class="intro-av-stage">
              <video
                v-show="avState !== 'recorded'"
                ref="liveVideoEl"
                class="intro-av-video"
                autoplay
                playsinline
                muted
              />
              <video
                v-show="avState === 'recorded' && playbackUrl"
                ref="playbackVideoEl"
                class="intro-av-video"
                :src="playbackUrl || undefined"
                controls
                playsinline
              />
              <div v-if="avState === 'idle' || avState === 'requesting'" class="intro-av-overlay">
                {{ avState === 'requesting' ? '正在请求设备权限…' : '等待初始化设备' }}
              </div>
              <div v-if="avState === 'error'" class="intro-av-overlay is-error">
                {{ avError || '设备初始化失败' }}
              </div>
              <div v-if="avState === 'recording'" class="intro-av-rec-badge">
                REC {{ formatClock(elapsedMs) }}
              </div>
            </div>

            <div class="row gap-8 wrap intro-av-meta">
              <span class="intro-duration-chip">
                <span class="tiny faint">训练时长</span>
                <strong class="mono">{{ trainingDurationLabel }}</strong>
              </span>
              <span class="intro-duration-chip">
                <span class="tiny faint">目标时长</span>
                <strong>{{ targetDurationLabel }}</strong>
              </span>
              <span v-if="savingMeta" class="tiny faint">正在同步时长…</span>
              <span v-if="savingBehavior" class="tiny faint">正在保存行为分析…</span>
            </div>

            <div v-if="avError && avState === 'error'" class="banner banner-info">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
              </svg>
              <div>{{ avError }}</div>
            </div>
            <div v-if="behModelError && behModelStatus === 'error'" class="banner banner-info">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
              </svg>
              <div>行为检测暂不可用：{{ behModelError }}。录制与语音分析仍可继续。</div>
            </div>
          </div>
          <div class="card-foot intro-av-actions">
            <div class="row gap-8 wrap">
              <button
                v-if="avState === 'error' || avState === 'idle'"
                class="btn btn-outline"
                type="button"
                @click="ensureDevices"
              >
                重新授权设备
              </button>
              <button class="btn btn-primary" type="button" :disabled="!canStart" @click="onStartRecord">
                开始录制
              </button>
              <button class="btn btn-outline" type="button" :disabled="!canStop" @click="onStopRecord">
                停止录制
              </button>
              <button class="btn btn-outline" type="button" :disabled="!canReRecord" @click="onReRecord">
                重新录制
              </button>
              <button class="btn btn-outline" type="button" :disabled="!canDownload" @click="onDownload">
                下载视频
              </button>
              <button
                class="btn btn-primary"
                type="button"
                :disabled="!canAnalyzeVoice"
                @click="onAnalyzeVoice"
              >
                {{ analyzing ? '分析中…' : session.expression_ready ? '重新分析' : 'AI 语音分析' }}
              </button>
            </div>
            <div class="row gap-8 wrap">
              <button
                class="btn btn-outline"
                type="button"
                @click="router.push(`/intro-practice/${session.id}/report`)"
              >
                查看报告
              </button>
            </div>
          </div>
        </div>

        <!-- Right: three feedback cards -->
        <div class="col gap-16 intro-feedback-col">
          <div class="card">
            <div class="card-head">
              <div>
                <h3>语音分析</h3>
                <div class="tiny faint">转写 · 语速 · 停顿 · 口头禅</div>
              </div>
              <span
                class="badge"
                :class="analyzing ? 'badge-violet' : session.expression_ready ? 'badge-green' : 'badge'"
              >
                {{ analyzing ? '进行中' : session.expression_ready ? '已完成' : '待分析' }}
              </span>
            </div>
            <div class="card-body">
              <div class="tiny faint mb-6">{{ analyzeStatusLabel }}</div>
              <div v-if="analyzeError" class="banner banner-info mb-12">
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                  <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
                </svg>
                <div>{{ analyzeError }}</div>
              </div>

              <div v-if="transcriptText">
                <div class="tiny faint mb-6">转写文本</div>
                <div class="intro-transcript">{{ transcriptText }}</div>
              </div>
              <div v-else-if="!analyzing" class="empty">尚未有转写文本</div>

              <div v-if="expression" class="def-list mt-12">
                <div class="def-row">
                  <dt>语速</dt>
                  <dd>
                    <template v-if="expression.speech_rate_cpm != null">
                      {{ expression.speech_rate_cpm }} 字/分
                      <span v-if="expression.speech_rate_label">({{ expression.speech_rate_label }})</span>
                    </template>
                    <template v-else>无法计算</template>
                  </dd>
                </div>
                <div class="def-row"><dt>停顿</dt><dd>{{ pauseText() }}</dd></div>
                <div class="def-row"><dt>口头禅</dt><dd>{{ fillerText() }}</dd></div>
                <div class="def-row">
                  <dt>口语化分析</dt>
                  <dd>
                    <template v-if="expression.suggestions?.length">见下方建议</template>
                    <template v-else>生成评分后可查看更细口径</template>
                  </dd>
                </div>
              </div>
              <ul v-if="expression?.suggestions?.length" class="intro-tips mt-12">
                <li v-for="(tip, idx) in expression.suggestions" :key="idx">{{ tip }}</li>
              </ul>
            </div>
          </div>

          <div class="card">
            <div class="card-head">
              <div>
                <h3>行为分析</h3>
                <div class="tiny faint">点击事件可定位到录像时刻</div>
              </div>
              <span class="badge">{{ timelineEvents.length }}</span>
            </div>
            <div class="card-body">
              <div class="def-list">
                <div class="def-row">
                  <dt>手势表现</dt>
                  <dd>{{ gestureSummary }}</dd>
                </div>
                <div class="def-row">
                  <dt>头部自然活动</dt>
                  <dd>{{ headMotionSummary }}</dd>
                </div>
                <div class="def-row"><dt>持续低头</dt><dd>{{ summarizeEvents('looking_down') }}</dd></div>
                <div class="def-row"><dt>反复低头</dt><dd>{{ summarizeEvents('repeated_looking_down') }}</dd></div>
                <div class="def-row"><dt>固定头部方向</dt><dd>{{ summarizeEvents('head_orientation_fixed') }}</dd></div>
                <div class="def-row"><dt>左右扫视</dt><dd>{{ summarizeEvents('lateral_scan') }}</dd></div>
                <div class="def-row"><dt>频繁晃头</dt><dd>{{ summarizeEvents('frequent_head_shake') }}</dd></div>
                <div v-if="gazeAvailable" class="def-row">
                  <dt>眼球注视</dt>
                  <dd>已接入真实注视数据</dd>
                </div>
              </div>

              <div
                v-if="avState === 'recorded' && !timelineEvents.length && validFaceFrames === 0"
                class="empty mt-12"
              >
                未检测到有效面部画面，暂无行为事件
              </div>
              <div v-else-if="timelineEvents.length" class="mt-12">
                <div class="tiny faint mb-6">事件时间线</div>
                <div
                  v-for="(ev, idx) in timelineEvents"
                  :key="`${ev.type}-${ev.start_ms}-${idx}`"
                  class="list-row intro-timeline-row"
                  :class="{ 'is-active': selectedEventId === `${ev.type}-${ev.start_ms}-${idx}` }"
                  @click="onSelectEvent(ev, idx)"
                >
                  <div class="grow">
                    <div class="row-title">{{ behaviorTypeLabel(ev.type) }}</div>
                    <div class="row-sub">
                      {{ formatClock(ev.start_ms) }} – {{ formatClock(ev.end_ms) }}
                      · 持续 {{ formatClock(ev.duration_ms) }}
                    </div>
                    <div class="row gap-6 wrap mt-6">
                      <span class="badge" :class="severityBadge(ev.severity)">{{ ev.severity }}</span>
                      <span class="tiny faint">{{ ev.suggestion || '—' }}</span>
                    </div>
                  </div>
                </div>
              </div>
              <div v-else class="empty mt-12">暂无行为事件</div>
            </div>
          </div>

          <div class="card">
            <div class="card-head">
              <div>
                <h3>训练结果</h3>
                <div class="tiny faint">语音分析后手动生成评分，不会自动评分</div>
              </div>
              <span class="badge" :class="practiceScore ? 'badge-green' : 'badge'">
                {{ practiceScore ? '已评分' : '待评分' }}
              </span>
            </div>
            <div class="card-body">
              <div class="row gap-8 wrap mb-12">
                <button
                  class="btn btn-primary"
                  type="button"
                  :disabled="!canGenerateScore"
                  @click="onGenerateScore"
                >
                  {{ scoring ? '评分中…' : practiceScore ? '重新生成评分' : '生成评分' }}
                </button>
                <button
                  class="btn btn-outline"
                  type="button"
                  @click="router.push(`/intro-practice/${session.id}/report`)"
                >
                  打开完整报告
                </button>
              </div>
              <div v-if="scoreError" class="banner banner-info mb-12">
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                  <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
                </svg>
                <div>{{ scoreError }}</div>
              </div>

              <template v-if="practiceScore">
                <div class="intro-score-hero mb-12">
                  <div class="tiny faint">综合得分</div>
                  <div class="intro-score-value">
                    <template v-if="practiceScore.meta?.display?.hide_percentage">—</template>
                    <template v-else>{{ Math.round(practiceScore.overall_score) }}</template>
                  </div>
                  <div class="tiny faint">
                    覆盖
                    {{ practiceScore.coverage?.assessable_dimensions ?? '—' }}/{{
                      practiceScore.coverage?.total_dimensions ?? 6
                    }}
                    ·
                    {{
                      practiceScore.score_mode === 'full'
                        ? '完整评分'
                        : practiceScore.score_mode === 'pro_rata'
                          ? '按可评维度折算'
                          : practiceScore.score_mode === 'insufficient'
                            ? '数据不足参考分'
                            : practiceScore.score_mode === 'invalid'
                              ? '无效尝试'
                              : practiceScore.score_mode || '—'
                    }}
                  </div>
                </div>

                <div class="tiny faint mb-6">六维评分</div>
                <div class="def-list mb-12">
                  <div v-for="row in dimRows" :key="row.key" class="def-row">
                    <dt>{{ row.label }}</dt>
                    <dd>
                      <template v-if="!row.dim">—</template>
                      <template v-else-if="!row.dim.assessable">
                        <span class="badge">不可评估</span>
                      </template>
                      <template v-else>
                        {{ Math.round(row.dim.score) }}/{{ Math.round(row.dim.max_score) }}
                      </template>
                    </dd>
                  </div>
                </div>

                <div class="tiny faint mb-6">加分项目</div>
                <ul v-if="positiveNotes.length" class="intro-tips mb-12">
                  <li v-for="(n, idx) in positiveNotes" :key="idx">{{ n }}</li>
                </ul>
                <div v-else class="empty mb-12">暂无结构化加分明细（规则 1.4 后完善）</div>

                <div class="tiny faint mb-6">扣分项目</div>
                <div v-if="topDeductions.length" class="col gap-8 mb-12">
                  <div v-for="(d, idx) in topDeductions" :key="idx" class="list-row">
                    <div class="grow">
                      <div class="row-title">−{{ d.points }} · {{ d.title }}</div>
                      <div class="row-sub">
                        {{ d.dim }}
                        <template v-if="d.start_ms != null"> · {{ formatClock(d.start_ms) }}</template>
                      </div>
                    </div>
                  </div>
                </div>
                <div v-else class="empty mb-12">暂无扣分项</div>

                <div class="tiny faint mb-6">主要问题</div>
                <ul v-if="topDeductions.length" class="intro-tips">
                  <li v-for="(d, idx) in topDeductions.slice(0, 3)" :key="`p-${idx}`">
                    {{ d.title }}（{{ d.dim }}）
                  </li>
                </ul>
                <div v-else class="empty">暂无主要问题</div>
              </template>
              <div v-else class="empty">
                完成录制与语音分析后，点击「生成评分」查看综合得分与六维结果。
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.intro-session-page {
  min-width: 0;
}
.intro-prep-grid,
.intro-session-grid {
  align-items: start;
}
.intro-record-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.intro-av-stage {
  position: relative;
  width: 100%;
  max-width: 720px;
  margin: 0 auto;
  aspect-ratio: 16 / 9;
  background: #0f172a;
  border-radius: 12px;
  overflow: hidden;
}
.intro-duration-chip {
  display: inline-flex;
  flex-direction: column;
  gap: 2px;
  min-width: 88px;
  padding: 6px 10px;
  border-radius: 8px;
  background: rgba(15, 23, 42, 0.04);
}
.intro-duration-chip strong {
  font-size: 16px;
  line-height: 1.2;
}
.intro-feedback-col {
  min-width: 0;
}
.intro-score-hero {
  padding: 10px 12px;
  border-radius: 10px;
  background: rgba(15, 23, 42, 0.04);
}
.intro-score-value {
  font-size: 28px;
  font-weight: 650;
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}
.mb-12 {
  margin-bottom: 12px;
}
.intro-av-video {
  width: 100%;
  height: 100%;
  object-fit: cover;
  background: #0f172a;
  display: block;
}
.intro-av-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  text-align: center;
  color: #e2e8f0;
  background: rgba(15, 23, 42, 0.72);
  font-size: 14px;
}
.intro-av-overlay.is-error {
  color: #fecaca;
}
.intro-av-rec-badge {
  position: absolute;
  top: 12px;
  left: 12px;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(220, 38, 38, 0.9);
  color: #fff;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.02em;
}
.intro-av-meta {
  align-items: center;
}
.intro-av-actions {
  display: flex;
  flex-direction: column;
  gap: 10px;
  align-items: stretch;
}
.intro-transcript {
  white-space: pre-wrap;
  line-height: 1.6;
  font-size: 14px;
  padding: 10px 12px;
  border-radius: 10px;
  background: rgba(15, 23, 42, 0.04);
}
.intro-tips {
  margin: 0;
  padding-left: 18px;
  font-size: 13px;
  color: var(--el-text-color-secondary, #64748b);
}
.intro-timeline-row {
  cursor: pointer;
}
.intro-timeline-row.is-active {
  outline: 1px solid rgba(99, 102, 241, 0.35);
  border-radius: 10px;
}
.mb-6 {
  margin-bottom: 6px;
}
.mt-6 {
  margin-top: 6px;
}
.mt-12 {
  margin-top: 12px;
}
@media (max-width: 1024px) {
  .intro-prep-grid,
  .intro-session-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 768px) {
  .intro-av-stage {
    max-width: none;
    aspect-ratio: 16 / 9;
  }
}
</style>
