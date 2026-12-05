<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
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
const summaryExpanded = ref(false)
const qaActiveNames = ref<(string | number)[]>([])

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

const summaryNeedsClamp = computed(() => summaryText.value.trim().length > 120)

type BehaviorQMetric = {
  index: number
  status?: string
  look_down_ratio: number | null
  head_shake_count: number | null
  hand_ratio: number | null
  gesture_change_count: number | null
  frames: number | null
}

type FacialSummaryView = {
  available?: boolean
  question_count?: number
  sample_count_total?: number | null
  sample_ratio_mean?: number | null
  smile_mean?: number | null
  smile_range_mean?: number | null
  brow_activity_mean?: number | null
  brow_activity_range_mean?: number | null
  mouth_activity_mean?: number | null
  mouth_activity_range_mean?: number | null
}

const behaviorReport = computed(() => {
  const raw = evaluation.value?.behavior
  if (!raw || typeof raw !== 'object') return null
  return raw as {
    camera_on?: boolean
    has_behavior_metrics?: boolean
    has_facial_metrics?: boolean
    facial_summary?: FacialSummaryView | null
    questions?: unknown
  }
})

const behaviorEnabled = computed(
  () => !!behaviorReport.value && behaviorReport.value.camera_on === true,
)

function fmtFeature(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—'
  return Number(v).toFixed(3)
}

function fmtPctRatio(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—'
  return `${Math.round(Number(v) * 1000) / 10}%`
}

const facialSummary = computed<FacialSummaryView | null>(() => {
  const s = behaviorReport.value?.facial_summary
  if (s && typeof s === 'object') return s
  // Fallback: derive from question facial blocks when summary missing (legacy eval).
  const list = behaviorReport.value?.questions
  if (!Array.isArray(list)) return null
  const smiles: number[] = []
  const smileRanges: number[] = []
  const brows: number[] = []
  const browRanges: number[] = []
  const mouths: number[] = []
  const mouthRanges: number[] = []
  const ratios: number[] = []
  let samples = 0
  let qCount = 0
  for (const q of list) {
    if (!q || typeof q !== 'object') continue
    const facial = (q as Record<string, unknown>).facial
    if (!facial || typeof facial !== 'object') continue
    const f = facial as Record<string, unknown>
    if (f.available !== true) continue
    const sc = Number(f.sample_count)
    if (!Number.isFinite(sc) || sc <= 0) continue
    qCount += 1
    samples += sc
    if (f.smile_mean != null) smiles.push(Number(f.smile_mean))
    if (f.smile_range != null) smileRanges.push(Number(f.smile_range))
    if (f.brow_activity_mean != null) brows.push(Number(f.brow_activity_mean))
    if (f.brow_activity_range != null) browRanges.push(Number(f.brow_activity_range))
    if (f.mouth_activity_mean != null) mouths.push(Number(f.mouth_activity_mean))
    if (f.mouth_activity_range != null) mouthRanges.push(Number(f.mouth_activity_range))
    if (f.sample_ratio != null) ratios.push(Number(f.sample_ratio))
  }
  if (qCount === 0) return { available: false, question_count: 0 }
  const mean = (arr: number[]) =>
    arr.length ? Math.round((arr.reduce((a, b) => a + b, 0) / arr.length) * 1000) / 1000 : null
  return {
    available: true,
    question_count: qCount,
    sample_count_total: samples,
    sample_ratio_mean: mean(ratios),
    smile_mean: mean(smiles),
    smile_range_mean: mean(smileRanges),
    brow_activity_mean: mean(brows),
    brow_activity_range_mean: mean(browRanges),
    mouth_activity_mean: mean(mouths),
    mouth_activity_range_mean: mean(mouthRanges),
  }
})

const facialAvailable = computed(() => facialSummary.value?.available === true)

