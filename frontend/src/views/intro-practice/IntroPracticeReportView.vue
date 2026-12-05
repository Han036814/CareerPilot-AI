<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts'
import {
  analyzeIntroPracticeReportApi,
  getIntroPracticeApi,
  introPracticeScoreCompareApi,
  scoreIntroPracticeApi,
  type IntroPracticeItem,
  type IntroPracticeReport,
  type IntroPracticeScore,
  type IntroReportIssue,
  type IntroScoreCompare,
  type IntroScoreDeduction,
  type IntroScoreDimension,
} from '@/api/introPractice'
import { behaviorTypeLabel } from '@/utils/introBehaviorDetect'

const DIM_ORDER = ['content', 'structure', 'fluency', 'naturalness', 'camera', 'time'] as const
const DIM_LABELS: Record<string, string> = {
  content: '内容完整度',
  structure: '逻辑与结构',
  fluency: '语言流畅度',
  naturalness: '自然表达',
  camera: '镜头表现',
  time: '时间控制',
}

const TARGET_OPTIONS = [
  { label: '60 秒', value: 60_000 },
  { label: '90 秒（默认）', value: 90_000 },
  { label: '120 秒', value: 120_000 },
  { label: '180 秒', value: 180_000 },
]

const route = useRoute()
const router = useRouter()

const loading = ref(false)
const failed = ref(false)
const analyzing = ref(false)
const scoring = ref(false)
const item = ref<IntroPracticeItem | null>(null)
const compare = ref<IntroScoreCompare | null>(null)
const compareFailed = ref(false)
const playbackEl = ref<HTMLVideoElement | null>(null)
const localVideoHint = ref(false)
const radarRef = ref<HTMLDivElement | null>(null)
const trendRef = ref<HTMLDivElement | null>(null)
const targetDurationMs = ref(90_000)

let radarChart: echarts.ECharts | null = null
let trendChart: echarts.ECharts | null = null

const sessionId = computed(() => {
  const n = Number(route.params.id)
  return Number.isFinite(n) && n > 0 ? n : null
})

const report = computed<IntroPracticeReport | null>(() => item.value?.report || null)
const score = computed<IntroPracticeScore | null>(() => item.value?.score || null)

const validity = computed(() => {
  const v = score.value?.meta?.validity
  return v && typeof v === 'object' ? v : null
})

const recordingDurationMs = computed(() => {
  const meta = score.value?.meta
  if (meta && typeof meta.recording_duration_ms === 'number') return meta.recording_duration_ms
  return item.value?.duration_ms ?? null
})

const audioDurationMs = computed(() => {
  const meta = score.value?.meta
  if (meta && typeof meta.audio_duration_ms === 'number') return meta.audio_duration_ms
  const expr = item.value?.expression
  if (expr?.audio_duration_ms != null) return expr.audio_duration_ms
  if (expr?.duration_ms != null) return expr.duration_ms
  if (item.value?.asr?.duration_ms != null) return item.value.asr.duration_ms
  return null
})

const scoreHeadline = computed(() => {
  if (!score.value) return null
  const s = score.value
  if (s.score_mode === 'invalid') {
    return {
      label: '练习无效',
      value: '—',
      note: validity.value?.suggestion || '未通过有效性门禁，不生成正常百分制成绩',
    }
  }
  if (s.score_mode === 'insufficient') {
    return {
      label: '数据不足',
      value: Math.round(s.overall_score),
      note: validity.value?.suggestion
        || `仅供参考 · 覆盖 ${s.coverage?.assessable_dimensions ?? 0}/${s.coverage?.total_dimensions ?? 6}`,
    }
  }
  if (s.score_mode === 'full') {
    return { label: '百分制总分', value: Math.round(s.overall_score), note: '六维均可评估' }
  }
  return {
    label: '参考分（可评估维度折算）',
    value: Math.round(s.overall_score),
    note: `原始 ${s.raw_score ?? '—'}/${s.raw_max ?? '—'} · 覆盖 ${s.coverage?.assessable_dimensions ?? 0}/${s.coverage?.total_dimensions ?? 6}`,
  }
})

const scoreModeBadge = computed(() => {
  const mode = score.value?.score_mode
  if (mode === 'full') return { text: '完整百分制', cls: 'badge-green' }
  if (mode === 'pro_rata') return { text: '折算参考分', cls: 'badge-amber' }
  if (mode === 'invalid') return { text: '无效练习', cls: 'badge-amber' }
  if (mode === 'insufficient') return { text: '数据不足', cls: 'badge-amber' }
  return { text: mode || '已评分', cls: 'badge' }
})

