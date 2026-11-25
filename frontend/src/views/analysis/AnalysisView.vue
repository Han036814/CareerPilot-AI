<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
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
const status = ref<AIAnalyzeStatus | null>(null)
const resumes = ref<ResumeListItem[]>([])
const selected = ref<number | undefined>(
  route.query.resumeId ? Number(route.query.resumeId) : undefined,
)
const loading = ref(false)
const analyzing = ref(false)
const report = ref<AnalyzeReport | null>(null)
const adopted = ref<Record<number, boolean>>({})

const selectedResume = computed(() => resumes.value.find((r) => r.id === selected.value))

const score = computed(() => Math.round(Number(report.value?.completeness_score ?? 0)))

const rank = computed(() => {
  const s = score.value
  if (s >= 85) return '结构较完整'
  if (s >= 70) return '基础可用'
  if (s >= 50) return '待补齐'
  return '完整度偏低'
})

const dims = computed(() => {
  if (!report.value) return []
  const r = report.value
  const scoreOf = (hasIssue: boolean, feedbackLen: number, base: number) => {
    let v = base
    if (hasIssue) v -= 25
    if (feedbackLen) v = Math.min(100, v + Math.min(15, feedbackLen * 5))
    return Math.max(10, Math.min(100, v))
  }
  const issues = r.issues || []
  return [
    {
      key: '完整度',
      value: score.value,
    },
    {
      key: '技能表达',
      value: scoreOf(issues.some((i) => i.includes('技能')), (r.skill_feedback || []).length, 55),
    },
    {
      key: '工作经历',
      value: scoreOf(issues.some((i) => i.includes('工作')), (r.work_feedback || []).length, 50),
    },
    {
      key: '项目经历',
      value: scoreOf(false, (r.project_feedback || []).length, 48),
    },
    {
      key: '表达质量',
      value: scoreOf(false, (r.expression_feedback || []).length, 52),
    },
  ]
})

const completenessItems = computed(() => {
  const issues = new Set(report.value?.issues || [])
  const checks = [
    { label: '基本信息', note: '姓名 / 联系方式', key: '联系' },
    { label: '教育经历', note: '至少一段学历', key: '教育' },
    { label: '工作经历', note: '职责与成果描述', key: '工作' },
    { label: '项目经历', note: '技术栈与职责', key: '项目' },
    { label: '技能列表', note: '按岗位排序', key: '技能' },
    { label: '自我评价', note: '3–5 句匹配点', key: '评价' },
  ]
  return checks.map((c) => {
    const hitIssue = [...issues].some((i) => i.includes(c.key) || i.includes(c.label.slice(0, 2)))
    const ok =
      !hitIssue &&
      (c.key === '评价'
        ? (report.value?.expression_feedback || []).some((f) => f.includes('已有'))
        : c.key === '项目'
          ? (report.value?.project_feedback || []).length > 0
          : true)
    return {
      ...c,
      ok: report.value ? (c.key === '项目' ? (report.value.project_feedback || []).length > 0 && !hitIssue : ok && !hitIssue) : false,
      note: hitIssue ? [...issues].find((i) => i.includes(c.key) || i.includes(c.label.slice(0, 2))) || c.note : c.note,
    }
  })
})

const strengths = computed(() => {
  const out: { title: string; body: string }[] = []
  for (const s of report.value?.skill_feedback || []) if (s.includes('共')) out.push({ title: '技能列表已填写', body: s })
  for (const s of report.value?.work_feedback || []) if (!s.includes('缺少')) out.push({ title: '工作经历有描述', body: s })
  for (const s of report.value?.project_feedback || []) out.push({ title: '项目经历', body: s })
  for (const s of report.value?.expression_feedback || []) if (s.includes('已有')) out.push({ title: '自我评价', body: s })
  return out.slice(0, 4)
})

const weaknesses = computed(() => {
  const out: { title: string; body: string }[] = []
  for (const i of report.value?.issues || []) out.push({ title: i, body: '请在简历编辑器中补齐对应模块。' })
  for (const s of report.value?.work_feedback || []) if (s.includes('缺少')) out.push({ title: '工作描述不足', body: s })
  for (const s of report.value?.expression_feedback || []) if (s.includes('建议')) out.push({ title: '表达可优化', body: s })
  return out.slice(0, 5)
})

const suggestionRows = computed(() =>
  (report.value?.suggestions || []).map((body, i) => ({
    id: i,
    tag: i === 0 ? '优先' : '建议',
    level: i === 0 ? 'high' : i < 2 ? 'mid' : 'low',
    title: body.length > 28 ? body.slice(0, 28) + '…' : body,
    body,
    impact: i === 0 ? '高影响' : '可执行',
  })),
)

