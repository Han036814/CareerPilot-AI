<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  answerInterviewApi,
  getInterviewApi,
  pauseInterviewApi,
  startInterviewApi,
  submitInterviewApi,
  type InterviewDetail,
} from '@/api/interview'
import { useSpeechInput } from '@/composables/useSpeechInput'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const detail = ref<InterviewDetail | null>(null)
const currentIdx = ref(0)
const answer = ref('')

const current = computed(() => detail.value?.questions[currentIdx.value])
const isIntroSession = computed(() => detail.value?.interview_type === '自我介绍')
const isIntroQuestion = computed(() => (current.value?.question_type || '').includes('自我介绍'))

const { listening, supported: speechSupported, toggle: toggleSpeech, stop: stopSpeech } = useSpeechInput(
  () => answer.value,
  (v) => {
    answer.value = v
  },
)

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

async function submit() {
  stopSpeech()
  await saveAnswer()
  const { data } = await submitInterviewApi(Number(route.params.id))
  detail.value = data.data
  ElMessage.success('已提交，正在生成评分与扣分说明')
  router.push(`/interview/${data.data.id}/report`)
}

function switchQ(i: number) {
  stopSpeech()
  currentIdx.value = i
  answer.value = detail.value?.questions[i]?.answer_text || ''
}

watch(currentIdx, () => stopSpeech())

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>{{ detail?.title || '面试答题' }}</h1>
        <p>
          {{ detail?.interview_type }} · {{ detail?.difficulty }} · {{ detail?.status }}
          <template v-if="isIntroSession"> · 自我介绍专项（提交后按结构打分并给出扣分原因）</template>
        </p>
      </div>
      <div style="display: flex; gap: 8px; flex-wrap: wrap">
        <el-button v-if="detail?.status === 'ready' || detail?.status === 'paused'" type="primary" class="cp-btn-primary" @click="start">开始/继续</el-button>
        <el-button v-if="detail?.status === 'in_progress'" @click="pause">暂停</el-button>
        <el-button @click="router.push(`/interview/${route.params.id}/report`)">报告</el-button>
      </div>
    </div>
    <el-alert :title="detail?.disclaimer || '当前面试题与评价由规则引擎生成。'" type="info" :closable="false" show-icon style="margin-bottom: 14px" />

    <div v-if="detail" class="grid-2">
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
          <el-tag size="small" style="margin-left: 6px">{{ q.question_source }}</el-tag>
          <el-tag v-if="q.answer_text" type="success" size="small" style="margin-left: 4px">已答</el-tag>
        </div>
      </div>
      <div class="cp-card section-card" v-if="current">
        <h3>第 {{ current.sort_order }} 题</h3>
        <p>{{ current.content }}</p>
        <p class="faint" style="font-size: 12.5px">出题依据：{{ current.basis }}</p>
        <el-alert
          v-if="isIntroQuestion"
          title="自我介绍建议：背景 → 技能/项目亮点 → 岗位匹配 → 求职动机；尽量带量化结果。支持语音输入。"
          type="success"
          :closable="false"
          show-icon
          style="margin-bottom: 10px"
        />
        <div class="voice-bar">
          <el-button
            :type="listening ? 'danger' : 'primary'"
            plain
            :disabled="detail.status === 'submitted' || !speechSupported"
            @click="toggleSpeech"
          >
            {{ listening ? '停止语音' : '语音输入' }}
          </el-button>
          <span v-if="listening" class="voice-live">正在听写…</span>
          <span v-else-if="!speechSupported" class="faint" style="font-size: 12px">当前浏览器不支持语音，请用 Chrome/Edge</span>
          <span v-else class="faint" style="font-size: 12px">需联网（浏览器云端识别）。点后说话，文本写入下方，可再改</span>
        </div>
        <el-input
          v-model="answer"
          type="textarea"
          :rows="10"
          :placeholder="isIntroQuestion ? '可用语音或键盘作答：完整自我介绍…' : '请填写真实回答，也可使用语音输入'"
          :disabled="detail.status === 'submitted'"
        />
        <div style="display: flex; gap: 8px; margin-top: 12px; flex-wrap: wrap">
          <el-button :disabled="detail.status === 'submitted'" @click="saveAnswer">保存回答</el-button>
          <el-button type="primary" class="cp-btn-primary" :disabled="detail.status === 'submitted'" @click="submit">提交面试并打分</el-button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.q-item {
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: 8px;
  margin-bottom: 8px;
  cursor: pointer;
}
.q-item.active { border-color: var(--blue); background: rgba(37, 99, 235, 0.06); }
.voice-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 10px;
}
.voice-live {
  color: #b91c1c;
  font-size: 12.5px;
  font-weight: 600;
  animation: pulse 1.2s ease-in-out infinite;
}
@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.45; }
}
</style>