function formatDate(iso: string) {
  return iso ? iso.replace('T', ' ').slice(0, 16) : '—'
}

function formatDuration(ms: number | null | undefined) {
  if (ms == null || ms < 0) return '—'
  const sec = Math.max(0, Math.floor(ms / 1000))
  const m = Math.floor(sec / 60)
  const s = sec % 60
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

function statusLabel(s: string) {
  if (s === 'ready') return '待开始'
  if (s === 'in_progress') return '进行中'
  if (s === 'completed') return '已录制'
  if (s === 'analyzing') return '分析中'
  if (s === 'transcribed') return '已转写·待综合报告'
  if (s === 'analyzed') return '综合报告完成'
  if (s === 'abandoned') return '已放弃'
  if (s === 'failed') return '分析失败'
  return s || '—'
}

function severityBadge(sev?: string) {
  if (sev === 'high') return 'badge-amber'
  if (sev === 'medium') return 'badge-violet'
  if (sev === 'low') return 'badge-blue'
  return 'badge'
}

function dimOf(key: string): IntroScoreDimension | null {
  return score.value?.dimensions?.[key] || null
}

function deltaText(v: number | null | undefined) {
  if (v == null || Number.isNaN(v)) return '—'
  if (v > 0) return `+${v}`
  return String(v)
}

function codeLabel(code: string) {
  return code.replace(/_/g, ' ')
}

function seekTo(ms: number | null | undefined) {
  if (ms == null || !Number.isFinite(ms)) {
    ElMessage.info('该条目没有可定位的时间戳')
    return
  }
  localVideoHint.value = true
  const el = playbackEl.value
  if (!el || !el.src) {
    ElMessage.info(`建议回到训练页查看 ${formatDuration(ms)} 附近的本地录像`)
    return
  }
  try {
    el.currentTime = Math.max(0, ms / 1000)
    void el.play()
  } catch {
    ElMessage.info(`请手动定位到 ${formatDuration(ms)}`)
  }
}

function disposeCharts() {
  radarChart?.dispose()
  trendChart?.dispose()
  radarChart = null
  trendChart = null
}

function renderCharts() {
  disposeCharts()
  const invalidScore = score.value?.score_mode === 'invalid'
  if (radarRef.value && score.value && !invalidScore) {
    const indicators = DIM_ORDER.map((k) => ({
      name: DIM_LABELS[k],
      max: dimOf(k)?.max_score ?? 20,
    }))
    const values = DIM_ORDER.map((k) => {
      const d = dimOf(k)
      if (!d || !d.assessable) return 0
      return d.score
    })
    radarChart = echarts.init(radarRef.value)
    radarChart.setOption({
      tooltip: {},
      radar: {
        indicator: indicators,
        radius: '62%',
      },
      series: [
        {
          type: 'radar',
          data: [{ value: values, name: '本次得分' }],
          areaStyle: { opacity: 0.15 },
        },
      ],
    })
  } else if (radarRef.value) {
    radarChart = echarts.init(radarRef.value)
    radarChart.setOption({
      graphic: {
        type: 'text',
        left: 'center',
        top: 'middle',
        style: {
          text: invalidScore ? '无效练习，不展示雷达图' : '暂无评分数据',
          fill: '#999',
        },
      },
    })
  }

  // Same rules_version only; never mix versions. Exclude invalid/insufficient.
  const hist = (compare.value?.history || [])
    .filter(
      (h) =>
        h.comparable !== false &&
        h.overall_score != null &&
        h.rules_version &&
        h.score_mode !== 'invalid' &&
        h.score_mode !== 'insufficient' &&
        h.validity_status !== 'invalid',
    )
    .slice()
    .reverse()
  if (trendRef.value) {
    trendChart = echarts.init(trendRef.value)
    if (!hist.length) {
      trendChart.setOption({
        graphic: {
          type: 'text',
          left: 'center',
          top: 'middle',
          style: { text: '暂无同规则版本历史成绩', fill: '#999' },
        },
      })
    } else {
      const cats = hist.map((h) => formatDate(h.created_at))
      const fullSeries = hist.map((h) => (h.score_mode === 'full' ? h.overall_score : null))
      const proSeries = hist.map((h) => (h.score_mode === 'pro_rata' ? h.overall_score : null))
      const hasFull = fullSeries.some((v) => v != null)
      const hasPro = proSeries.some((v) => v != null)
      trendChart.setOption({
        tooltip: {
          trigger: 'axis',
          formatter: (params: unknown) => {
            const list = Array.isArray(params) ? params : [params]
            const idx = (list[0] as { dataIndex?: number })?.dataIndex ?? 0
            const row = hist[idx]
            if (!row) return ''
            const modeLabel = row.score_mode === 'full' ? '完整评分' : '折算参考分'
            return [
              formatDate(row.created_at),
              `${modeLabel}：${row.overall_score ?? '—'}`,
              `rules_version：${row.rules_version || '—'}`,
              `raw：${row.raw_score ?? '—'}/${row.raw_max ?? '—'}`,
              `覆盖：${row.assessable_dimensions ?? '—'}/6`,
            ].join('<br/>')
          },
        },
        legend: {
          data: ['完整评分', '折算参考分'],
          bottom: 0,
        },
        grid: { left: 40, right: 16, top: 28, bottom: 40 },
        xAxis: { type: 'category', data: cats },
        yAxis: { type: 'value', min: 0, max: 100 },
        series: [
          {
            name: '完整评分',
            type: 'line',
            connectNulls: false,
            data: hasFull ? fullSeries : [],
            smooth: true,
          },
          {
            name: '折算参考分',
            type: 'line',
            connectNulls: false,
            data: hasPro ? proSeries : [],
            smooth: true,
            lineStyle: { type: 'dashed' },
          },
        ],
        graphic:
          !hasFull && !hasPro
            ? {
                type: 'text',
                left: 'center',
                top: 'middle',
                style: { text: '暂无历史成绩', fill: '#999' },
              }
            : undefined,
      })
    }
  }
}

function readStoredTarget(id: number) {
  try {
    const raw = localStorage.getItem(`intro_target_duration_${id}`)
    const n = raw ? Number(raw) : NaN
    if (Number.isFinite(n) && n >= 15_000) targetDurationMs.value = n
  } catch {
    /* ignore */
  }
  const metaTarget = item.value?.score?.meta?.target_duration_ms
  if (typeof metaTarget === 'number' && metaTarget >= 15_000) {
    targetDurationMs.value = metaTarget
  }
}

async function load() {
  if (sessionId.value == null) {
    failed.value = true
    item.value = null
    return
  }
  loading.value = true
  failed.value = false
  compareFailed.value = false
  try {
    const settled = await Promise.allSettled([
      getIntroPracticeApi(sessionId.value),
      introPracticeScoreCompareApi(sessionId.value),
    ])
    const res = settled[0]
    if (res.status === 'fulfilled') {
      item.value = res.value.data.data
      readStoredTarget(sessionId.value)
    } else {
      item.value = null
      failed.value = true
    }
    const cmp = settled[1]
    if (cmp.status === 'fulfilled') {
      compare.value = cmp.value.data.data
    } else {
      compare.value = null
      compareFailed.value = true
    }
  } finally {
    loading.value = false
    await nextTick()
    renderCharts()
  }
}

async function onAnalyze() {
  if (!item.value) return
  if (!item.value.transcript_text) {
    ElMessage.warning('请先完成 AI 语音分析（需要转写文本）')
    return
  }
  analyzing.value = true
  try {
    const { data } = await analyzeIntroPracticeReportApi(item.value.id)
    item.value = data.data
    ElMessage.success('综合报告已更新')
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '综合分析失败')
    await load()
  } finally {
    analyzing.value = false
  }
}

