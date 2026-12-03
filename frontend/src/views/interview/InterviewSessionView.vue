<script setup lang="ts">
import { computed, nextTick, onActivated, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  answerInterviewApi,
  getInterviewApi,
  pauseInterviewApi,
  startInterviewApi,
  submitInterviewApi,
  type BehaviorQuestionMetric,
  type InterviewDetail,
} from '@/api/interview'
import { useBehaviorMonitor } from '@/composables/useBehaviorMonitor'
import { useCamera } from '@/composables/useCamera'
import { useSpeechInput } from '@/composables/useSpeechInput'
import { questionSourceLabel, statusLabel } from '@/utils/interviewLabels'
import { useTaskBadgeStore } from '@/stores/taskBadge'

type BehaviorMetric = Omit<BehaviorQuestionMetric, 'index'>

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

const { listening, supported: speechSupported, toggle: toggleSpeech, stop: stopSpeech } = useSpeechInput(
  () => answer.value,
  (v) => {
    answer.value = v
  },
)

const { cameraOn, cameraError, stream, startCamera, stopCamera } = useCamera()
const {
  modelStatus,
  modelError,
  lookDownRatio,
  headShakeCount,
  handRatio,
  gestureChangeCount,
  framesProcessed,
  init: initBehavior,
  start: startBehavior,
  stop: stopBehavior,
  resetStats,
} = useBehaviorMonitor()
const videoEl = ref<HTMLVideoElement | null>(null)
const perQuestionBehavior: Record<number, BehaviorMetric> = {}

function snapshotLiveMetric(): BehaviorMetric {
  return {
    look_down_ratio: lookDownRatio.value,
    head_shake_count: headShakeCount.value,
    hand_ratio: handRatio.value,
    gesture_change_count: gestureChangeCount.value,
    frames: framesProcessed.value,
  }
}

