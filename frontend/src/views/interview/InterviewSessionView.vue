<script setup lang="ts">
import { computed, nextTick, onActivated, onDeactivated, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  answerInterviewApi,
  getInterviewApi,
  pauseInterviewApi,
  saveInterviewBehaviorApi,
  startInterviewApi,
  submitInterviewApi,
  uploadAnswerAudioApi,
  type BehaviorQuestionMetric,
  type FacialMetricPayload,
  type InterviewDetail,
  type QuestionBehaviorPayload,
} from '@/api/interview'
import BehaviorDashboard from '@/components/interview/BehaviorDashboard.vue'
import { useAudioRecorder } from '@/composables/useAudioRecorder'
import { useBehaviorMonitor } from '@/composables/useBehaviorMonitor'
import { useCamera } from '@/composables/useCamera'
import { useTts } from '@/composables/useTts'
import { questionSourceLabel, statusLabel } from '@/utils/interviewLabels'
import { useTaskBadgeStore } from '@/stores/taskBadge'

type BehaviorMetric = {
  status: QuestionBehaviorPayload['status']
  camera_on: boolean
  look_down_ratio: number | null
  head_shake_count: number | null
  hand_ratio: number | null
  gesture_change_count: number | null
  frames: number | null
  facial?: FacialMetricPayload | null
}

const BEHAVIOR_RULES = [
  '视线稳定：不要长时间低头看稿，目光保持在镜头附近',
  '自然手势：回答时配合适度手势，避免双手长时间僵持',
  '口语化表达：避免逐字朗读，允许自然的停顿与口语词',
  '语速自然：建议每分钟 120–180 字',
  '减少机械感：不要全程保持同一姿势与同一音调',
] as const

defineOptions({ name: 'InterviewSessionView' })

const route = useRoute()
const router = useRouter()
const taskBadge = useTaskBadgeStore()
const loading = ref(false)
const submitting = ref(false)
const detail = ref<InterviewDetail | null>(null)
const currentIdx = ref(0)
const answer = ref('')

const current = computed(() => detail.value?.questions[currentIdx.value])
const isIntroSession = computed(() => detail.value?.interview_type === '自我介绍')
const isIntroQuestion = computed(() => (current.value?.question_type || '').includes('自我介绍'))
const questionTotal = computed(() => detail.value?.questions?.length || 0)
const answeredCount = computed(
  () => (detail.value?.questions || []).filter((q) => !!(q.answer_text || '').trim()).length,
)
const progressPercent = computed(() => {
  if (!questionTotal.value) return 0
  return Math.round((answeredCount.value / questionTotal.value) * 100)
})
const canGoPrev = computed(() => currentIdx.value > 0)
const canGoNext = computed(() => currentIdx.value < questionTotal.value - 1)

const sessionSourceAlert = computed(() => {
  if (!detail.value) return '正在读取本次面试…'
  const sources = (detail.value.questions || [])
    .map((q) => (q.question_source || '').trim())
    .filter(Boolean)
  if (!sources.length) return '题目来源未标注。'
  const allLlm = sources.every((s) => s === 'llm_generated')
  const allDemo = sources.every((s) => s === 'demo')
  if (allLlm) return '本套题由大模型按岗位与简历生成，答案仅存于本次练习。'
  if (allDemo) return '本套题为演示数据，用于体验流程，不代表按你简历生成。'
  if (sources.some((s) => s === 'rule_generated' || s === 'mixed')) {
    return '本套题由规则模板与大模型混合生成，结果会标注来源。'
  }
  return '题目来源未标注。'
})

const { speaking: ttsSpeaking, supported: ttsSupported, speak: speakTts, stop: stopTts } = useTts()
const {
  recording,
  supported: recorderSupported,
  error: recorderError,
  start: startRecorder,
  stop: stopRecorder,
  cancel: cancelRecorder,
} = useAudioRecorder()
const recognizing = ref(false)