const behaviorQuestions = computed<BehaviorQMetric[]>(() => {
  const list = behaviorReport.value?.questions
  if (!Array.isArray(list)) return []
  return list
    .filter((q): q is Record<string, unknown> => !!q && typeof q === 'object')
    .map((q) => {
      const status = String(q.status || '')
      const framesRaw = q.frames
      const frames =
        framesRaw === null || framesRaw === undefined ? null : Number(framesRaw)
      const valid = status === 'ok' || (frames != null && frames > 0)
      return {
        index: Number(q.index || 0),
        status: status || undefined,
        look_down_ratio: valid ? Number(q.look_down_ratio ?? 0) : null,
        head_shake_count: valid ? Number(q.head_shake_count ?? 0) : null,
        hand_ratio: valid ? Number(q.hand_ratio ?? 0) : null,
        gesture_change_count: valid ? Number(q.gesture_change_count ?? 0) : null,
        frames: valid ? frames : null,
      }
    })
    .filter((q) => q.frames != null && q.frames > 0)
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

type ExpressionSummary = {
  has_voice_metrics?: boolean
  avg_speech_rate_cpm?: number | null
  speech_rate_label?: string | null
  pause_count_total?: number
  pause_avg_ms?: number | null
  pause_max_ms?: number | null
  filler_total?: number
  filler_per_minute?: number | null
  filler_ranking?: Array<{ word?: string; count?: number }>
  suggestions?: string[]
}

const expressionReport = computed(() => {
  const raw = evaluation.value?.expression
  if (!raw || typeof raw !== 'object') return null
  return raw as ExpressionSummary
})

const expressionEnabled = computed(() => !!expressionReport.value?.has_voice_metrics)

const expressionDeductions = computed<Deduction[]>(() => {
  const list = evaluation.value?.expression_deductions
  if (!Array.isArray(list)) return []
  return list
    .filter((d): d is Record<string, unknown> => !!d && typeof d === 'object')
    .map((d) => ({
      index: Number(d.index || 0),
      category: String(d.category || 'expression'),
      reason: String(d.reason || ''),
      points: Number(d.points || 0),
    }))
    .filter((d) => d.reason)
})

const expressionNote = computed(() => {
  const n = evaluation.value?.expression_note
  return typeof n === 'string' ? n : ''
})

const expressionSuggestions = computed(() => {
  const list = expressionReport.value?.suggestions
  return Array.isArray(list) ? list.map((s) => String(s)).filter(Boolean) : []
})

const fillerRanking = computed(() => {
  const list = expressionReport.value?.filler_ranking
  if (!Array.isArray(list)) return []
  return list
    .filter((x): x is Record<string, unknown> => !!x && typeof x === 'object')
    .map((x) => ({ word: String(x.word || ''), count: Number(x.count || 0) }))
    .filter((x) => x.word && x.count > 0)
})

/** Hero: content deductions exclude behavior/expression categories. */
const contentDeductionPoints = computed(() =>
  flatDeductions.value
    .filter((d) => {
      const c = String(d.category || '')
        .trim()
        .toLowerCase()
      return c !== 'behavior' && c !== 'expression' && c !== 'facial'
    })
    .reduce((sum, d) => sum + (Number(d.points) || 0), 0),
)

const behaviorDeductionPoints = computed(() =>
  behaviorDeductions.value.reduce((sum, d) => sum + (Number(d.points) || 0), 0),
)

const expressionDeductionPoints = computed(() =>
  expressionDeductions.value.reduce((sum, d) => sum + (Number(d.points) || 0), 0),
)

const overallScore = computed(() => {
  const n = Number(evaluation.value?.overall_score)
  return Number.isFinite(n) ? n : null
})

const levelLabel = computed(() => {
  const l = evaluation.value?.level
  return typeof l === 'string' ? l : ''
})

const levelTone = computed(() => {
  const score = overallScore.value
  if (score == null) return 'muted'
  if (score >= 80) return 'good'
  if (score >= 60) return 'mid'
  if (score >= 40) return 'warn'
  return 'bad'
})

function pct(ratio: number | null | undefined) {
  if (ratio == null || Number.isNaN(Number(ratio))) return '—'
  return Math.round(Number(ratio) * 100)
}

function ratioPercent(ratio: number | null | undefined) {
  if (ratio == null || Number.isNaN(Number(ratio))) return 0
  return Math.max(0, Math.min(100, Math.round(Number(ratio) * 100)))
}

function lookDownTone(ratio: number | null | undefined): 'ok' | 'warn' | 'danger' | 'muted' {
  if (ratio == null || Number.isNaN(Number(ratio))) return 'muted'
  const p = Number(ratio) * 100
  if (p > 60) return 'danger'
  if (p >= 30) return 'warn'
  return 'ok'
}

function handTone(ratio: number | null | undefined): 'ok' | 'warn' | 'danger' | 'muted' {
  if (ratio == null || Number.isNaN(Number(ratio))) return 'muted'
  const p = Number(ratio) * 100
  if (p < 20) return 'danger'
  if (p <= 50) return 'warn'
  return 'ok'
}

function msLabel(ms: number | null | undefined) {
  if (ms == null || Number.isNaN(Number(ms))) return '—'
  const n = Number(ms)
  if (n >= 1000) return `${(n / 1000).toFixed(1)} s`
  return `${Math.round(n)} ms`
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

function formatDeductionTotal(points: number) {
  if (!points) return { text: '0', negative: false }
  return { text: `-${points}`, negative: true }
}

function syncQaCollapseDefault() {
  const qs = report.value?.interview?.questions || []
  if (!qs.length) {
    qaActiveNames.value = []
    return
  }
  qaActiveNames.value = [qs[0].id]
}

async function load() {
  loading.value = true
  try {
    const { data } = await interviewReportApi(Number(route.params.id))
    report.value = data.data
    summaryExpanded.value = false
    syncQaCollapseDefault()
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

watch(
  () => Number(route.params.id),
  (id, prev) => {
    if (!Number.isFinite(id) || id <= 0 || id === prev) return
    void load()
  },
)

onMounted(load)
</script>

<template>
  <div class="report-page" v-loading="loading">
    <div class="page-hero report-page-hero">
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

    <!-- Hero: score + deduction mini cards -->
    <div v-if="report" class="report-hero">
      <div class="cp-card score-card">
        <div class="score-main">
          <div class="score-num" :class="'tone-' + levelTone">
            {{ overallScore != null ? overallScore : '—' }}
            <span class="score-den">/ 100</span>
          </div>
          <span v-if="levelLabel" class="level-badge" :class="'tone-' + levelTone">{{ levelLabel }}</span>
        </div>
        <div class="score-meta tiny">
          <span>已完成 {{ report.completed_questions }}</span>
          <span class="dot">·</span>
          <span>未完成 {{ report.unanswered_questions }}</span>
          <span class="dot">·</span>
          <span>评价状态：{{ evalStatusLabel(report.evaluation_status) }}</span>
        </div>
      </div>

      <div class="deduct-mini-grid">
        <div class="cp-card deduct-mini">
          <div class="deduct-label">题目扣分</div>
          <div
            class="deduct-value"
            :class="formatDeductionTotal(contentDeductionPoints).negative ? 'is-neg' : 'is-zero'"
          >
            {{ formatDeductionTotal(contentDeductionPoints).text }}
          </div>
        </div>
        <div class="cp-card deduct-mini">
          <div class="deduct-label">行为扣分</div>
          <div
            class="deduct-value"
            :class="formatDeductionTotal(behaviorDeductionPoints).negative ? 'is-neg' : 'is-zero'"
          >
            {{ formatDeductionTotal(behaviorDeductionPoints).text }}
          </div>
        </div>
        <div class="cp-card deduct-mini">
          <div class="deduct-label">表达扣分</div>
          <div
            class="deduct-value"
            :class="formatDeductionTotal(expressionDeductionPoints).negative ? 'is-neg' : 'is-zero'"
          >
            {{ formatDeductionTotal(expressionDeductionPoints).text }}
          </div>
        </div>
      </div>
    </div>

    <!-- AI summary -->
    <div v-if="report && evaluation && summaryText" class="cp-card section-card summary-card">
      <h3>AI 总结</h3>
      <p class="summary-text" :class="{ clamped: !summaryExpanded && summaryNeedsClamp }">
        {{ summaryText }}
      </p>
      <button
        v-if="summaryNeedsClamp"
        type="button"
        class="summary-toggle tiny"
        @click="summaryExpanded = !summaryExpanded"
      >
        {{ summaryExpanded ? '收起' : '展开' }}
      </button>
      <p v-if="sourceLine" class="faint report-source">{{ sourceLine }}</p>
    </div>

    <!-- Suggestions -->
    <div v-if="report && report.suggestions?.length" class="cp-card section-card suggest-card">
      <h3>改进建议</h3>
      <ol class="suggest-list">
        <li v-for="(s, i) in report.suggestions" :key="'sg-' + i">
          <span class="suggest-idx">{{ i + 1 }}</span>
          <span class="suggest-body">{{ s }}</span>
        </li>
      </ol>
    </div>

    <!-- Per-question scores -->
    <div v-if="report" class="cp-card section-card">
      <h3>分题评分</h3>
      <div v-if="items.length" class="item-grid">
        <div v-for="it in items" :key="String(it.index)" class="item-card">
          <div class="item-card-head">
            <span class="badge">Q{{ it.index }}</span>
            <span v-if="it.category" class="tiny faint item-cat">{{ it.category }}</span>
          </div>
          <div class="item-score">{{ it.score }}<span class="item-score-unit">分</span></div>
          <p class="item-comment faint">{{ it.comment }}</p>
          <ul v-if="itemDeductions(it).length" class="item-ded-list">
            <li v-for="(d, di) in itemDeductions(it)" :key="di">
              <span class="ded-pts inline">-{{ d.points }}</span>
              <span class="tiny">{{ d.reason }}</span>
            </li>
          </ul>
        </div>
      </div>
      <p v-else-if="!evaluation" class="faint">尚未生成评价</p>
      <p v-else class="faint">本次评价未返回分题评分</p>
    </div>

    <!-- Behavior -->
    <div v-if="report" class="cp-card section-card">
      <h3>线上面试行为</h3>
      <template v-if="behaviorEnabled">
        <div v-if="behaviorQuestions.length" class="behavior-q-list">
          <div v-for="q in behaviorQuestions" :key="q.index" class="behavior-q-block">
            <div class="behavior-q-title">
              <span class="badge">Q{{ q.index }}</span>
            </div>
            <div class="metric-row">
              <span class="metric-name tiny">低头率</span>
              <div class="metric-bar-wrap">
                <div
                  class="metric-bar"
                  :class="'tone-' + lookDownTone(q.look_down_ratio)"
                  :style="{ width: ratioPercent(q.look_down_ratio) + '%' }"
                />
              </div>
              <span class="metric-val tiny mono">{{ pct(q.look_down_ratio) }}%</span>
            </div>
            <div class="metric-row">
              <span class="metric-name tiny">手势率</span>
              <div class="metric-bar-wrap">
                <div
                  class="metric-bar"
                  :class="'tone-' + handTone(q.hand_ratio)"
                  :style="{ width: ratioPercent(q.hand_ratio) + '%' }"
                />
              </div>
              <span class="metric-val tiny mono">{{ pct(q.hand_ratio) }}%</span>
            </div>
            <div class="metric-count-row tiny">
              <span>晃头 {{ q.head_shake_count ?? '—' }} 次</span>
              <span
                v-if="q.head_shake_count === 0"
                class="count-warn"
              >无变化</span>
              <span class="sep">·</span>
              <span>手势变化 {{ q.gesture_change_count ?? '—' }} 次</span>
              <span
                v-if="q.gesture_change_count === 0"
                class="count-warn"
              >无变化</span>
            </div>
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

        <div class="tiny faint behavior-title facial-title">面部特征分析</div>
        <template v-if="facialAvailable && facialSummary">
          <div class="facial-metrics">
            <div class="metric-row">
              <span class="metric-name tiny">微笑</span>
              <div class="metric-bar-wrap">
                <div
                  class="metric-bar tone-ok"
                  :style="{ width: ratioPercent(facialSummary.smile_mean) + '%' }"
                />
              </div>
              <span class="metric-val tiny mono">{{ fmtFeature(facialSummary.smile_mean) }}</span>
            </div>
            <div class="metric-row">
              <span class="metric-name tiny">眉部</span>
              <div class="metric-bar-wrap">
                <div
                  class="metric-bar tone-ok"
                  :style="{ width: ratioPercent(facialSummary.brow_activity_mean) + '%' }"
                />
              </div>
              <span class="metric-val tiny mono">{{ fmtFeature(facialSummary.brow_activity_mean) }}</span>
            </div>
            <div class="metric-row">
              <span class="metric-name tiny">嘴部</span>
              <div class="metric-bar-wrap">
                <div
                  class="metric-bar tone-ok"
                  :style="{ width: ratioPercent(facialSummary.mouth_activity_mean) + '%' }"
                />
              </div>
              <span class="metric-val tiny mono">{{ fmtFeature(facialSummary.mouth_activity_mean) }}</span>
            </div>
            <div class="list-row facial-sample">
              <span class="badge">采样</span>
              <span class="tiny">
                有效数量 {{ facialSummary.sample_count_total ?? '—' }} · 有效比例
                {{ fmtPctRatio(facialSummary.sample_ratio_mean) }}
                <template v-if="facialSummary.question_count">
                  · 覆盖 {{ facialSummary.question_count }} 题
                </template>
                <template v-if="facialSummary.smile_range_mean != null">
                  · 微笑变化 {{ fmtFeature(facialSummary.smile_range_mean) }}
                </template>
              </span>
            </div>
          </div>
          <p class="tiny faint">
            面部特征数据通过浏览器本地摄像头采集，仅反映面部动作特征，不代表心理状态或情绪诊断。
          </p>
        </template>
        <p v-else class="faint tiny">本场无可用的面部特征采样（历史记录可能尚未采集 Blendshapes）。</p>
      </template>
      <p v-else class="faint">未开启摄像头，未进行行为评估</p>
    </div>

    <!-- Expression -->
    <div v-if="report" class="cp-card section-card">
      <h3>表达能力分析</h3>
      <template v-if="expressionEnabled && expressionReport">
        <div class="expr-kpi-row">
          <div class="expr-kpi">
            <div class="expr-kpi-num">
              {{
                expressionReport.avg_speech_rate_cpm != null
                  ? expressionReport.avg_speech_rate_cpm
                  : '—'
              }}
            </div>
            <div class="expr-kpi-label tiny">语速（字/分）</div>
            <div v-if="expressionReport.speech_rate_label" class="tiny faint">
              {{ expressionReport.speech_rate_label }} · 参考 120–180
            </div>
            <div v-else class="tiny faint">参考 120–180</div>
          </div>
          <div class="expr-kpi">
            <div class="expr-kpi-num">{{ expressionReport.pause_count_total ?? 0 }}</div>
            <div class="expr-kpi-label tiny">停顿次数</div>
            <div class="tiny faint">
              平均 {{ msLabel(expressionReport.pause_avg_ms) }} · 最长
              {{ msLabel(expressionReport.pause_max_ms) }}
            </div>
          </div>
          <div class="expr-kpi">
            <div class="expr-kpi-num">{{ expressionReport.filler_total ?? 0 }}</div>
            <div class="expr-kpi-label tiny">口头禅次数</div>
            <div class="tiny faint">
              <template v-if="expressionReport.filler_per_minute != null">
                约 {{ expressionReport.filler_per_minute }}/分
              </template>
              <template v-else>—</template>
            </div>
          </div>
        </div>
        <div v-if="fillerRanking.length" class="filler-rank">
          <div class="tiny faint behavior-title">常见口头禅排行</div>
          <div v-for="(f, i) in fillerRanking" :key="'fr-' + i" class="list-row">
            <span class="tiny">{{ i + 1 }}. {{ f.word }}</span>
            <span class="tiny faint">× {{ f.count }}</span>
          </div>
        </div>
        <div v-if="expressionSuggestions.length" class="expr-tips">
          <div class="tiny faint behavior-title">表达改进建议</div>
          <ul class="muted">
            <li v-for="(s, i) in expressionSuggestions" :key="'es-' + i">{{ s }}</li>
          </ul>
        </div>
        <div v-if="expressionDeductions.length" class="behavior-ded-list">
          <div v-for="(d, i) in expressionDeductions" :key="'ed-' + i" class="ded-row">
            <span class="ded-pts">-{{ d.points }}</span>
            <p>{{ d.reason }}</p>
          </div>
        </div>
        <p v-if="expressionNote" class="tiny faint">{{ expressionNote }}</p>
      </template>
      <p v-else class="faint">
        {{ expressionNote || '本场无语音表达数据（可能为键盘作答、识别未写入指标或旧面试记录）' }}
      </p>
    </div>

    <!-- Q&A collapse -->
    <div v-if="report" class="cp-card section-card">
      <h3>题目与回答</h3>
      <el-collapse v-model="qaActiveNames" class="qa-collapse">
        <el-collapse-item
          v-for="q in report.interview.questions"
          :key="q.id"
          :name="q.id"
          :title="`Q${q.sort_order} · ${q.question_type}`"
        >
          <p class="qa-q">{{ q.content }}</p>
          <pre class="ans">{{ q.answer_text || '（未作答）' }}</pre>
        </el-collapse-item>
      </el-collapse>
    </div>
  </div>
</template>

<style scoped>
.report-page {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.report-page-hero {
  margin-bottom: 0;
}
.report-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.report-zero-hint {
  margin: 0;
}
.report-alert {
  margin: 0;
}

.report-hero {
  display: grid;
  grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr);
  gap: 12px;
  align-items: stretch;
}
.score-card {
  padding: 18px 20px;
  border-radius: 12px;
}
.score-main {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.score-num {
  font-size: 42px;
  font-weight: 750;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}
.score-den {
  font-size: 16px;
  font-weight: 500;
  opacity: 0.55;
  margin-left: 2px;
}
.level-badge {
  display: inline-flex;
  align-items: center;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 12.5px;
  font-weight: 600;
  border: 1px solid transparent;
}
.tone-good {
  color: #047857;
}
.level-badge.tone-good {
  background: rgba(4, 120, 87, 0.08);
  border-color: rgba(4, 120, 87, 0.2);
}
.tone-mid {
  color: #1d4ed8;
}
.level-badge.tone-mid {
  background: rgba(29, 78, 216, 0.08);
  border-color: rgba(29, 78, 216, 0.2);
}
.tone-warn {
  color: #b45309;
}
.level-badge.tone-warn {
  background: rgba(180, 83, 9, 0.08);
  border-color: rgba(180, 83, 9, 0.22);
}
.tone-bad,
.tone-muted {
  color: #b91c1c;
}
.level-badge.tone-bad,
.level-badge.tone-muted {
  background: rgba(185, 28, 28, 0.08);
  border-color: rgba(185, 28, 28, 0.2);
}
.score-meta {
  margin-top: 12px;
  color: var(--muted, #64748b);
  display: flex;
  flex-wrap: wrap;
  gap: 4px 6px;
}
.score-meta .dot {
  opacity: 0.5;
}

.deduct-mini-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}
.deduct-mini {
  padding: 14px 12px;
  border-radius: 12px;
  text-align: center;
}
.deduct-label {
  font-size: 12px;
  color: var(--muted, #64748b);
  margin-bottom: 6px;
}
.deduct-value {
  font-size: 24px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.deduct-value.is-neg {
  color: #b91c1c;
}
.deduct-value.is-zero {
  color: #94a3b8;
}

.section-card {
  margin: 0;
  padding: 16px 18px;
  border-radius: 12px;
}
.section-card h3 {
  margin-top: 0;
}

.summary-card .summary-text {
  margin: 0;
  line-height: 1.65;
  font-size: 14px;
  white-space: pre-wrap;
}
.summary-text.clamped {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 4;
  overflow: hidden;
}
.summary-toggle {
  margin-top: 8px;
  border: 0;
  background: transparent;
  color: var(--blue, #2563eb);
  cursor: pointer;
  padding: 0;
  font-weight: 600;
}
.report-source {
  margin-top: 10px;
  margin-bottom: 0;
}

.suggest-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 12px;
}
.suggest-list li {
  display: flex;
  gap: 10px;
  align-items: flex-start;
}
.suggest-idx {
  flex: none;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: rgba(37, 99, 235, 0.1);
  color: var(--blue, #2563eb);
  font-size: 12px;
  font-weight: 700;
  display: grid;
  place-items: center;
  margin-top: 1px;
}
.suggest-body {
  flex: 1;
  min-width: 0;
  line-height: 1.55;
  font-size: 14px;
}

.item-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 12px;
}
.item-card {
  border: 1px solid var(--line, #dce4f2);
  border-radius: 10px;
  padding: 12px 14px;
  min-width: 0;
  background: #fff;
}
.item-card-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}
.item-cat {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.item-score {
  font-size: 28px;
  font-weight: 700;
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
}
.item-score-unit {
  font-size: 13px;
  font-weight: 500;
  opacity: 0.55;
  margin-left: 2px;
}
.item-comment {
  margin: 8px 0 0;
  font-size: 13px;
  line-height: 1.5;
}
.item-ded-list {
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
  display: grid;
  gap: 6px;
}
.item-ded-list li {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}

.behavior-q-list {
  display: grid;
  gap: 12px;
  margin-bottom: 8px;
}
.behavior-q-block {
  border: 1px solid var(--line-2, #e5ebf5);
  border-radius: 10px;
  padding: 10px 12px;
}
.behavior-q-title {
  margin-bottom: 8px;
}
.metric-row {
  display: grid;
  grid-template-columns: 52px minmax(0, 1fr) 48px;
  gap: 8px;
  align-items: center;
  margin-bottom: 6px;
}
.metric-name {
  color: var(--muted, #64748b);
}
.metric-bar-wrap {
  height: 6px;
  border-radius: 999px;
  background: #eef2f7;
  overflow: hidden;
  min-width: 0;
}
.metric-bar {
  height: 100%;
  border-radius: inherit;
  background: #94a3b8;
  max-width: 100%;
}
.metric-bar.tone-ok {
  background: #10b981;
}
.metric-bar.tone-warn {
  background: #f59e0b;
}
.metric-bar.tone-danger {
  background: #ef4444;
}
.metric-bar.tone-muted {
  background: #cbd5e1;
}
.metric-val {
  text-align: right;
  font-variant-numeric: tabular-nums;
  color: var(--muted, #64748b);
}
.metric-count-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  margin-top: 4px;
  color: var(--muted, #64748b);
}
.metric-count-row .sep {
  opacity: 0.45;
}
.count-warn {
  color: #b91c1c;
  font-weight: 600;
}

.behavior-ded-list {
  margin-top: 8px;
}
.behavior-title {
  margin-bottom: 6px;
  font-weight: 600;
}
.facial-title {
  margin-top: 14px;
}
.facial-metrics {
  display: grid;
  gap: 4px;
  margin-bottom: 8px;
}
.facial-sample {
  margin-top: 6px;
}

.expr-kpi-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 12px;
}
.expr-kpi {
  flex: 1 1 140px;
  min-width: 120px;
  border: 1px solid var(--line-2, #e5ebf5);
  border-radius: 10px;
  padding: 12px;
  background: #fafbfd;
}
.expr-kpi-num {
  font-size: 26px;
  font-weight: 700;
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
}
.expr-kpi-label {
  margin-top: 4px;
  font-weight: 600;
  color: var(--text, #0f172a);
}
.filler-rank,
.expr-tips {
  margin-top: 10px;
}

.qa-collapse {
  border: none;
}
.qa-collapse :deep(.el-collapse-item__header) {
  font-weight: 600;
  height: auto;
  min-height: 44px;
  line-height: 1.4;
  padding: 8px 0;
}
.qa-collapse :deep(.el-collapse-item__wrap) {
  border-bottom: none;
}
.qa-collapse :deep(.el-collapse-item__content) {
  padding-bottom: 12px;
}
.qa-q {
  margin: 0 0 8px;
  line-height: 1.6;
  font-size: 14px;
}
.ans {
  white-space: pre-wrap;
  background: var(--bg, #f5f7fb);
  border: 1px solid var(--line, #dce4f2);
  border-radius: 8px;
  padding: 10px;
  font-size: 12.5px;
  margin: 0;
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
.ded-row p {
  margin: 0;
  line-height: 1.45;
  font-size: 13px;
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
  margin-right: 0;
}
.mono {
  font-variant-numeric: tabular-nums;
}

@media (max-width: 900px) {
  .report-hero {
    grid-template-columns: 1fr;
  }
  .deduct-mini-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 768px) {
  .deduct-mini-grid {
    grid-template-columns: 1fr;
  }
  .metric-row {
    grid-template-columns: 48px minmax(0, 1fr) 44px;
  }
  .score-num {
    font-size: 36px;
  }
  .item-grid {
    grid-template-columns: 1fr;
  }
}
</style>
