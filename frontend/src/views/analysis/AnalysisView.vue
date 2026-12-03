<script setup lang="ts">
import { computed, onActivated, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import ScoreRing from '@/components/ui/ScoreRing.vue'
import {
  aiStatusApi,
  analyzeResumeApi,
  listResumesApi,
  type AIAnalyzeStatus,
  type ResumeListItem,
} from '@/api/resume'
import { useTaskBadgeStore } from '@/stores/taskBadge'

defineOptions({ name: 'AnalysisView' })

interface AnalyzeReport {
  completeness_score?: number
  skill_feedback?: string[]
  work_feedback?: string[]
  project_feedback?: string[]
  expression_feedback?: string[]
  issues?: string[]
  suggestions?: string[]
  provider?: string
  model?: string
  disclaimer?: string
  source?: string
}

const route = useRoute()
const router = useRouter()
const taskBadge = useTaskBadgeStore()
const status = ref<AIAnalyzeStatus | null>(null)
const resumes = ref<ResumeListItem[]>([])
const selected = ref<number | undefined>(
  route.query.resumeId ? Number(route.query.resumeId) : undefined,
)
const loading = ref(false)
const analyzing = ref(false)
const analyzeError = ref('')
const report = ref<AnalyzeReport | null>(null)
const detailsOpen = ref(false)

const selectedResume = computed(() => resumes.value.find((r) => r.id === selected.value))

const score = computed(() => {
  if (!report.value || report.value.completeness_score == null) return null
  return Math.round(Number(report.value.completeness_score))
})

const rank = computed(() => {
  const s = score.value
  if (s == null) return ''
  if (s >= 85) return '结构较完整'
  if (s >= 70) return '基础可用'
  if (s >= 50) return '待补齐'
  return '完整度偏低'
})

const feedbackCounts = computed(() => ({
  skill: (report.value?.skill_feedback || []).length,
  work: (report.value?.work_feedback || []).length,
  project: (report.value?.project_feedback || []).length,
  expression: (report.value?.expression_feedback || []).length,
}))

const issues = computed(() => report.value?.issues || [])
const suggestions = computed(() => report.value?.suggestions || [])

const sourceLabel = computed(() => {
  const provider = report.value?.provider || ''
  const model = report.value?.model || ''
  if (!provider && !model) return ''
  if (provider === 'rule-engine') return '规则引擎分析'
  return `${provider} · ${model || '—'} 生成`
})

const completenessItems = computed(() => {
  const issueSet = new Set(report.value?.issues || [])
  const checks = [
    { label: '基本信息', note: '姓名 / 联系方式', key: '联系' },
    { label: '教育经历', note: '至少一段学历', key: '教育' },
    { label: '工作经历', note: '职责与成果描述', key: '工作' },
    { label: '项目经历', note: '技术栈与职责', key: '项目' },
    { label: '技能列表', note: '按岗位排序', key: '技能' },
    { label: '自我评价', note: '3–5 句匹配点', key: '评价' },
  ]
  return checks.map((c) => {
    const hitIssue = [...issueSet].some((i) => i.includes(c.key) || i.includes(c.label.slice(0, 2)))
    const ok =
      !hitIssue &&
      (c.key === '评价'
        ? (report.value?.expression_feedback || []).some((f) => f.includes('已有'))
        : c.key === '项目'
          ? (report.value?.project_feedback || []).length > 0
          : true)
    return {
      ...c,
      ok: report.value
        ? c.key === '项目'
          ? (report.value.project_feedback || []).length > 0 && !hitIssue
          : ok && !hitIssue
        : false,
      note: hitIssue
        ? [...issueSet].find((i) => i.includes(c.key) || i.includes(c.label.slice(0, 2))) || c.note
        : c.note,
    }
  })
})

function formatShort(iso?: string) {
  if (!iso) return '—'
  return iso.replace('T', ' ').slice(0, 16)
}

function onSelectChange(e: Event) {
  const v = (e.target as HTMLSelectElement).value
  selected.value = v ? Number(v) : undefined
  report.value = null
  analyzeError.value = ''
}

function goEdit() {
  if (!selected.value) {
    ElMessage.warning('请先选择一份简历')
    return
  }
  router.push(`/resumes/${selected.value}/edit`)
}

function goOptimizeIssue(item: string) {
  if (!selected.value) {
    ElMessage.warning('请先选择一份简历')
    return
  }
  router.push({
    path: '/optimize',
    query: { resumeId: String(selected.value), focus: item },
  })
}

function goOptimizeAll() {
  if (!selected.value) {
    ElMessage.warning('请先选择一份简历')
    return
  }
  const query: Record<string, string> = { resumeId: String(selected.value) }
  if (issues.value.length) {
    query.focus = issues.value.join('\n')
  }
  router.push({ path: '/optimize', query })
}

async function load() {
  loading.value = true
  try {
    const [s, list] = await Promise.allSettled([aiStatusApi(), listResumesApi()])
    if (s.status === 'fulfilled') status.value = s.value.data.data
    if (list.status === 'fulfilled') {
      resumes.value = Array.isArray(list.value.data.data) ? list.value.data.data : []
    }
  } finally {
    loading.value = false
  }
}

function isOnAnalysisPage() {
  return route.name === 'analysis'
}

async function tryAnalyze() {
  if (!selected.value) {
    ElMessage.warning('请先选择一份简历')
    return
  }
  analyzing.value = true
  analyzeError.value = ''
  report.value = null
  try {
    const { data } = await analyzeResumeApi(selected.value)
    report.value = data.data as AnalyzeReport
    if (isOnAnalysisPage()) {
      ElMessage.success(data.message || '分析完成')
    } else {
      taskBadge.markDone('analysis')
    }
  } catch (err: unknown) {
    const msg =
      (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
      status.value?.message ||
      '分析失败'
    analyzeError.value = typeof msg === 'string' ? msg : '分析失败'
    if (isOnAnalysisPage()) {
      ElMessage.error(analyzeError.value)
    }
  } finally {
    analyzing.value = false
  }
}

watch(
  () => route.query.resumeId,
  (v) => {
    if (v == null || v === '') return
    const id = Number(v)
    if (!Number.isFinite(id) || id === selected.value) return
    selected.value = id
    report.value = null
    analyzeError.value = ''
  },
)

onActivated(() => {
  taskBadge.clear('analysis')
})

onMounted(load)
</script>

<template>
  <div class="analysis-page" v-loading="loading">
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">AI RESUME REVIEW</span></div>
        <h1>AI 简历分析</h1>
        <p class="sub">
          只诊断不改写：给出结论、需要修正的问题与改进方向。要做实际改写并生成可应用的新版本，请用「AI 简历优化」。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn btn-outline" type="button" :disabled="analyzing || !selected" @click="tryAnalyze">
          {{ analyzing ? '分析中…' : '重新分析' }}
        </button>
        <button class="btn btn-primary" type="button" @click="goOptimizeAll">
          带着问题去优化 →
        </button>
      </div>
    </div>

    <div v-if="status?.message" class="banner banner-info analysis-banner">
      <div>
        <b>{{ status.message }}</b>
        <span v-if="status.disclaimer"> · {{ status.disclaimer }}</span>
      </div>
    </div>

    <div class="card analysis-select-card">
      <div class="card-head">
        <div>
          <h3>选择简历</h3>
          <div class="tiny faint">建议使用与目标岗位最接近的版本</div>
        </div>
        <button class="btn btn-sm btn-ghost" type="button" @click="router.push('/resumes')">简历中心 →</button>
      </div>
      <div class="card-body">
        <div v-if="loading && !resumes.length" class="empty analysis-loading-resumes">正在加载简历…</div>
        <div v-else-if="!resumes.length" class="empty">
          还没有简历，请先去简历中心创建或上传。
          <div class="row gap-8 wrap analysis-empty-actions">
            <button class="btn btn-outline btn-sm" type="button" @click="router.push('/resumes')">去简历中心</button>
          </div>
        </div>
        <div v-else class="analysis-select-row">
          <label class="tiny faint" for="resume-select">先选择一份简历</label>
          <select
            id="resume-select"
            class="input analysis-select"
            :value="selected ?? ''"
            @change="onSelectChange"
          >
            <option value="" disabled>请选择简历</option>
            <option v-for="r in resumes" :key="r.id" :value="r.id">
              {{ r.title || r.basic_name || '未命名简历' }} · {{ r.target_position || '未设岗位' }} · v{{ r.current_version }}
            </option>
          </select>
          <button class="btn btn-primary" type="button" :disabled="!selected || analyzing" @click="tryAnalyze">
            {{ analyzing ? '分析中…' : '发起分析' }}
          </button>
        </div>
        <div v-if="selectedResume" class="tiny faint analysis-select-meta">
          当前：{{ selectedResume.title }} · 更新于 {{ formatShort(selectedResume.updated_at) }}
        </div>
      </div>
    </div>

    <!-- 结论区 -->
    <div class="card analysis-conclusion">
      <div class="card-head">
        <div>
          <h3>分析结论</h3>
          <div class="tiny faint">只展示后端返回的完整度分与反馈条数</div>
        </div>
        <span v-if="report && !analyzing" class="badge badge-green">已分析</span>
      </div>

      <div v-if="analyzing" class="card-body analysis-skel">
        <div class="analysis-skel-ring" />
        <div class="grow">
          <div class="analysis-skel-line w-40" />
          <div class="analysis-skel-line w-70" />
          <div class="analysis-skel-line w-55" />
        </div>
      </div>

      <div v-else-if="analyzeError" class="card-body">
        <div class="analysis-skel muted">
          <div class="analysis-skel-ring soft" />
          <div class="grow">
            <div class="analysis-error">{{ analyzeError }}</div>
            <button class="btn btn-outline btn-sm analysis-retry" type="button" @click="tryAnalyze">重试</button>
          </div>
        </div>
      </div>

      <div v-else-if="!selected" class="card-body">
        <div class="empty">先选择一份简历，再发起分析。</div>
      </div>

      <div v-else-if="!report" class="card-body">
        <div class="empty">选择简历后点击「发起分析」，完整度结论将显示在这里。</div>
      </div>

      <div v-else class="card-body analysis-conclusion-body">
        <div class="analysis-score-wrap">
          <ScoreRing :value="score ?? 0" :size="140" label="完整度" color="#2456F6" light-track />
        </div>
        <div class="grow">
          <div class="row gap-8 wrap analysis-rank-row">
            <span v-if="rank" class="badge badge-blue">{{ rank }}</span>
            <span v-if="score != null" class="badge" :class="score >= 70 ? 'badge-green' : 'badge-amber'">
              完整度 {{ score }} / 100
            </span>
          </div>
          <div class="row gap-16 wrap analysis-counts">
            <div class="stat-mini"><b>{{ feedbackCounts.skill }}</b><span>技能反馈</span></div>
            <div class="stat-mini"><b>{{ feedbackCounts.work }}</b><span>工作经历</span></div>
            <div class="stat-mini"><b>{{ feedbackCounts.project }}</b><span>项目经历</span></div>
            <div class="stat-mini"><b>{{ feedbackCounts.expression }}</b><span>表达质量</span></div>
          </div>
          <div class="tiny faint analysis-meta">
            <span v-if="sourceLabel">{{ sourceLabel }}</span>
            <span v-if="report.disclaimer" class="analysis-disclaimer">{{ report.disclaimer }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 问题清单 -->
    <div class="grid g-2 analysis-lists">
      <div class="card">
        <div class="card-head">
          <h3>需要修正</h3>
          <span class="badge badge-amber">{{ analyzing || analyzeError ? '—' : issues.length }}</span>
        </div>
        <div class="card-body analysis-list-body">
          <div v-if="analyzing" class="empty">分析中…</div>
          <div v-else-if="analyzeError" class="empty">分析失败，暂无问题清单</div>
          <div v-else-if="!report" class="empty">分析完成后显示问题清单</div>
          <div v-else-if="!issues.length" class="empty">暂无需要修正的问题</div>
          <div v-for="(item, i) in issues" :key="'iss-' + i" class="list-row analysis-issue-row">
            <span class="mono faint analysis-idx">{{ String(i + 1).padStart(2, '0') }}</span>
            <div class="grow analysis-issue-text">{{ item }}</div>
            <button class="btn btn-ghost btn-sm" type="button" @click="goOptimizeIssue(item)">去优化</button>
            <button class="btn btn-sm btn-outline" type="button" @click="goEdit">去编辑简历</button>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <h3>改进方向（只读）</h3>
          <span class="badge badge-blue">{{ analyzing || analyzeError ? '—' : suggestions.length }}</span>
        </div>
        <div class="card-body analysis-list-body">
          <div v-if="analyzing" class="empty">分析中…</div>
          <div v-else-if="analyzeError" class="empty">分析失败，暂无建议清单</div>
          <div v-else-if="!report" class="empty">分析完成后显示建议清单</div>
          <div v-else-if="!suggestions.length" class="empty">暂无改进建议</div>
          <div v-for="(item, i) in suggestions" :key="'sug-' + i" class="list-row analysis-issue-row">
            <span class="mono faint analysis-idx">{{ String(i + 1).padStart(2, '0') }}</span>
            <div class="grow analysis-issue-text">{{ item }}</div>
            <button class="btn btn-sm btn-outline" type="button" @click="goEdit">去编辑简历</button>
          </div>
          <div class="tiny faint mt-8">以上为诊断结果，不直接修改简历内容；改写请到 AI 简历优化。</div>
        </div>
      </div>
    </div>

    <!-- 结构检查 -->
    <div v-if="report && !analyzing" class="card analysis-checks">
      <div class="card-head">
        <div>
          <h3>结构检查（按问题关键词推断）</h3>
          <div class="tiny faint">根据 issues 关键词与反馈条数推断，不是后端独立评分</div>
        </div>
        <b v-if="score != null" class="mono">{{ score }}%</b>
      </div>
      <div class="card-body">
        <div v-for="(item, idx) in completenessItems" :key="idx" class="analysis-check-row">
          <span class="analysis-check-icon" :class="item.ok ? 'ok' : 'warn'">
            <svg v-if="item.ok" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
              <circle cx="12" cy="12" r="9" /><path d="M8 12l3 3 5-6" />
            </svg>
            <svg v-else viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
              <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
            </svg>
          </span>
          <div class="grow">
            <div class="analysis-check-label" :class="{ 'is-warn': !item.ok }">{{ item.label }}</div>
            <div class="tiny faint">{{ item.note }}</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 底部折叠：反馈原文 -->
    <details v-if="report && !analyzing" class="card analysis-details" :open="detailsOpen" @toggle="detailsOpen = ($event.target as HTMLDetailsElement).open">
      <summary class="card-head analysis-details-sum">
        <div>
          <h3>反馈原文与评分口径</h3>
          <div class="tiny faint">默认收起 · 点击展开四类反馈与说明</div>
        </div>
        <span class="tiny faint">{{ detailsOpen ? '收起' : '展开' }}</span>
      </summary>
      <div class="card-body analysis-details-body">
        <div class="analysis-fb-block">
          <div class="eyebrow">技能反馈</div>
          <p v-for="(s, i) in report.skill_feedback || []" :key="'sf' + i" class="analysis-fb-line">{{ s }}</p>
          <p v-if="!(report.skill_feedback || []).length" class="tiny faint">暂无</p>
        </div>
        <div class="analysis-fb-block">
          <div class="eyebrow">工作经历反馈</div>
          <p v-for="(s, i) in report.work_feedback || []" :key="'wf' + i" class="analysis-fb-line">{{ s }}</p>
          <p v-if="!(report.work_feedback || []).length" class="tiny faint">暂无</p>
        </div>
        <div class="analysis-fb-block">
          <div class="eyebrow">项目经历反馈</div>
          <p v-for="(s, i) in report.project_feedback || []" :key="'pf' + i" class="analysis-fb-line">{{ s }}</p>
          <p v-if="!(report.project_feedback || []).length" class="tiny faint">暂无</p>
        </div>
        <div class="analysis-fb-block">
          <div class="eyebrow">表达质量反馈</div>
          <p v-for="(s, i) in report.expression_feedback || []" :key="'ef' + i" class="analysis-fb-line">{{ s }}</p>
          <p v-if="!(report.expression_feedback || []).length" class="tiny faint">暂无</p>
        </div>
        <div class="banner banner-info">
          <div>
            <div v-if="sourceLabel">来源：{{ sourceLabel }}</div>
            <div>评分口径说明：完整度分来自后端，反馈条数为统计项，本页不含其他推算分数。</div>
          </div>
        </div>
      </div>
    </details>
  </div>
</template>

<style scoped>
.analysis-page {
  min-height: 200px;
}
.analysis-banner {
  margin-bottom: 14px;
}
.analysis-select-card {
  margin-bottom: 16px;
}
.analysis-select-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}
.analysis-select-row label {
  flex: 0 0 100%;
}
.analysis-select {
  flex: 1;
  min-width: 220px;
  max-width: 480px;
}
.analysis-select-meta {
  margin-top: 10px;
}
.analysis-empty-actions {
  justify-content: center;
  margin-top: 10px;
}
.analysis-loading-resumes {
  color: var(--faint);
}
.analysis-conclusion {
  margin-bottom: 16px;
}
.analysis-conclusion-body {
  display: flex;
  gap: 24px;
  align-items: center;
  flex-wrap: wrap;
}
.analysis-score-wrap {
  width: 150px;
  flex: none;
}
.analysis-rank-row {
  margin-bottom: 10px;
}
.analysis-counts {
  margin-top: 4px;
}
.analysis-meta {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  line-height: 1.55;
}
.analysis-disclaimer {
  color: var(--muted);
}
.analysis-skel {
  display: flex;
  gap: 20px;
  align-items: center;
}
.analysis-skel.muted {
  opacity: 0.95;
}
.analysis-skel-ring {
  width: 120px;
  height: 120px;
  border-radius: 50%;
  background: var(--line-2);
  flex: none;
}
.analysis-skel-ring.soft {
  background: #f3f5f9;
}
.analysis-skel-line {
  height: 12px;
  border-radius: 4px;
  background: var(--line-2);
  margin-bottom: 10px;
}
.analysis-skel-line.w-40 {
  width: 40%;
}
.analysis-skel-line.w-70 {
  width: 70%;
}
.analysis-skel-line.w-55 {
  width: 55%;
}
.analysis-error {
  font-size: 13px;
  color: var(--red);
  margin-bottom: 8px;
}
.analysis-retry {
  margin-top: 4px;
}
.analysis-lists {
  align-items: start;
  margin-bottom: 16px;
}
.analysis-list-body {
  padding-top: 4px;
}
.analysis-issue-row {
  align-items: flex-start;
  gap: 12px;
  padding: 12px 0;
}
.analysis-idx {
  width: 22px;
  flex: none;
  padding-top: 2px;
}
.analysis-issue-text {
  font-size: 12.5px;
  line-height: 1.55;
  min-width: 0;
}
.analysis-checks {
  margin-bottom: 16px;
}
.analysis-check-row {
  display: flex;
  gap: 8px;
  padding: 8px 0;
  border-bottom: 1px solid var(--line-2);
  align-items: flex-start;
}
.analysis-check-row:last-child {
  border-bottom: 0;
}
.analysis-check-icon.ok {
  color: var(--green);
}
.analysis-check-icon.warn {
  color: var(--amber);
}
.analysis-check-label {
  font-size: 12.5px;
  font-weight: 500;
}
.analysis-check-label.is-warn {
  font-weight: 600;
}
.analysis-details {
  margin-bottom: 16px;
  overflow: hidden;
}
.analysis-details-sum {
  cursor: pointer;
  list-style: none;
}
.analysis-details-sum::-webkit-details-marker {
  display: none;
}
.analysis-details-body {
  display: flex;
  flex-direction: column;
  gap: 16px;
  border-top: 1px solid var(--line-2);
}
.analysis-fb-block .eyebrow {
  margin-bottom: 6px;
}
.analysis-fb-line {
  margin: 0 0 6px;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--ink-2);
}

@media (max-width: 768px) {
  .analysis-conclusion-body {
    flex-direction: column;
    align-items: flex-start;
  }
  .analysis-issue-row {
    flex-wrap: wrap;
  }
}
</style>