const { cameraOn, cameraError, stream, startCamera, stopCamera } = useCamera()
const {
  modelStatus,
  modelError,
  modelDelegate,
  headPitchDeg,
  headYawDeg,
  lookDownRatio,
  headShakeCount,
  handRatio,
  gestureChangeCount,
  framesProcessed,
  faceDetected,
  facialSnapshot,
  getFacialSnapshot,
  init: initBehavior,
  start: startBehavior,
  stop: stopBehavior,
  resetStats,
} = useBehaviorMonitor()
// modelError used when deciding unavailable persistence
const videoEl = ref<HTMLVideoElement | null>(null)
const perQuestionBehavior: Record<number, BehaviorMetric> = {}
const behaviorSaving = ref(false)

function isValidBehaviorMetric(m: BehaviorMetric | null | undefined): boolean {
  return !!m && m.status === 'ok' && typeof m.frames === 'number' && m.frames > 0
}

function isValidFacial(f: FacialMetricPayload | null | undefined): boolean {
  return !!f && f.available === true && typeof f.sample_count === 'number' && f.sample_count > 0
}

function hasPersistableBehavior(m: BehaviorMetric | null | undefined): boolean {
  return isValidBehaviorMetric(m) || isValidFacial(m?.facial)
}

function unavailableFacial(): FacialMetricPayload {
  return {
    available: false,
    sample_count: null,
    sample_ratio: null,
    smile_mean: null,
    smile_range: null,
    brow_activity_mean: null,
    brow_activity_range: null,
    mouth_activity_mean: null,
    mouth_activity_range: null,
  }
}

function snapshotLiveMetric(): BehaviorMetric {
  const facial = cameraOn.value ? getFacialSnapshot() : unavailableFacial()
  if (cameraOn.value && framesProcessed.value > 0) {
    return {
      status: 'ok',
      camera_on: true,
      look_down_ratio: lookDownRatio.value,
      head_shake_count: headShakeCount.value,
      hand_ratio: handRatio.value,
      gesture_change_count: gestureChangeCount.value,
      frames: framesProcessed.value,
      facial,
    }
  }
  if (cameraOn.value) {
    return {
      status: 'unavailable',
      camera_on: true,
      look_down_ratio: null,
      head_shake_count: null,
      hand_ratio: null,
      gesture_change_count: null,
      frames: null,
      facial,
    }
  }
  return {
    status: 'camera_off',
    camera_on: false,
    look_down_ratio: null,
    head_shake_count: null,
    hand_ratio: null,
    gesture_change_count: null,
    frames: null,
    facial: unavailableFacial(),
  }
}

function toBehaviorPayload(m: BehaviorMetric): QuestionBehaviorPayload {
  return {
    status: m.status,
    camera_on: m.camera_on,
    frames: m.frames,
    look_down_ratio: m.look_down_ratio,
    head_shake_count: m.head_shake_count,
    hand_ratio: m.hand_ratio,
    gesture_change_count: m.gesture_change_count,
    facial: m.facial ?? null,
  }
}

function hydrateBehaviorFromDetail(d: InterviewDetail) {
  for (const key of Object.keys(perQuestionBehavior)) {
    delete perQuestionBehavior[Number(key)]
  }
  for (const q of d.questions || []) {
    const b = q.behavior
    if (!b || typeof b !== 'object') continue
    const status = (b.status || 'unavailable') as QuestionBehaviorPayload['status']
    const metric: BehaviorMetric = {
      status,
      camera_on: !!b.camera_on,
      frames: b.frames ?? null,
      look_down_ratio: b.look_down_ratio ?? null,
      head_shake_count: b.head_shake_count ?? null,
      hand_ratio: b.hand_ratio ?? null,
      gesture_change_count: b.gesture_change_count ?? null,
      facial: b.facial ?? null,
    }
    if (
      isValidBehaviorMetric(metric) ||
      isValidFacial(metric.facial) ||
      status === 'camera_off' ||
      status === 'unavailable'
    ) {
      perQuestionBehavior[q.id] = metric
    }
  }
}

function rememberLocalBehavior(questionId: number, metric: BehaviorMetric) {
  const prev = perQuestionBehavior[questionId]
  let next: BehaviorMetric = { ...metric }
  if (isValidBehaviorMetric(prev) && !isValidBehaviorMetric(metric)) {
    next = {
      ...prev,
      facial: isValidFacial(metric.facial) ? metric.facial : prev.facial,
    }
  }
  if (isValidFacial(prev?.facial) && !isValidFacial(next.facial)) {
    next = { ...next, facial: prev!.facial }
  }
  perQuestionBehavior[questionId] = next
  return next
}

