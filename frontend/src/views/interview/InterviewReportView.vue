<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { evaluateInterviewApi, interviewReportApi, type InterviewReport } from '@/api/interview'
import {
  evalStatusLabel,
  evaluationAlertText,
  evaluationSourceLabel,
} from '@/utils/interviewLabels'

type Deduction = { index?: number; category?: string; reason: string; points: number }

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const report = ref<InterviewReport | null>(null)

const evaluation = computed(() => {
  const raw = report.value?.interview?.evaluation
  return raw && typeof raw === 'object' ? (raw as Record<string, unknown>) : null
})

const items = computed(() => {
  const list = evaluation.value?.items
  return Array.isArray(list) ? (list as Array<Record<string, unknown>>) : []
})

const flatDeductions = computed<Deduction[]>(() => {
  const list = evaluation.value?.deductions
  if (Array.isArray(list) && list.length) {
    return list
      .filter((d): d is Record<string, unknown> => !!d && typeof d === 'object')
      .map((d) => ({
        index: Number(d.index || 0),
        category: String(d.category || ''),
        reason: String(d.reason || ''),
        points: Number(d.points || 0),
      }))
      .filter((d) => d.reason)
  }
  const fromItems: Deduction[] = []
  for (const it of items.value) {
    const deds = it.deductions
    if (!Array.isArray(deds)) continue
    for (const d of deds) {
      if (!d || typeof d !== 'object') continue
      const row = d as Record<string, unknown>
      const reason = String(row.reason || '')
      if (!reason) continue
      fromItems.push({
        index: Number(it.index || 0),
        category: String(it.category || ''),
        reason,
        points: Number(row.points || 0),
      })
    }
  }
  return fromItems
})

const headerTitle = computed(() => {
  const iv = report.value?.interview
  if (!iv) return ''
  const title = (iv.title || '').trim()
  const job = (iv.job_title || '').trim()
  if (!job) return title
  if (title === job) return title
  if (title.endsWith(` · ${job}`) || title.endsWith(`·${job}`)) return title
  return `${title} · ${job}`
})

const alertTitle = computed(() => evaluationAlertText(evaluation.value))

const sourceLine = computed(() => {
  if (!evaluation.value) return ''
  return evaluationSourceLabel(
    String(evaluation.value.provider || ''),
    String(evaluation.value.model || ''),
    String(evaluation.value.source || ''),
  )
})

const isDemoRecord = computed(() => String(evaluation.value?.source || '') === 'demo')

const canReEvaluate = computed(
  () => (report.value?.completed_questions || 0) > 0 && !isDemoRecord.value,
)

const summaryText = computed(() => {
  const s = evaluation.value?.summary
  return typeof s === 'string' ? s : ''
})

type BehaviorQMetric = {
  index: number
  look_down_ratio: number
  head_shake_count: number
  hand_ratio: number
  gesture_change_count: number
  frames: number
}

const behaviorReport = computed(() => {
  const raw = evaluation.value?.behavior
  if (!raw || typeof raw !== 'object') return null
  return raw as { camera_on?: boolean; questions?: unknown }
})

const behaviorEnabled = computed(
  () => !!behaviorReport.value && behaviorReport.value.camera_on === true,
)

const behaviorQuestions = computed<BehaviorQMetric[]>(() => {
  const list = behaviorReport.value?.questions
  if (!Array.isArray(list)) return []
  return list
    .filter((q): q is Record<string, unknown> => !!q && typeof q === 'object')
    .map((q) => ({
      index: Number(q.index || 0),
      look_down_ratio: Number(q.look_down_ratio || 0),
      head_shake_count: Number(q.head_shake_count || 0),
      hand_ratio: Number(q.hand_ratio || 0),
      gesture_change_count: Number(q.gesture_change_count || 0),
      frames: Number(q.frames || 0),
    }))
})

const behaviorDeductions = computed<Deduction[]>(() => {
  const list = evaluation.value?.behavior_deductions
  if (!Array.isArray(list)) return []
  return list
    .filter((d): d is Record<string, unknown> => !!d && typeof d === 'object')
    .map((d) => ({
      index: Number(d.index || 0),
      category: String(d.category || 'behavior'),
      reason: String(d.reason || ''),
      points: Number(d.points || 0),
    }))
    .filter((d) => d.reason)
})