function buildBehaviorPayload() {
  const qs = detail.value?.questions || []
  const cur = current.value
  if (cur && framesProcessed.value > 0) {
    perQuestionBehavior[cur.id] = snapshotLiveMetric()
  }
  const questions: BehaviorQuestionMetric[] = qs.map((q) => {
    const m = perQuestionBehavior[q.id]
    return {
      index: q.sort_order,
      look_down_ratio: m?.look_down_ratio ?? 0,
      head_shake_count: m?.head_shake_count ?? 0,
      hand_ratio: m?.hand_ratio ?? 0,
      gesture_change_count: m?.gesture_change_count ?? 0,
      frames: m?.frames ?? 0,
    }
  })
  const hasMetrics = questions.some(
    (q) =>
      q.frames > 0 ||
      q.head_shake_count > 0 ||
      q.gesture_change_count > 0 ||
      q.look_down_ratio > 0 ||
      q.hand_ratio > 0,
  )
  if (!cameraOn.value && !hasMetrics) return undefined
  return { camera_on: cameraOn.value, questions }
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

onUnmounted(() => {
  stopBehavior()
})

async function load() {
  loading.value = true
  try {
    const { data } = await getInterviewApi(Number(route.params.id))
    detail.value = data.data
    answer.value = data.data.questions[currentIdx.value]?.answer_text || ''
  } finally {
    loading.value = false
  }
}

async function start() {
  const { data } = await startInterviewApi(Number(route.params.id))
  detail.value = data.data
  ElMessage.success('面试已开始')
}

async function pause() {
  stopSpeech()
  const { data } = await pauseInterviewApi(Number(route.params.id))
  detail.value = data.data
  ElMessage.success('已暂停')
}

async function saveAnswer() {
  if (!current.value) return
  stopSpeech()
  const { data } = await answerInterviewApi(Number(route.params.id), current.value.id, answer.value)
  detail.value = data.data
  ElMessage.success('回答已保存')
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
  stopSpeech()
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
    const behavior = buildBehaviorPayload()
    const { data } = await submitInterviewApi(Number(route.params.id), behavior)
    detail.value = data.data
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
  stopSpeech()
  currentIdx.value = i
  answer.value = detail.value?.questions[i]?.answer_text || ''
}

watch(currentIdx, (_newIdx, oldIdx) => {
  stopSpeech()
  if (typeof oldIdx === 'number' && oldIdx >= 0 && detail.value) {
    const oldQ = detail.value.questions[oldIdx]
    if (oldQ && framesProcessed.value > 30) {
      perQuestionBehavior[oldQ.id] = snapshotLiveMetric()
    }
  }
  resetStats()
})

watch(
  () => Number(route.params.id),
  (id, prev) => {
    if (!Number.isFinite(id) || id <= 0 || id === prev) return
    currentIdx.value = 0
    answer.value = ''
    void load()
  },
)

onActivated(() => {
  taskBadge.clear('interview')
})

onMounted(load)
</script>

<template>
  <div class="session-page" v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>{{ detail?.title || '面试答题' }}</h1>
        <p>
          {{ detail?.interview_type }} · {{ detail?.difficulty }} · {{ statusLabel(detail?.status) }}
          <template v-if="isIntroSession"> · 自我介绍专项（提交后按结构打分并给出扣分原因）</template>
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
        <el-button v-if="detail?.status === 'in_progress'" :disabled="submitting" @click="pause">暂停</el-button>
        <el-button :disabled="submitting" @click="router.push(`/interview/${route.params.id}/report`)">报告</el-button>
      </div>
    </div>

    <el-alert
      :title="sessionSourceAlert"
      type="info"
      :closable="false"
      show-icon
      class="session-alert"
    />

    <div v-if="detail" class="grid-2 session-layout">
      <div class="cp-card section-card">
        <h3>题目列表</h3>
        <div
          v-for="(q, i) in detail.questions"
          :key="q.id"
          class="q-item"
          :class="{ active: i === currentIdx }"
          @click="switchQ(i)"
        >
          <b>Q{{ q.sort_order }}</b> {{ q.question_type }}
          <el-tag size="small" class="q-tag">{{ questionSourceLabel(q.question_source) }}</el-tag>
          <el-tag v-if="q.answer_text" type="success" size="small" class="q-tag-answered">已答</el-tag>
        </div>
      </div>

      <div class="session-right">
        <div v-if="current" class="cp-card section-card">
          <h3>第 {{ current.sort_order }} 题</h3>
          <p>{{ current.content }}</p>
          <p v-if="current.basis" class="faint session-basis">出题依据：{{ current.basis }}</p>
          <el-alert
            v-if="isIntroQuestion"
            title="自我介绍建议：背景 → 技能/项目亮点 → 岗位匹配 → 求职动机；尽量带量化结果。支持语音输入。"
            type="success"
            :closable="false"
            show-icon
            class="session-intro-alert"
          />
          <div class="voice-bar">
            <el-button
              :type="listening ? 'danger' : 'primary'"
              plain
              :disabled="submitting || detail.status === 'submitted' || !speechSupported"
              @click="toggleSpeech"
            >
              {{ listening ? '停止语音' : '语音输入' }}
            </el-button>
            <span v-if="listening" class="voice-live">正在听写…</span>
            <span v-else-if="!speechSupported" class="faint session-voice-hint">当前浏览器不支持语音，请用 Chrome/Edge</span>
            <span v-else class="faint session-voice-hint">需联网（浏览器云端识别）。点后说话，文本写入下方，可再改</span>
          </div>
          <el-input
            v-model="answer"
            type="textarea"
            :rows="10"
            :placeholder="isIntroQuestion ? '可用语音或键盘作答：完整自我介绍…' : '请填写真实回答，也可使用语音输入'"
            :disabled="submitting || detail.status === 'submitted'"
          />
          <div class="session-foot-actions">
            <el-button :disabled="submitting || detail.status === 'submitted'" @click="saveAnswer">保存回答</el-button>
            <el-button
              type="primary"
              class="cp-btn-primary"
              :loading="submitting"
              :disabled="submitting || detail.status === 'submitted'"
              @click="submit"
            >
              {{ submitting ? '评分生成中…' : '提交面试并打分' }}
            </el-button>
          </div>
        </div>

        <div class="cp-card section-card camera-card">
          <div class="camera-head">
            <h3>线上面试监控</h3>
            <span v-if="cameraOn" class="chip camera-live-chip">
              <i class="camera-dot" />监控中
            </span>
          </div>

          <div v-if="cameraError" class="camera-error">
            <p class="tiny">{{ cameraError }}</p>
            <button class="btn btn-sm btn-outline" type="button" @click="startCamera">重试</button>
          </div>

          <div v-else-if="!cameraOn" class="camera-idle">
            <p class="tiny faint">开启摄像头，模拟线上面试环境。画面仅本地预览，不会上传。</p>
            <button class="btn btn-sm btn-primary" type="button" @click="startCamera">开启摄像头</button>
          </div>

          <div v-else class="camera-preview">
            <video
              ref="videoEl"
              class="camera-video"
              autoplay
              playsinline
              muted
            />
            <div class="behavior-metrics mono tiny faint">
              <template v-if="modelStatus === 'loading'">行为模型加载中…</template>
              <template v-else-if="modelStatus === 'error'">{{ modelError || '行为模型不可用' }}</template>
              <template v-else-if="modelStatus === 'ready'">
                低头 {{ (lookDownRatio * 100).toFixed(0) }}% · 晃头 {{ headShakeCount }} 次 · 手势
                {{ (handRatio * 100).toFixed(0) }}% · 手势变化 {{ gestureChangeCount }} 次
              </template>
              <template v-else>--</template>
            </div>
            <button class="btn btn-sm btn-outline" type="button" @click="stopCamera">关闭摄像头</button>
          </div>

          <div class="behavior-box">
            <div class="tiny faint behavior-title">线上面试行为要求</div>
            <ol class="behavior-list">
              <li v-for="(rule, i) in BEHAVIOR_RULES" :key="'cam-rule-' + i" class="tiny faint">
                {{ i + 1 }}. {{ rule }}
              </li>
            </ol>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.session-page {
  min-width: 0;
}
.session-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.session-alert {
  margin-bottom: 14px;
}
.session-right {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}
.q-item {
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: 8px;
  margin-bottom: 8px;
  cursor: pointer;
}
.q-item.active {
  border-color: var(--blue);
  background: rgba(37, 99, 235, 0.06);
}
.q-tag {
  margin-left: 6px;
}
.q-tag-answered {
  margin-left: 4px;
}
.session-basis {
  font-size: 12.5px;
}
.session-intro-alert {
  margin-bottom: 10px;
}
.voice-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}
.session-voice-hint {
  font-size: 12px;
}
.voice-live {
  color: #b91c1c;
  font-size: 12.5px;
  font-weight: 600;
  animation: pulse 1.2s ease-in-out infinite;
}
.session-foot-actions {
  display: flex;
  gap: 8px;
  margin-top: 12px;
  flex-wrap: wrap;
}
.camera-card {
  min-width: 0;
}
.camera-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.camera-head h3 {
  margin: 0;
}
.camera-live-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.camera-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--green);
  box-shadow: 0 0 0 3px rgba(14, 159, 110, 0.18);
}
.camera-idle,
.camera-error,
.camera-preview {
  display: flex;
  flex-direction: column;
  gap: 10px;
  align-items: flex-start;
  width: 100%;
}
.behavior-metrics {
  width: 100%;
  line-height: 1.5;
  word-break: break-word;
}
.camera-video {
  width: 100%;
  max-height: 380px;
  aspect-ratio: 4 / 3;
  object-fit: cover;
  border-radius: 10px;
  border: 1px solid var(--line-2);
  background: #0b1b34;
  transform: scaleX(-1);
}
.behavior-box {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed var(--line-2);
}
.behavior-title {
  margin-bottom: 6px;
  font-weight: 600;
}
.behavior-list {
  margin: 0;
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

@media (max-width: 768px) {
  .session-layout {
    display: flex;
    flex-direction: column;
  }
}
</style>