async function persistQuestionBehavior(questionId: number, metric: BehaviorMetric): Promise<boolean> {
  const interviewId = Number(route.params.id)
  if (!Number.isFinite(interviewId) || interviewId <= 0) return false
  rememberLocalBehavior(questionId, metric)
  behaviorSaving.value = true
  try {
    const { data } = await saveInterviewBehaviorApi(interviewId, {
      question_id: questionId,
      behavior: toBehaviorPayload(metric),
    })
    detail.value = data.data
    hydrateBehaviorFromDetail(data.data)
    return true
  } catch {
    ElMessage.error('行为数据保存失败，请检查网络后重试，避免刷新丢失')
    return false
  } finally {
    behaviorSaving.value = false
  }
}

async function persistCurrentBehavior(options?: { force?: boolean }): Promise<void> {
  const cur = current.value
  if (!cur || detail.value?.status === 'submitted') return
  const snap = snapshotLiveMetric()
  const force = options?.force === true
  if (!force && !hasPersistableBehavior(snap) && hasPersistableBehavior(perQuestionBehavior[cur.id])) {
    return
  }
  if (!force && snap.status === 'unavailable' && !hasPersistableBehavior(snap)) {
    // Avoid spamming empty unavailable writes while camera warms up.
    if (framesProcessed.value <= 0 && !modelError.value) return
  }
  await persistQuestionBehavior(cur.id, snap)
}

function buildBehaviorPayload() {
  const qs = detail.value?.questions || []
  const cur = current.value
  if (cur) {
    rememberLocalBehavior(cur.id, snapshotLiveMetric())
  }
  const questions: BehaviorQuestionMetric[] = []
  let anyCamera = cameraOn.value
  let anyValid = false
  let anyFacial = false
  for (const q of qs) {
    const m = perQuestionBehavior[q.id]
    if (!m) continue
    if (m.camera_on || m.status === 'ok') anyCamera = true
    if (isValidBehaviorMetric(m)) anyValid = true
    if (isValidFacial(m.facial)) anyFacial = true
    questions.push({
      index: q.sort_order,
      question_id: q.id,
      status: m.status,
      camera_on: m.camera_on,
      look_down_ratio: m.look_down_ratio,
      head_shake_count: m.head_shake_count,
      hand_ratio: m.hand_ratio,
      gesture_change_count: m.gesture_change_count,
      frames: m.frames,
      facial: m.facial ?? null,
    })
  }
  if (!anyCamera && !anyValid && !anyFacial && questions.length === 0) return undefined
  return {
    camera_on: anyCamera || anyValid || anyFacial,
    has_behavior_metrics: anyValid,
    has_facial_metrics: anyFacial,
    questions,
  }
}

async function bindVideoStream() {
  await nextTick()
  if (videoEl.value) {
    videoEl.value.srcObject = stream.value
  }
}

watch(stream, () => {
  void bindVideoStream()
})

watch(cameraOn, async (on) => {
  if (!on) {
    stopBehavior()
    return
  }
  await nextTick()
  await bindVideoStream()
  if (!videoEl.value) return
  await initBehavior()
  await startBehavior(videoEl.value)
})

function stopVoiceSideEffects() {
  stopTts()
  cancelRecorder()
  recognizing.value = false
}

onUnmounted(() => {
  void persistCurrentBehavior({ force: true })
  stopVoiceSideEffects()
  stopBehavior()
})

async function load() {
  loading.value = true
  try {
    const { data } = await getInterviewApi(Number(route.params.id))
    detail.value = data.data
    hydrateBehaviorFromDetail(data.data)
    answer.value = data.data.questions[currentIdx.value]?.answer_text || ''
  } finally {
    loading.value = false
  }
}

async function start() {
  const { data } = await startInterviewApi(Number(route.params.id))
  detail.value = data.data
  hydrateBehaviorFromDetail(data.data)
  ElMessage.success('面试已开始')
}