async function onScore() {
  if (!item.value) return
  if (!item.value.transcript_text) {
    ElMessage.warning('请先完成 AI 语音分析（需要转写文本）')
    return
  }
  scoring.value = true
  try {
    try {
      localStorage.setItem(`intro_target_duration_${item.value.id}`, String(targetDurationMs.value))
    } catch {
      /* ignore */
    }
    const { data } = await scoreIntroPracticeApi(item.value.id, {
      target_duration_ms: targetDurationMs.value,
    })
    item.value = data.data
    ElMessage.success(
      data.data.score?.score_mode === 'pro_rata'
        ? '参考分已更新（部分维度不可评估，已折算）'
        : '百分制评分已更新',
    )
    const cmp = await introPracticeScoreCompareApi(item.value.id)
    compare.value = cmp.data.data
    await nextTick()
    renderCharts()
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '评分失败')
    await load()
  } finally {
    scoring.value = false
  }
}

function issueBlock(issues: IntroReportIssue[] | undefined) {
  return Array.isArray(issues) ? issues : []
}

function onResize() {
  radarChart?.resize()
  trendChart?.resize()
}

watch(sessionId, () => {
  load()
})

onMounted(() => {
  load()
  window.addEventListener('resize', onResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  disposeCharts()
})
</script>

<template>
  <div class="intro-report-page">
    <div v-if="loading" class="tiny faint">加载中…</div>

    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">INTRO REPORT</span></div>
        <h1>自我介绍训练报告</h1>
        <p class="sub">
          综合 ASR、表达指标、视觉行为与百分制六维评分；有证据才扣分，不可评估维度不记零分。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn btn-outline" type="button" @click="router.push('/intro-practice')">
          返回列表
        </button>
        <button
          v-if="item"
          class="btn btn-outline"
          type="button"
          @click="router.push(`/intro-practice/${item.id}`)"
        >
          返回训练
        </button>
        <button
          class="btn btn-outline"
          type="button"
          :disabled="!item || analyzing || !item.transcript_text"
          @click="onAnalyze"
        >
          {{ analyzing ? '分析中…' : report ? '重新分析报告' : '生成综合报告' }}
        </button>
        <button
          class="btn btn-primary"
          type="button"
          :disabled="!item || scoring || !item.transcript_text"
          @click="onScore"
        >
          {{ scoring ? '评分中…' : score ? '重新评分' : '生成百分制评分' }}
        </button>
      </div>
    </div>

    <div v-if="failed" class="card">
      <div class="card-body">
        <div class="empty">训练报告加载失败，或不存在 / 无权访问</div>
      </div>
    </div>

    <template v-else-if="item">
      <div class="card">
        <div class="card-head">
          <div>
            <h3>{{ item.title || '自我介绍训练' }}</h3>
            <div class="tiny faint">{{ formatDate(item.created_at) }}</div>
          </div>
          <span class="badge">{{ statusLabel(item.status) }}</span>
        </div>
        <div class="card-body">
          <div class="def-list">
            <div class="def-row"><dt>目标岗位</dt><dd>{{ item.job_title || '自由练习' }}</dd></div>
            <div class="def-row"><dt>简历</dt><dd>{{ item.resume_title || '未选择' }}</dd></div>
            <div class="def-row">
              <dt>录制时长</dt>
              <dd>{{ formatDuration(recordingDurationMs) }}</dd>
            </div>
            <div class="def-row">
              <dt>有效音频时长</dt>
              <dd>
                <template v-if="audioDurationMs != null">{{ formatDuration(audioDurationMs) }}</template>
                <template v-else>未知</template>
              </dd>
            </div>
            <div class="def-row"><dt>语音转写</dt><dd>{{ item.transcript_text ? '已有' : '缺失' }}</dd></div>
            <div class="def-row"><dt>综合报告</dt><dd>{{ report ? '已生成' : '未生成' }}</dd></div>
            <div class="def-row">
              <dt>百分制评分</dt>
              <dd>
                <template v-if="!score">未生成</template>
                <template v-else-if="score.score_mode === 'invalid'">无效练习</template>
                <template v-else-if="score.score_mode === 'insufficient'">
                  {{ Math.round(score.overall_score) }}（数据不足）
                </template>
                <template v-else>{{ Math.round(score.overall_score) }}</template>
              </dd>
            </div>
            <div class="def-row">
              <dt>目标时长</dt>
              <dd>
                <select v-model.number="targetDurationMs" class="select intro-target-select">
                  <option v-for="opt in TARGET_OPTIONS" :key="opt.value" :value="opt.value">
                    {{ opt.label }}
                  </option>
                </select>
              </dd>
            </div>
          </div>
          <div v-if="item.transcript_text" class="intro-transcript mt-12">{{ item.transcript_text }}</div>
        </div>
      </div>

      <!-- P5 scoring -->
      <div class="card mt-16">
        <div class="card-head">
          <h3>百分制评分</h3>
          <span v-if="score" class="badge" :class="scoreModeBadge.cls">
            {{ scoreModeBadge.text }}
          </span>
        </div>
        <div class="card-body">
          <div v-if="!score" class="banner banner-info">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
              <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
            </svg>
            <div>
              <template v-if="!item.transcript_text">需要先完成语音转写才能评分。</template>
              <template v-else>
                点击「生成百分制评分」。先过有效性门禁；流畅度 / 镜头 / 时间由规则计算；内容 / 结构含缺失项证据；自然表达需正向依据。
              </template>
            </div>
          </div>
          <template v-else>
            <div
              v-if="score.score_mode === 'invalid' || score.score_mode === 'insufficient'"
              class="banner banner-info mb-12"
            >
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
              </svg>
              <div>
                <div>
                  <strong>{{ score.score_mode === 'invalid' ? '无效练习' : '数据不足' }}</strong>
                  <span class="tiny faint ml-8">规则版本 {{ score.rules_version || '—' }}</span>
                </div>
                <ul v-if="validity?.reasons?.length" class="intro-tips mt-6">
                  <li v-for="(r, i) in validity.reasons" :key="`vr-${i}`">{{ r }}</li>
                </ul>
                <div class="mt-6">
                  {{ validity?.suggestion || score.meta?.display?.suggestion || '请重新录制更完整的自我介绍后再评分。' }}
                </div>
              </div>
            </div>

            <div class="grid g-3 intro-score-kpi">
              <div class="kpi">
                <div class="kpi-label">{{ scoreHeadline?.label }}</div>
                <div class="kpi-value">{{ scoreHeadline?.value }}</div>
                <div class="tiny faint">{{ scoreHeadline?.note }}</div>
              </div>
              <div class="kpi">
                <div class="kpi-label">评分覆盖率</div>
                <div class="kpi-value">
                  <template v-if="score.score_mode === 'invalid'">—</template>
                  <template v-else>
                    {{ score.coverage?.assessable_dimensions ?? 0 }}/{{ score.coverage?.total_dimensions ?? 6 }}
                  </template>
                </div>
                <div class="tiny faint">规则版本 {{ score.rules_version || '—' }}</div>
              </div>
              <div class="kpi">
                <div class="kpi-label">较上次</div>
                <div class="kpi-value">
                  <template v-if="compare?.comparable">{{ deltaText(compare.score_delta) }}</template>
                  <template v-else>—</template>
                </div>
                <div class="tiny faint">
                  <template v-if="compareFailed">对比加载失败</template>
                  <template v-else-if="!compare?.comparable">{{ compare?.reason || '暂无历史对比' }}</template>
                  <template v-else>上次 {{ compare.previous_score ?? '—' }}</template>
                </div>
              </div>
            </div>

            <div class="def-list mt-12">
              <div class="def-row">
                <dt>时间控制所用时长</dt>
                <dd>
                  录制 {{ formatDuration(recordingDurationMs) }}
                  <span class="tiny faint ml-8">meta.recording_duration_ms</span>
                </dd>
              </div>
              <div class="def-row">
                <dt>流畅度所用时长</dt>
                <dd>
                  <template v-if="audioDurationMs != null">有效音频 {{ formatDuration(audioDurationMs) }}</template>
                  <template v-else>未知（历史数据未单独保存音频时长）</template>
                  <span class="tiny faint ml-8">meta.audio_duration_ms</span>
                </dd>
              </div>
            </div>

            <div class="grid g-2 mt-16 intro-chart-grid">
              <div>
                <div class="tiny faint mb-6">六维得分</div>
                <div ref="radarRef" class="intro-chart" />
              </div>
              <div>
                <div class="tiny faint mb-6">历史成绩趋势（同规则版本；不含无效/数据不足）</div>
                <div ref="trendRef" class="intro-chart" />
              </div>
            </div>

            <div v-if="compare?.comparable" class="mt-16">
              <div class="tiny faint mb-6">问题变化</div>
              <div class="row gap-6 wrap">
                <span class="badge badge-amber">重复 {{ (compare.repeated_codes || []).length }}</span>
                <span class="badge badge-green">已改善 {{ (compare.improved_codes || []).length }}</span>
                <span class="badge badge-violet">新出现 {{ (compare.new_codes || []).length }}</span>
              </div>
              <div class="grid g-3 mt-12">
                <div>
                  <div class="tiny faint mb-6">重复问题</div>
                  <ul v-if="compare.repeated_codes?.length" class="intro-tips">
                    <li v-for="c in compare.repeated_codes" :key="`r-${c}`">{{ codeLabel(c) }}</li>
                  </ul>
                  <div v-else class="empty">无</div>
                </div>
                <div>
                  <div class="tiny faint mb-6">已改善</div>
                  <ul v-if="compare.improved_codes?.length" class="intro-tips">
                    <li v-for="c in compare.improved_codes" :key="`i-${c}`">{{ codeLabel(c) }}</li>
                  </ul>
                  <div v-else class="empty">无</div>
                </div>
                <div>
                  <div class="tiny faint mb-6">新出现</div>
                  <ul v-if="compare.new_codes?.length" class="intro-tips">
                    <li v-for="c in compare.new_codes" :key="`n-${c}`">{{ codeLabel(c) }}</li>
                  </ul>
                  <div v-else class="empty">无</div>
                </div>
              </div>
              <div v-if="compare.reason" class="banner banner-info mt-12">
                <div>{{ compare.reason }}</div>
              </div>
            </div>
          </template>
        </div>
      </div>

      <div v-if="score && score.score_mode !== 'invalid'" class="card mt-16">
        <div class="card-head"><h3>分维度评分依据</h3></div>
        <div class="card-body">
          <div v-for="key in DIM_ORDER" :key="key" class="intro-dim-block mb-12">
            <div class="row-between">
              <div>
                <strong>{{ DIM_LABELS[key] }}</strong>
                <span class="tiny faint ml-8">
                  <template v-if="dimOf(key)?.assessable">
                    {{ dimOf(key)?.score }}/{{ dimOf(key)?.max_score }}
                    <template v-if="compare?.dimension_deltas?.[key] != null">
                      · 较上次 {{ deltaText(compare.dimension_deltas[key]) }}
                    </template>
                  </template>
                  <template v-else>不可评估</template>
                </span>
              </div>
              <span
                class="badge"
                :class="dimOf(key)?.assessable ? 'badge-green' : 'badge-amber'"
              >
                <template v-if="!dimOf(key)?.assessable">
                  {{ dimOf(key)?.unavailable_reason || '不可评估' }}
                </template>
                <template v-else-if="dimOf(key)?.evidence_sufficient === false">证据不足</template>
                <template v-else>可评估</template>
              </span>
            </div>
            <div v-if="dimOf(key)?.scoring_basis" class="tiny faint mt-6">
              依据：{{ dimOf(key)?.scoring_basis }}
            </div>
            <ul v-if="dimOf(key)?.positive_notes?.length" class="intro-tips mt-6">
              <li v-for="(n, i) in dimOf(key)?.positive_notes" :key="`${key}-pn-${i}`">{{ n }}</li>
            </ul>
            <template v-if="dimOf(key)?.assessable">
              <div
                v-for="(d, i) in (dimOf(key)?.deductions || []) as IntroScoreDeduction[]"
                :key="`${key}-${i}`"
                class="list-row intro-issue-row mt-6"
                @click="seekTo(d.start_ms)"
              >
                <div class="grow">
                  <div class="row-title">
                    −{{ d.points }} · {{ d.title }}
                    <span v-if="d.evidence_kind === 'absence'" class="badge badge-violet ml-8">缺失</span>
                  </div>
                  <div class="row-sub">{{ d.evidence || '—' }}</div>
                  <div v-if="d.checked_for" class="tiny faint mt-6">检查项：{{ d.checked_for }}</div>
                  <div v-if="d.suggestion" class="tiny faint mt-6">建议：{{ d.suggestion }}</div>
                </div>
                <div class="tiny faint">
                  <template v-if="d.start_ms != null">{{ formatDuration(d.start_ms) }}</template>
                  <template v-else>无时间戳</template>
                </div>
              </div>
              <div v-if="!(dimOf(key)?.deductions || []).length" class="empty mt-6">本维度无扣分项</div>
            </template>
            <div v-else class="empty mt-6">该维度未计入总分折算，不按零分惩罚</div>
          </div>
        </div>
      </div>

      <div v-if="!report" class="card mt-16">
        <div class="card-body">
          <div class="banner banner-info">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
              <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
            </svg>
            <div>
              <template v-if="!item.transcript_text">
                本次训练尚未完成 AI 语音分析，无法生成综合报告。
              </template>
              <template v-else>
                已有转写文本。可生成定性综合报告（与百分制评分相互独立）。
              </template>
            </div>
          </div>
        </div>
      </div>

      <template v-else>
        <div class="card mt-16">
          <div class="card-head"><h3>AI 综合评价</h3></div>
          <div class="card-body">
            <p class="intro-summary">{{ report.overall_summary || '—' }}</p>
          </div>
        </div>

        <div class="card mt-16">
          <div class="card-head"><h3>内容完整度（报告）</h3></div>
          <div class="card-body">
            <div v-if="report.content_analysis?.strengths?.length" class="mb-12">
              <div class="tiny faint mb-6">优点</div>
              <ul class="intro-tips">
                <li v-for="(s, i) in report.content_analysis.strengths" :key="`cs-${i}`">{{ s }}</li>
              </ul>
            </div>
            <div
              v-for="(p, i) in issueBlock(report.content_analysis?.problems)"
              :key="`cp-${i}`"
              class="list-row intro-issue-row"
              @click="seekTo(p.start_ms)"
            >
              <div class="grow">
                <div class="row-title">{{ p.title }}</div>
                <div class="row-sub">{{ p.description || p.evidence || '—' }}</div>
              </div>
              <span class="badge" :class="severityBadge(p.severity)">{{ p.severity || '—' }}</span>
            </div>
            <div v-if="report.content_analysis?.missing_points?.length" class="mt-12">
              <div class="tiny faint mb-6">缺失要点</div>
              <ul class="intro-tips">
                <li v-for="(s, i) in report.content_analysis.missing_points" :key="`cm-${i}`">{{ s }}</li>
              </ul>
            </div>
            <div v-if="report.content_analysis?.suggestions?.length" class="mt-12">
              <div class="tiny faint mb-6">建议</div>
              <ul class="intro-tips">
                <li v-for="(s, i) in report.content_analysis.suggestions" :key="`cg-${i}`">{{ s }}</li>
              </ul>
            </div>
          </div>
        </div>

        <div class="card mt-16">
          <div class="card-head"><h3>表达分析（报告）</h3></div>
          <div class="card-body">
            <p>{{ report.expression_analysis?.summary || '—' }}</p>
            <div
              v-if="report.expression_analysis?.metrics_ref"
              class="grid g-3 mt-12"
            >
              <div class="kpi">
                <div class="kpi-label">语速</div>
                <div class="kpi-value">
                  {{ (report.expression_analysis.metrics_ref as any).speech_rate_cpm ?? '—' }}
                </div>
                <div class="tiny faint">
                  （{{ (report.expression_analysis.metrics_ref as any).speech_rate_label || '—' }}，规则服务）
                </div>
              </div>
              <div class="kpi">
                <div class="kpi-label">停顿</div>
                <div class="kpi-value">
                  {{ (report.expression_analysis.metrics_ref as any).pause?.count ?? '—' }} 次 · 最长
                  {{ (report.expression_analysis.metrics_ref as any).pause?.max_ms ?? '—' }} ms
                </div>
              </div>
              <div class="kpi">
                <div class="kpi-label">口头禅</div>
                <div class="kpi-value">
                  {{ (report.expression_analysis.metrics_ref as any).fillers?.total ?? '—' }} 次 ·
                  {{ (report.expression_analysis.metrics_ref as any).fillers?.per_minute ?? '—' }}/分
                </div>
              </div>
            </div>
            <div
              v-for="(p, i) in issueBlock(report.expression_analysis?.problems)"
              :key="`ep-${i}`"
              class="list-row intro-issue-row mt-12"
              @click="seekTo(p.start_ms)"
            >
              <div class="grow">
                <div class="row-title">{{ p.title }}</div>
                <div class="row-sub">{{ p.description || p.evidence || '—' }}</div>
              </div>
              <span class="badge" :class="severityBadge(p.severity)">{{ p.severity || '—' }}</span>
            </div>
          </div>
        </div>

        <div class="card mt-16">
          <div class="card-head">
            <h3>镜头行为（报告）</h3>
            <span class="badge" :class="report.behavior_analysis?.available ? 'badge-green' : 'badge-amber'">
              {{ report.behavior_analysis?.available ? '可用' : '不可用' }}
            </span>
          </div>
          <div class="card-body">
            <div v-if="!report.behavior_analysis?.available" class="banner banner-info">
              <div>
                {{ report.behavior_analysis?.unavailable_reason || report.behavior_analysis?.summary || '视觉行为不可用' }}
              </div>
            </div>
            <template v-else>
              <p>{{ report.behavior_analysis?.summary || '—' }}</p>
              <div
                v-for="(ev, i) in report.behavior_analysis?.events || []"
                :key="`bev-${i}`"
                class="list-row intro-issue-row mt-6"
                @click="seekTo(ev.start_ms)"
              >
                <div class="grow">
                  <div class="row-title">{{ behaviorTypeLabel(ev.type) }}</div>
                  <div class="row-sub">
                    {{ formatDuration(ev.start_ms) }} – {{ formatDuration(ev.end_ms) }} ·
                    {{ ev.duration_ms }} ms
                  </div>
                </div>
                <span class="badge" :class="severityBadge(ev.severity)">{{ ev.severity }}</span>
              </div>
              <ul v-if="report.behavior_analysis?.suggestions?.length" class="intro-tips mt-12">
                <li v-for="(s, i) in report.behavior_analysis.suggestions" :key="`bs-${i}`">{{ s }}</li>
              </ul>
            </template>
          </div>
        </div>

        <div class="grid g-2 mt-16 intro-match-grid">
          <div class="card">
            <div class="card-head">
              <h3>简历对照</h3>
              <span class="badge" :class="report.resume_match?.available ? 'badge-green' : 'badge'">
                {{ report.resume_match?.available ? '可用' : '不可用' }}
              </span>
            </div>
            <div class="card-body">
              <div v-if="!report.resume_match?.available" class="empty">
                {{ report.resume_match?.unavailable_reason || '未选择简历' }}
              </div>
              <template v-else>
                <ul class="intro-tips">
                  <li v-for="(s, i) in report.resume_match?.strengths || []" :key="`rs-${i}`">{{ s }}</li>
                </ul>
                <ul class="intro-tips mt-12">
                  <li v-for="(s, i) in report.resume_match?.gaps || []" :key="`rg-${i}`">{{ s }}</li>
                </ul>
              </template>
            </div>
          </div>
          <div class="card">
            <div class="card-head">
              <h3>岗位对照</h3>
              <span class="badge" :class="report.job_match?.available ? 'badge-green' : 'badge'">
                {{ report.job_match?.available ? '可用' : '不可用' }}
              </span>
            </div>
            <div class="card-body">
              <div v-if="!report.job_match?.available" class="empty">
                {{ report.job_match?.unavailable_reason || '未选择目标岗位' }}
              </div>
              <template v-else>
                <ul class="intro-tips">
                  <li v-for="(s, i) in report.job_match?.strengths || []" :key="`js-${i}`">{{ s }}</li>
                </ul>
                <ul class="intro-tips mt-12">
                  <li v-for="(s, i) in report.job_match?.gaps || []" :key="`jg-${i}`">{{ s }}</li>
                </ul>
              </template>
            </div>
          </div>
        </div>

        <div class="card mt-16">
          <div class="card-head"><h3>行动计划</h3></div>
          <div class="card-body">
            <ul v-if="report.action_plan?.length" class="intro-tips">
              <li v-for="(s, i) in report.action_plan" :key="`ap-${i}`">{{ s }}</li>
            </ul>
            <div v-else class="empty">暂无</div>
          </div>
        </div>

        <div class="card mt-16">
          <div class="card-body">
            <div class="tiny faint">
              完整录像仅保存在浏览器本地；请在训练页打开录像后按时间点回看。
            </div>
            <video ref="playbackEl" class="intro-hidden-video" playsinline controls />
          </div>
        </div>
      </template>
    </template>
  </div>
</template>

<style scoped>
.intro-report-page {
  min-width: 0;
}
.intro-summary {
  margin: 0;
  line-height: 1.7;
  white-space: pre-wrap;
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
}
.intro-issue-row {
  cursor: pointer;
}
.intro-match-grid,
.intro-chart-grid {
  align-items: start;
}
.intro-hidden-video {
  display: none;
}
.intro-chart {
  width: 100%;
  height: 260px;
}
.intro-target-select {
  max-width: 180px;
}
.intro-dim-block {
  padding-bottom: 10px;
  border-bottom: 1px solid rgba(15, 23, 42, 0.06);
}
.intro-dim-block:last-child {
  border-bottom: 0;
}
.ml-8 {
  margin-left: 8px;
}
.mt-6 {
  margin-top: 6px;
}
.mt-12 {
  margin-top: 12px;
}
.mt-16 {
  margin-top: 16px;
}
.mb-6 {
  margin-bottom: 6px;
}
.mb-12 {
  margin-bottom: 12px;
}
@media (max-width: 1024px) {
  .intro-match-grid,
  .intro-chart-grid,
  .intro-score-kpi {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 768px) {
  .page-actions {
    flex-wrap: wrap;
  }
  .intro-chart {
    height: 220px;
  }
}
</style>