const behaviorNote = computed(() => {
  const n = evaluation.value?.behavior_note
  return typeof n === 'string' ? n : ''
})

function pct(ratio: number) {
  return Math.round(ratio * 100)
}

function itemDeductions(it: Record<string, unknown>): Deduction[] {
  const deds = it.deductions
  if (!Array.isArray(deds)) return []
  return deds
    .filter((d): d is Record<string, unknown> => !!d && typeof d === 'object')
    .map((d) => ({
      reason: String(d.reason || ''),
      points: Number(d.points || 0),
    }))
    .filter((d) => d.reason)
}

async function load() {
  loading.value = true
  try {
    const { data } = await interviewReportApi(Number(route.params.id))
    report.value = data.data
  } finally {
    loading.value = false
  }
}

async function tryEvaluate() {
  if (isDemoRecord.value) {
    ElMessage.warning('演示报告不支持重新评价')
    return
  }
  if (!canReEvaluate.value) {
    ElMessage.warning('本次 0 题作答，先补充回答后再评价')
    return
  }
  try {
    await evaluateInterviewApi(Number(route.params.id))
    ElMessage.success('评价已更新（含扣分原因）')
    await load()
  } catch (err: unknown) {
    const msg =
      (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
      '评价失败'
    ElMessage.error(typeof msg === 'string' ? msg : '评价失败')
  }
}

onMounted(load)
</script>

<template>
  <div class="report-page" v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>面试报告</h1>
        <p v-if="report">{{ headerTitle }}</p>
      </div>
      <div class="report-actions">
        <el-button @click="router.push(`/interview/${route.params.id}`)">返回答题</el-button>
        <el-button
          type="primary"
          class="cp-btn-primary"
          :disabled="!canReEvaluate"
          @click="tryEvaluate"
        >
          重新评价
        </el-button>
      </div>
    </div>

    <p v-if="report && isDemoRecord" class="tiny faint report-zero-hint">
      该报告为演示种子数据（demo），不支持重新评价，以免覆盖原始演示分数。
    </p>
    <p
      v-else-if="report && !isDemoRecord && (report.completed_questions || 0) === 0"
      class="tiny faint report-zero-hint"
    >
      本次 0 题作答，先补充回答后再评价
    </p>

    <el-alert
      v-if="report"
      :title="alertTitle"
      type="info"
      :closable="false"
      show-icon
      class="report-alert"
    />

    <div v-if="report" class="grid-2 report-grid">
      <div class="cp-card section-card">
        <h3>概览</h3>
        <p>已完成 {{ report.completed_questions }} · 未完成 {{ report.unanswered_questions }}</p>
        <p>评价状态：{{ evalStatusLabel(report.evaluation_status) }}</p>
        <template v-if="evaluation">
          <p class="report-score">
            {{ evaluation.overall_score }}
            <span class="report-score-sub">/ 100 · {{ evaluation.level }}</span>
          </p>
          <p v-if="summaryText" class="faint">{{ summaryText }}</p>
          <p v-if="sourceLine" class="faint report-source">{{ sourceLine }}</p>
        </template>
        <h4 class="report-suggest-title">建议</h4>
        <ul class="muted">
          <li v-for="(s, i) in report.suggestions" :key="i">{{ s }}</li>
        </ul>
      </div>

      <div class="cp-card section-card">
        <h3>扣分原因汇总</h3>
        <div v-if="flatDeductions.length">
          <div v-for="(d, i) in flatDeductions" :key="i" class="ded-row">
            <span class="ded-pts">-{{ d.points }}</span>
            <div>
              <b v-if="d.index">Q{{ d.index }}</b>
              <span v-if="d.category" class="faint"> · {{ d.category }}</span>
              <p>{{ d.reason }}</p>
            </div>
          </div>
        </div>
        <p v-else-if="!evaluation" class="faint">尚未生成评价</p>
        <p v-else class="faint">本次评价未记录扣分项（满分或未触发扣分）</p>
      </div>
    </div>

    <div v-if="report" class="cp-card section-card">
      <h3>线上面试行为</h3>
      <template v-if="behaviorEnabled">
        <div v-if="behaviorQuestions.length" class="behavior-q-list">
          <div v-for="q in behaviorQuestions" :key="q.index" class="list-row">
            <span class="badge">Q{{ q.index }}</span>
            <span class="tiny">
              低头 {{ pct(q.look_down_ratio) }}% · 晃头 {{ q.head_shake_count }} 次 · 手势
              {{ pct(q.hand_ratio) }}% · 手势变化 {{ q.gesture_change_count }} 次
            </span>
          </div>
        </div>
        <p v-else class="faint tiny">摄像头已开启，但无逐题行为采样</p>
        <div v-if="behaviorDeductions.length" class="behavior-ded-list">
          <div v-for="(d, i) in behaviorDeductions" :key="'bd-' + i" class="ded-row">
            <span class="ded-pts">-{{ d.points }}</span>
            <p>{{ d.reason }}</p>
          </div>
        </div>
        <p v-if="behaviorNote" class="tiny faint">{{ behaviorNote }}</p>
      </template>
      <p v-else class="faint">未开启摄像头，未进行行为评估</p>
    </div>

    <div v-if="report" class="cp-card section-card report-items">
      <h3>分题评分</h3>
      <div v-if="items.length">
        <div v-for="it in items" :key="String(it.index)" class="item-block">
          <b>Q{{ it.index }} · {{ it.category }} · {{ it.score }} 分</b>
          <p class="faint">{{ it.comment }}</p>
          <ul v-if="itemDeductions(it).length" class="ded-list">
            <li v-for="(d, di) in itemDeductions(it)" :key="di">
              <span class="ded-pts inline">-{{ d.points }}</span>
              {{ d.reason }}
            </li>
          </ul>
        </div>
      </div>
      <p v-else-if="!evaluation" class="faint">尚未生成评价</p>
      <p v-else class="faint">本次评价未返回分题评分</p>
    </div>

    <div v-if="report" class="cp-card section-card">
      <h3>题目与回答</h3>
      <div v-for="q in report.interview.questions" :key="q.id" class="qa-block">
        <b>Q{{ q.sort_order }} · {{ q.question_type }}</b>
        <p>{{ q.content }}</p>
        <pre class="ans">{{ q.answer_text || '（未作答）' }}</pre>
      </div>
    </div>
  </div>
</template>

<style scoped>
.report-page {
  min-width: 0;
}
.report-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.report-zero-hint {
  margin: -6px 0 12px;
}
.report-alert {
  margin-bottom: 14px;
}
.report-grid {
  margin-bottom: 14px;
}
.report-score {
  font-size: 28px;
  font-weight: 700;
  margin: 10px 0 4px;
}
.report-score-sub {
  font-size: 14px;
  font-weight: 500;
  opacity: 0.7;
}
.report-source {
  margin-top: 6px;
}
.report-suggest-title {
  margin-top: 14px;
}
.report-items {
  margin-bottom: 14px;
}
.qa-block {
  margin-bottom: 14px;
}
.ans {
  white-space: pre-wrap;
  background: var(--bg);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 10px;
  font-size: 12.5px;
}
.ded-row {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
}
.ded-row:last-child {
  border-bottom: none;
}
.ded-pts {
  flex-shrink: 0;
  min-width: 42px;
  text-align: center;
  font-weight: 700;
  color: #b91c1c;
  background: rgba(185, 28, 28, 0.08);
  border-radius: 6px;
  padding: 2px 6px;
  font-size: 12.5px;
}
.ded-pts.inline {
  display: inline-block;
  margin-right: 6px;
}
.item-block {
  margin-bottom: 14px;
}
.ded-list {
  margin: 6px 0 0;
  padding-left: 18px;
  font-size: 13px;
}
.behavior-q-list {
  margin-bottom: 8px;
}
.behavior-ded-list {
  margin-top: 8px;
}

@media (max-width: 768px) {
  .grid-2 {
    display: flex;
    flex-direction: column;
  }
}
</style>