async function pause() {
  stopVoiceSideEffects()
  const cur = current.value
  const snap = cur ? snapshotLiveMetric() : null
  if (cur && snap) rememberLocalBehavior(cur.id, snap)
  const { data } = await pauseInterviewApi(
    Number(route.params.id),
    cur && snap
      ? { question_id: cur.id, behavior: toBehaviorPayload(snap) }
      : undefined,
  )
  detail.value = data.data
  hydrateBehaviorFromDetail(data.data)
  ElMessage.success('已暂停')
}

async function saveAnswer() {
  if (!current.value) return
  stopTts()
  const snap = snapshotLiveMetric()
  rememberLocalBehavior(current.value.id, snap)
  const behavior =
    hasPersistableBehavior(snap) || snap.status === 'camera_off' || modelError.value
      ? toBehaviorPayload(snap)
      : undefined
  const { data } = await answerInterviewApi(
    Number(route.params.id),
    current.value.id,
    answer.value,
    behavior,
  )
  detail.value = data.data
  hydrateBehaviorFromDetail(data.data)
  ElMessage.success('回答已保存')
}

const canInteractAnswer = computed(
  () => !submitting.value && detail.value?.status !== 'submitted' && !recognizing.value,
)

function speakCurrentQuestion() {
  if (!current.value?.content) return
  if (!ttsSupported.value) {
    ElMessage.warning('当前浏览器不支持题目朗读')
    return
  }
  if (recording.value) {
    ElMessage.warning('请先停止录音再朗读题目')
    return
  }
  const ok = speakTts(current.value.content)
  if (!ok) ElMessage.warning('无法朗读当前题目')
}

async function toggleCloudRecording() {
  if (!canInteractAnswer.value) return
  if (recording.value) {
    recognizing.value = true
    try {
      const recorded = await stopRecorder()
      if (!recorded || !current.value) {
        if (recorderError.value) ElMessage.error(recorderError.value)
        else ElMessage.warning('未获取到有效录音')
        return
      }
      if (recorded.durationMs < 500) {
        ElMessage.warning('录音过短，请重新录制')
        return
      }
      const { data } = await uploadAnswerAudioApi(Number(route.params.id), {
        question_id: current.value.id,
        file: recorded.blob,
        filename: `answer-q${current.value.sort_order}.${recorded.extension}`,
      })
      detail.value = data.data
      const q = data.data.questions.find((item) => item.id === current.value?.id)
      answer.value = q?.answer_text || ''
      ElMessage.success('语音识别完成，可继续修改后保存')
    } catch {
      // request interceptor already toasts HTTP errors; keep prior answer untouched
    } finally {
      recognizing.value = false
    }
    return
  }

  stopTts()
  if (!recorderSupported.value) {
    ElMessage.warning('当前浏览器不支持录音，请使用 Chrome / Edge，或改用键盘作答')
    return
  }
  const started = await startRecorder()
  if (!started) {
    ElMessage.error(recorderError.value || '无法开始录音')
  }
}

function unansweredCountAfterSave(): number {
  const qs = detail.value?.questions || []
  let unanswered = 0
  for (let i = 0; i < qs.length; i += 1) {
    const text =
      i === currentIdx.value ? answer.value : qs[i].answer_text || ''
    if (!String(text).trim()) unanswered += 1
  }
  return unanswered
}

async function submit() {
  if (submitting.value) return
  stopVoiceSideEffects()
  const total = detail.value?.questions.length || 0
  const unanswered = unansweredCountAfterSave()
  if (unanswered === total) {
    ElMessage.warning('请至少作答一题后再提交')
    return
  }
  if (unanswered > 0) {
    try {
      await ElMessageBox.confirm(
        `还有 ${unanswered} 题未作答，提交后评价会按现有作答计算，确定提交？`,
        '确认提交',
        { type: 'warning', confirmButtonText: '仍要提交', cancelButtonText: '返回作答' },
      )
    } catch {
      return
    }
  }
  submitting.value = true
  const stillOnSession = () => route.name === 'interview-session'
  if (stillOnSession()) {
    ElMessage.info({
      message: '已提交，正在生成评分，约需 10–40 秒，请勿离开页面',
      duration: 6000,
    })
  }
  try {
    await saveAnswer()
    await persistCurrentBehavior({ force: true })
    const behavior = buildBehaviorPayload()
    const { data } = await submitInterviewApi(Number(route.params.id), behavior)
    detail.value = data.data
    hydrateBehaviorFromDetail(data.data)
    if (stillOnSession()) {
      ElMessage.success('已提交，正在生成评分与扣分说明')
      router.push(`/interview/${data.data.id}/report`)
    } else {
      taskBadge.markDone('interview')
    }
  } catch {
    if (stillOnSession()) {
      ElMessage.error('提交失败，请重试')
    }
  } finally {
    submitting.value = false
  }
}