function formatShort(iso?: string) {
  if (!iso) return '—'
  return iso.replace('T', ' ').slice(0, 16)
}

async function load() {
  loading.value = true
  try {
    const [s, list] = await Promise.all([aiStatusApi(), listResumesApi()])
    status.value = s.data.data
    resumes.value = list.data.data
    if (!selected.value && resumes.value.length) selected.value = resumes.value[0].id
  } finally {
    loading.value = false
  }
}

async function tryAnalyze() {
  if (!selected.value) {
    ElMessage.warning('请先选择一份简历')
    return
  }
  analyzing.value = true
  adopted.value = {}
  try {
    const { data } = await analyzeResumeApi(selected.value)
    report.value = data.data as AnalyzeReport
    ElMessage.success(data.message || '分析完成')
  } catch (err: unknown) {
    const msg =
      (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
      status.value?.message ||
      '分析失败'
    ElMessage.error(typeof msg === 'string' ? msg : '分析失败')
  } finally {
    analyzing.value = false
  }
}

function adoptSuggestion(id: number) {
  adopted.value[id] = true
  ElMessage.success('已加入优化清单，正在跳转简历优化')
  router.push({
    path: '/optimize',
    query: selected.value ? { resumeId: String(selected.value) } : {},
  })
}

onMounted(load)
</script>

<template>
  <div>
    <div v-if="loading" class="tiny faint" style="margin-bottom: 12px">加载中…</div>

    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">AI RESUME REVIEW</span></div>
        <h1>AI 简历分析</h1>
        <p class="sub">
          基于简历结构化内容给出完整度评分与可执行建议。当前默认使用规则引擎；结果会明确标注来源，不会伪称大模型输出。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn btn-outline" type="button" :disabled="analyzing || !selected" @click="tryAnalyze">
          重新分析
        </button>
        <button class="btn btn-primary" type="button" @click="router.push({ path: '/optimize', query: selected ? { resumeId: selected } : {} })">
          进入简历优化
        </button>
      </div>
    </div>

    <div class="banner banner-info" style="margin-bottom: 14px">
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
        <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
      </svg>
      <div>
        <b>{{ status?.message || '规则引擎可用' }}</b>
        · {{ status?.disclaimer || report?.disclaimer || '本结果由规则算法生成；会标注来源，不会伪称大模型输出。' }}
      </div>
    </div>

    <div class="card" style="margin-bottom: 16px">
      <div class="card-head">
        <div>
          <h3>选择简历</h3>
          <div class="tiny faint">建议使用与目标岗位最接近的版本</div>
        </div>
        <button class="btn btn-sm btn-ghost" type="button" @click="router.push('/resumes')">简历中心 →</button>
      </div>
      <div class="card-body">
        <div class="row gap-8 wrap" style="margin-bottom: 12px">
          <div
            v-for="r in resumes"
            :key="r.id"
            class="pick-card"
            :class="{ 'is-on': selected === r.id }"
            style="min-width: 200px; flex: 1"
            @click="selected = r.id"
          >
            <div class="list-icon blue" style="width: 34px; height: 34px">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                <path d="M7 3h7l5 5v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z" /><path d="M14 3v5h5" />
              </svg>
            </div>
            <div class="grow">
              <b>{{ r.title }}</b>
              <span>{{ r.target_position || '未设岗位' }} · v{{ r.current_version }}</span>
            </div>
          </div>
          <div v-if="!resumes.length" class="empty" style="width: 100%">还没有简历，请先去简历中心创建或上传。</div>
        </div>
        <div class="row-between" style="padding-top: 12px; border-top: 1px dashed var(--line-2)">
          <div class="tiny faint">分析基于结构化字段与规则评分，不是大模型打分。</div>
          <button class="btn btn-primary" type="button" :disabled="!selected || analyzing" @click="tryAnalyze">
            {{ analyzing ? '分析中…' : '发起规则分析' }}
          </button>
        </div>
      </div>
    </div>

    <div v-if="analyzing" class="card" style="padding: 70px 20px; text-align: center; margin-bottom: 16px">
      <div class="scan-ring" style="margin: 0 auto 18px" />
      <b style="font-size: 14px">正在分析简历结构…</b>
      <div class="tiny faint mt-8">完整度 → 技能 → 经历 → 表达建议</div>
      <div class="scan-line" style="width: 60%; margin: 18px auto 0" />
    </div>

    <template v-if="report && !analyzing">
      <div class="card" style="margin-bottom: 16px">
        <div class="card-head">
          <div class="row gap-10">
            <div class="list-icon blue" style="width: 34px; height: 34px">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                <path d="M7 3h7l5 5v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z" /><path d="M14 3v5h5" />
              </svg>
            </div>
            <div>
              <h3>{{ selectedResume?.title || '简历' }}</h3>
              <div class="tiny faint">
                {{ selectedResume?.target_position || '未设岗位' }} · 更新于
                {{ formatShort(selectedResume?.updated_at) }} · v{{ selectedResume?.current_version || 1 }}
              </div>
            </div>
          </div>
          <div class="row gap-8">
            <span class="badge badge-green">已分析</span>
            <span class="demo-note">{{ report.provider || 'rule-engine' }} · {{ report.model || 'resume-rule-v1' }}</span>
          </div>
        </div>
        <div class="card-body" style="display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr); gap: 26px">
          <div class="score-block">
            <div style="width: 150px; flex: none">
              <ScoreRing :value="score" :size="140" label="OVERALL" color="#2456F6" light-track />
            </div>
            <div class="grow">
              <div class="row gap-8" style="margin-bottom: 6px">
                <span class="badge badge-blue">{{ rank }}</span>
                <span class="badge" :class="score >= 70 ? 'badge-green' : 'badge-amber'">
                  {{ score >= 70 ? '可继续投递准备' : '建议先补齐' }}
                </span>
              </div>
              <p style="font-size: 12.5px; line-height: 1.7; color: var(--ink-2)">
                完整度 {{ score }} / 100。{{ report.disclaimer || '本结果由规则算法生成。' }}
              </p>
              <div class="row gap-16 mt-12" style="flex-wrap: wrap">
                <div class="stat-mini">
                  <b>{{ score }}%</b><span>完整度</span>
                </div>
                <div class="stat-mini">
                  <b>{{ (report.issues || []).length }}</b><span>待处理问题</span>
                </div>
                <div class="stat-mini">
                  <b>{{ (report.suggestions || []).length }}</b><span>优化建议</span>
                </div>
              </div>
            </div>
          </div>
          <div style="border-left: 1px solid var(--line-2); padding-left: 24px">
            <div class="eyebrow" style="margin-bottom: 9px">评分维度</div>
            <div v-for="d in dims" :key="d.key" style="margin-bottom: 10px">
              <div class="row-between tiny" style="margin-bottom: 4px">
                <span style="color: var(--ink-2)">{{ d.key }}</span>
                <b class="mono">{{ d.value }}</b>
              </div>
              <div class="bar bar-sm"><i :style="{ width: d.value + '%' }" /></div>
            </div>
            <div class="tiny faint" style="margin-top: 10px">维度分由规则字段推导，非模型打分。</div>
          </div>
        </div>
      </div>

      <div class="grid g-3" style="align-items: start">
        <div class="card">
          <div class="card-head">
            <h3>简历完整度</h3>
            <b class="mono" style="font-size: 13px">{{ score }}%</b>
          </div>
          <div class="card-body">
            <div class="bar bar-green"><i :style="{ width: score + '%' }" /></div>
            <div class="mt-16">
              <div
                v-for="(item, idx) in completenessItems"
                :key="idx"
                class="row gap-8"
                style="padding: 7px 0; border-bottom: 1px solid var(--line-2)"
              >
                <span :style="{ color: item.ok ? 'var(--green)' : 'var(--amber)', lineHeight: 0 }">
                  <svg v-if="item.ok" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                    <circle cx="12" cy="12" r="9" /><path d="M8 12l3 3 5-6" />
                  </svg>
                  <svg v-else viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                    <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
                  </svg>
                </span>
                <div class="grow">
                  <div :style="{ fontSize: '12.5px', fontWeight: item.ok ? 500 : 600 }">{{ item.label }}</div>
                  <div class="tiny faint" style="margin-top: 1px">{{ item.note }}</div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3>技能与反馈</h3>
            <span class="badge">规则</span>
          </div>
          <div class="card-body">
            <div class="tiny faint" style="margin-bottom: 7px">技能反馈</div>
            <div class="keyword-row" style="flex-direction: column; align-items: stretch; gap: 6px">
              <div v-for="(s, i) in report.skill_feedback || []" :key="'sk' + i" class="tiny" style="line-height: 1.6">{{ s }}</div>
              <span v-if="!(report.skill_feedback || []).length" class="faint">暂无技能反馈</span>
            </div>
            <div class="banner banner-info mt-16">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
              </svg>
              <div>只补写你真实接触过的关键词。缺失技能可以通过学习路线补齐，而不是写进简历。</div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3>来源说明</h3>
            <span class="badge badge-blue">{{ report.source || 'rule_generated' }}</span>
          </div>
          <div class="card-body">
            <div class="def-list">
              <div class="def-row"><dt>Provider</dt><dd class="mono">{{ report.provider || '—' }}</dd></div>
              <div class="def-row"><dt>Model</dt><dd class="mono">{{ report.model || '—' }}</dd></div>
              <div class="def-row"><dt>完整度</dt><dd><b class="mono">{{ score }}</b></dd></div>
            </div>
            <p class="tiny muted mt-12" style="line-height: 1.65">
              {{ report.disclaimer || status?.disclaimer }}
            </p>
          </div>
        </div>
      </div>

      <div class="grid g-2 mt-16" style="align-items: start">
        <div class="card">
          <div class="card-head">
            <h3>简历优势</h3>
            <span class="badge badge-green">{{ strengths.length }} 项</span>
          </div>
          <div class="card-body" style="display: flex; flex-direction: column; gap: 13px">
            <div v-if="!strengths.length" class="empty">暂无明显优势条目，先补齐基础模块。</div>
            <div v-for="(s, i) in strengths" :key="i" class="row gap-10" style="align-items: flex-start">
              <span class="list-icon green">
                <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M5 12l5 5L20 7" /></svg>
              </span>
              <div>
                <b style="font-size: 12.5px">{{ s.title }}</b>
                <p class="tiny muted" style="line-height: 1.65; margin-top: 3px">{{ s.body }}</p>
              </div>
            </div>
          </div>
        </div>
        <div class="card">
          <div class="card-head">
            <h3>需要补强</h3>
            <span class="badge badge-amber">{{ weaknesses.length }} 项</span>
          </div>
          <div class="card-body" style="display: flex; flex-direction: column; gap: 13px">
            <div v-if="!weaknesses.length" class="empty">暂无明显缺口。</div>
            <div v-for="(s, i) in weaknesses" :key="i" class="row gap-10" style="align-items: flex-start">
              <span class="list-icon amber">
                <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7">
                  <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
                </svg>
              </span>
              <div>
                <b style="font-size: 12.5px">{{ s.title }}</b>
                <p class="tiny muted" style="line-height: 1.65; margin-top: 3px">{{ s.body }}</p>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="card mt-16">
        <div class="card-head">
          <div>
            <h3>优化建议</h3>
            <div class="tiny faint">按规则引擎输出排序，采用后可前往优化工作台</div>
          </div>
          <span class="demo-note">规则生成 · 非大模型</span>
        </div>
        <div class="card-body" style="padding-top: 8px">
          <div v-if="!suggestionRows.length" class="empty">暂无建议</div>
          <div
            v-for="(s, i) in suggestionRows"
            :key="s.id"
            class="list-row"
            style="align-items: flex-start; gap: 14px; padding: 14px 0"
          >
            <span class="mono faint" style="width: 20px; flex: none; padding-top: 2px">{{ String(i + 1).padStart(2, '0') }}</span>
            <div class="grow" style="min-width: 0">
              <div class="row gap-8 wrap" style="margin-bottom: 4px">
                <span
                  class="badge"
                  :class="s.level === 'high' ? 'badge-red' : s.level === 'mid' ? 'badge-amber' : ''"
                >{{ s.tag }}</span>
                <b style="font-size: 12.5px">{{ s.title }}</b>
                <span class="badge badge-blue">{{ s.impact }}</span>
              </div>
              <p class="tiny muted" style="line-height: 1.65">{{ s.body }}</p>
            </div>
            <button
              class="btn btn-sm"
              :class="adopted[s.id] ? 'btn-soft' : 'btn-outline'"
              type="button"
              :disabled="adopted[s.id]"
              @click="adoptSuggestion(s.id)"
            >
              {{ adopted[s.id] ? '已采用' : '采用' }}
            </button>
          </div>
        </div>
        <div class="card-foot row-between">
          <span class="tiny faint">建议均基于你现有的经历，不会虚构内容。</span>
          <div class="row gap-8">
            <button class="btn btn-sm btn-outline" type="button" :disabled="analyzing" @click="tryAnalyze">重新分析</button>
            <button
              class="btn btn-sm btn-primary"
              type="button"
              @click="router.push({ path: '/optimize', query: selected ? { resumeId: selected } : {} })"
            >
              开始逐段优化
            </button>
          </div>
        </div>
      </div>
    </template>

    <div v-else-if="!analyzing && !loading" class="card card-pad" style="text-align: center">
      <div class="empty">选择简历并点击分析后，完整度评分与建议将显示在这里。</div>
    </div>
  </div>
</template>