function switchQ(i: number) {
  if (!detail.value?.questions[i]) return
  stopTts()
  cancelRecorder()
  recognizing.value = false
  currentIdx.value = i
  answer.value = detail.value.questions[i]?.answer_text || ''
}

function goPrev() {
  if (!canGoPrev.value) return
  switchQ(currentIdx.value - 1)
}

function goNext() {
  if (!canGoNext.value) return
  switchQ(currentIdx.value + 1)
}

function isQuestionAnswered(q: { answer_text?: string | null }) {
  return !!(q.answer_text || '').trim()
}

watch(currentIdx, (newIdx, oldIdx) => {
  stopTts()
  if (typeof oldIdx === 'number' && oldIdx >= 0 && detail.value) {
    const oldQ = detail.value.questions[oldIdx]
    if (oldQ) {
      const snap = snapshotLiveMetric()
      rememberLocalBehavior(oldQ.id, snap)
      if (hasPersistableBehavior(snap) || snap.status === 'camera_off' || modelError.value) {
        void persistQuestionBehavior(oldQ.id, snap)
      }
    }
  }
  resetStats()
  if (typeof newIdx === 'number' && detail.value?.questions[newIdx]) {
    answer.value = detail.value.questions[newIdx].answer_text || ''
  }
})

watch(
  () => Number(route.params.id),
  (id, prev) => {
    if (!Number.isFinite(id) || id <= 0 || id === prev) return
    stopVoiceSideEffects()
    currentIdx.value = 0
    answer.value = ''
    void load()
  },
)

onActivated(() => {
  taskBadge.clear('interview')
})

onDeactivated(() => {
  void persistCurrentBehavior({ force: true })
  stopVoiceSideEffects()
})

onMounted(load)
</script>

<template>
  <div class="session-page" v-loading="loading">
    <header class="session-top cp-card">
      <div class="session-top-main">
        <div class="session-top-text">
          <h1>{{ detail?.title || '面试答题' }}</h1>
          <p class="session-meta">
            {{ detail?.interview_type }} · {{ detail?.difficulty }} · {{ statusLabel(detail?.status) }}
            <template v-if="detail && questionTotal">
              · 第 {{ current?.sort_order || currentIdx + 1 }} / {{ questionTotal }} 题
            </template>
            <template v-if="isIntroSession"> · 自我介绍专项</template>
          </p>
        </div>
        <div class="session-actions">
          <el-button
            v-if="detail?.status === 'ready' || detail?.status === 'paused'"
            type="primary"
            class="cp-btn-primary"
            :disabled="submitting"
            @click="start"
          >
            开始/继续
          </el-button>
          <el-button v-if="detail?.status === 'in_progress'" :disabled="submitting" @click="pause">
            暂停
          </el-button>
          <el-button :disabled="submitting" @click="router.push(`/interview/${route.params.id}/report`)">
            报告
          </el-button>
        </div>
      </div>
      <div v-if="detail" class="session-progress">
        <div class="session-progress-row">
          <span class="tiny">答题进度 {{ answeredCount }} / {{ questionTotal }}</span>
          <span class="tiny faint">{{ progressPercent }}%</span>
        </div>
        <div class="session-progress-track" aria-hidden="true">
          <div class="session-progress-fill" :style="{ width: progressPercent + '%' }" />
        </div>
      </div>
    </header>

    <el-alert
      :title="sessionSourceAlert"
      type="info"
      :closable="false"
      show-icon
      class="session-alert"
    />

    <nav v-if="detail" class="q-nav cp-card" aria-label="题目导航">
      <button
        v-for="(q, i) in detail.questions"
        :key="q.id"
        type="button"
        class="q-chip"
        :class="{
          active: i === currentIdx,
          answered: isQuestionAnswered(q),
        }"
        @click="switchQ(i)"
      >
        <span class="q-chip-idx">Q{{ q.sort_order }}</span>
        <span class="q-chip-type">{{ q.question_type }}</span>
        <span v-if="isQuestionAnswered(q)" class="q-chip-dot" title="已答" />
      </button>
    </nav>

    <div v-if="detail" class="session-body">
      <section class="work-pane">
        <div v-if="current" class="cp-card work-card question-card">
          <div class="question-head">
            <div>
              <h2>第 {{ current.sort_order }} 题</h2>
              <div class="question-tags">
                <el-tag size="small" effect="plain">{{ questionSourceLabel(current.question_source) }}</el-tag>
                <el-tag size="small" effect="plain" type="info">{{ current.difficulty }}</el-tag>
                <el-tag v-if="isQuestionAnswered(current)" size="small" type="success" effect="plain">
                  已答
                </el-tag>
              </div>
            </div>
            <el-button
              plain
              :disabled="!canInteractAnswer || !ttsSupported"
              @click="ttsSpeaking ? stopTts() : speakCurrentQuestion()"
            >
              {{ ttsSpeaking ? '停止播报' : '播报题目' }}
            </el-button>
          </div>
          <p class="question-body">{{ current.content }}</p>
          <p v-if="current.basis" class="faint session-basis">出题依据：{{ current.basis }}</p>
          <el-alert
            v-if="isIntroQuestion"
            title="自我介绍建议：背景 → 技能/项目亮点 → 岗位匹配 → 求职动机；尽量带量化结果。"
            type="success"
            :closable="false"
            show-icon
            class="session-intro-alert"
          />
        </div>

        <div v-if="current" class="cp-card work-card voice-card">
          <div class="voice-bar">
            <el-button
              :type="recording ? 'danger' : 'primary'"
              class="cp-btn-primary"
              :loading="recognizing"
              :disabled="(!canInteractAnswer && !recording) || (!recorderSupported && !recording)"
              @click="toggleCloudRecording"
            >
              {{ recognizing ? '识别中…' : recording ? '停止并识别' : '开始录音' }}
            </el-button>
            <span v-if="recognizing" class="voice-live">正在上传并识别，请稍候…</span>
            <span v-else-if="recording" class="voice-live">录音中…说完后点「停止并识别」</span>
            <span v-else-if="ttsSpeaking" class="faint session-voice-hint">正在播报题目…</span>
            <span v-else class="faint session-voice-hint">
              录音走云端识别并回填下方文本，可再手工修改后保存。
            </span>
          </div>
        </div>

        <div v-if="current" class="cp-card work-card answer-card">
          <div class="answer-label">你的回答</div>
          <el-input
            v-model="answer"
            type="textarea"
            class="answer-input"
            :autosize="{ minRows: 4, maxRows: 8 }"
            :placeholder="
              isIntroQuestion
                ? '可用录音识别或键盘作答：完整自我介绍…'
                : '请填写真实回答，也可录音识别'
            "
            :disabled="submitting || detail.status === 'submitted' || recognizing"
          />
        </div>

        <div v-if="current" class="session-foot-actions">
          <el-button :disabled="!canInteractAnswer" @click="saveAnswer">保存回答</el-button>
          <el-button :disabled="!canGoPrev || submitting || recognizing || recording" @click="goPrev">
            上一题
          </el-button>
          <el-button :disabled="!canGoNext || submitting || recognizing || recording" @click="goNext">
            下一题
          </el-button>
          <el-button
            type="primary"
            class="cp-btn-primary foot-submit"
            :loading="submitting"
            :disabled="submitting || detail.status === 'submitted' || recognizing || recording"
            @click="submit"
          >
            {{ submitting ? '评分生成中…' : '提交面试并打分' }}
          </el-button>
        </div>
      </section>

      <aside class="monitor-pane">
        <div class="cp-card monitor-card">
          <div class="camera-head">
            <h3>线上面试监控</h3>
            <span v-if="cameraOn" class="chip camera-live-chip">
              <i class="camera-dot" />监控中
            </span>
          </div>

          <div v-if="cameraError" class="camera-error">
            <div class="camera-placeholder">
              <p class="tiny">{{ cameraError }}</p>
              <button class="btn btn-sm btn-outline" type="button" @click="startCamera">重试</button>
            </div>
            <BehaviorDashboard
              compact
              :camera-on="false"
              :camera-error="cameraError"
              :model-status="modelStatus"
              :model-error="modelError"
              :model-delegate="modelDelegate"
              :face-detected="false"
              :frames-processed="0"
              :head-pitch-deg="null"
              :head-yaw-deg="null"
              :look-down-ratio="0"
              :head-shake-count="0"
              :hand-ratio="0"
              :gesture-change-count="0"
              :facial="null"
            />
          </div>

          <div v-else-if="!cameraOn" class="camera-idle">
            <div class="camera-placeholder">
              <p class="tiny faint">开启摄像头，画面仅本地预览，不会上传。</p>
              <button class="btn btn-sm btn-primary" type="button" @click="startCamera">开启摄像头</button>
            </div>
            <BehaviorDashboard
              compact
              :camera-on="false"
              :camera-error="null"
              :model-status="modelStatus"
              :model-error="modelError"
              :model-delegate="modelDelegate"
              :face-detected="false"
              :frames-processed="0"
              :head-pitch-deg="null"
              :head-yaw-deg="null"
              :look-down-ratio="0"
              :head-shake-count="0"
              :hand-ratio="0"
              :gesture-change-count="0"
              :facial="null"
            />
          </div>

          <div v-else class="camera-preview">
            <video ref="videoEl" class="camera-video" autoplay playsinline muted />
            <button class="btn btn-sm btn-outline camera-toggle" type="button" @click="stopCamera">
              关闭摄像头
            </button>
            <BehaviorDashboard
              compact
              :camera-on="cameraOn"
              :camera-error="cameraError"
              :model-status="modelStatus"
              :model-error="modelError"
              :model-delegate="modelDelegate"
              :face-detected="faceDetected"
              :frames-processed="framesProcessed"
              :head-pitch-deg="headPitchDeg"
              :head-yaw-deg="headYawDeg"
              :look-down-ratio="lookDownRatio"
              :head-shake-count="headShakeCount"
              :hand-ratio="handRatio"
              :gesture-change-count="gestureChangeCount"
              :facial="facialSnapshot"
            />
          </div>

          <details class="behavior-box">
            <summary class="tiny faint behavior-title">线上面试行为要求</summary>
            <ol class="behavior-list">
              <li v-for="(rule, i) in BEHAVIOR_RULES" :key="'cam-rule-' + i" class="tiny faint">
                {{ i + 1 }}. {{ rule }}
              </li>
            </ol>
          </details>
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.session-page {
  min-width: 0;
  max-width: 100%;
  overflow-x: hidden;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.session-top {
  padding: 16px 18px;
  border-radius: 12px;
}
.session-top-main {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.session-top-text h1 {
  margin: 0 0 4px;
  font-size: 22px;
  line-height: 1.3;
  font-weight: 700;
}
.session-meta {
  margin: 0;
  color: var(--muted, #64748b);
  font-size: 13px;
  line-height: 1.45;
}
.session-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.session-progress {
  margin-top: 12px;
}
.session-progress-row {
  display: flex;
  justify-content: space-between;
  margin-bottom: 6px;
}
.session-progress-track {
  height: 6px;
  border-radius: 999px;
  background: #e8eef7;
  overflow: hidden;
}
.session-progress-fill {
  height: 100%;
  border-radius: inherit;
  background: var(--blue, #2563eb);
  transition: width 0.2s ease;
}

.session-alert {
  margin: 0;
}

.q-nav {
  display: flex;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 12px;
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}
.q-chip {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 36px;
  padding: 6px 12px;
  border: 1px solid var(--line, #dce4f2);
  border-radius: 999px;
  background: #fff;
  color: var(--text, #0f172a);
  cursor: pointer;
  font-size: 12.5px;
  line-height: 1.2;
}
.q-chip:hover {
  border-color: #b7c7e4;
}
.q-chip.active {
  border-color: var(--blue, #2563eb);
  background: rgba(37, 99, 235, 0.08);
  color: var(--blue, #2563eb);
  font-weight: 600;
}
.q-chip.answered:not(.active) {
  background: #f3faf6;
  border-color: #c6e5d4;
}
.q-chip-idx {
  font-variant-numeric: tabular-nums;
}
.q-chip-type {
  max-width: 88px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--muted, #64748b);
}
.q-chip.active .q-chip-type {
  color: inherit;
}
.q-chip-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--green, #0e9f6e);
}

.session-body {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(320px, 1fr);
  gap: 14px;
  align-items: start;
  min-width: 0;
}
.work-pane,
.monitor-pane {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.work-card {
  padding: 16px 18px;
  border-radius: 12px;
}
.question-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}
.question-head h2 {
  margin: 0 0 8px;
  font-size: 17px;
  font-weight: 700;
}
.question-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.question-body {
  margin: 0;
  font-size: 15.5px;
  line-height: 1.7;
  color: var(--text, #0f172a);
  white-space: pre-wrap;
}
.session-basis {
  margin: 10px 0 0;
  font-size: 12px;
  line-height: 1.5;
}
.session-intro-alert {
  margin-top: 12px;
}

.voice-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.session-voice-hint {
  font-size: 12.5px;
  line-height: 1.4;
}
.voice-live {
  color: #b91c1c;
  font-size: 12.5px;
  font-weight: 600;
  animation: pulse 1.2s ease-in-out infinite;
}

.answer-label {
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 8px;
}
.answer-input :deep(textarea) {
  min-height: 110px;
  max-height: 200px;
  font-size: 14.5px;
  line-height: 1.6;
}

.session-foot-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
  padding: 4px 0 8px;
}
.foot-submit {
  margin-left: auto;
}

.monitor-card {
  padding: 14px;
  border-radius: 12px;
  position: sticky;
  top: 12px;
}
.camera-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 10px;
}
.camera-head h3 {
  margin: 0;
  font-size: 15px;
}
.camera-live-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}
.camera-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--green, #0e9f6e);
  box-shadow: 0 0 0 3px rgba(14, 159, 110, 0.18);
}
.camera-idle,
.camera-error,
.camera-preview {
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: 100%;
}
.camera-placeholder {
  width: 100%;
  aspect-ratio: 16 / 9;
  border-radius: 10px;
  border: 1px dashed var(--line-2, #d7e0ef);
  background: #f7f9fc;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 16px;
  text-align: center;
  box-sizing: border-box;
}
.camera-video {
  width: 100%;
  aspect-ratio: 16 / 9;
  max-height: none;
  object-fit: cover;
  border-radius: 10px;
  border: 1px solid var(--line-2, #d7e0ef);
  background: #0b1b34;
  transform: scaleX(-1);
}
.camera-toggle {
  align-self: flex-start;
}
.behavior-box {
  margin-top: 4px;
  padding-top: 8px;
  border-top: 1px dashed var(--line-2, #d7e0ef);
}
.behavior-title {
  cursor: pointer;
  font-weight: 600;
  list-style: none;
}
.behavior-title::-webkit-details-marker {
  display: none;
}
.behavior-list {
  margin: 8px 0 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 4px;
}

@keyframes pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.45;
  }
}

@media (max-width: 1100px) {
  .session-body {
    grid-template-columns: minmax(0, 1.1fr) minmax(280px, 1fr);
  }
}

@media (max-width: 1024px) {
  .session-body {
    grid-template-columns: 1fr;
  }
  .monitor-card {
    position: static;
  }
  .foot-submit {
    margin-left: 0;
  }
  .q-chip-type {
    max-width: 72px;
  }
}

@media (max-width: 768px) {
  .session-top-text h1 {
    font-size: 19px;
  }
  .question-body {
    font-size: 15px;
  }
  .answer-input :deep(textarea) {
    min-height: 100px;
    max-height: 180px;
  }
  .session-foot-actions {
    gap: 8px;
  }
  .foot-submit {
    width: 100%;
  }
}
</style>
