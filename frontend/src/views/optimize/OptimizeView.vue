<script setup lang="ts">
import { computed, onActivated, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { listResumesApi, type ResumeListItem, type ResumeStructuredContent } from '@/api/resume'
import { listJobsApi, type JobItem } from '@/api/job'
import {
  applyOptimizationApi,
  createOptimizationApi,
  discardOptimizationApi,
  listOptimizationsApi,
  updateOptimizationApi,
  type OptimizationOut,
  type SectionSuggestion,
} from '@/api/optimization'
import { useMembershipStore } from '@/stores/membership'
import { useTaskBadgeStore } from '@/stores/taskBadge'

defineOptions({ name: 'OptimizeView' })

type Decision = 'adopt' | 'ignore' | 'pending'

const route = useRoute()
const router = useRouter()
const membership = useMembershipStore()
const taskBadge = useTaskBadgeStore()

const loading = ref(false)
const working = ref(false)
const genError = ref('')
const resumes = ref<ResumeListItem[]>([])
const jobs = ref<JobItem[]>([])
const resumeId = ref<number | undefined>(
  route.query.resumeId ? Number(route.query.resumeId) : undefined,
)
const jobId = ref<number | undefined>(route.query.jobId ? Number(route.query.jobId) : undefined)
const matchId = ref<number | undefined>(
  route.query.matchId ? Number(route.query.matchId) : undefined,
)
const focusCleared = ref(false)
const focus = computed(() => {
  if (focusCleared.value) return ''
  if (route.query.focus) return String(route.query.focus)
  return (current.value?.focus || '').trim()
})
const focusPreview = computed(() => {
  const t = focus.value.trim()
  if (!t) return ''
  return t.length > 80 ? `${t.slice(0, 80)}…` : t
})
const current = ref<OptimizationOut | null>(null)
const decisions = ref<Record<string, Decision>>({})
const appliedOk = ref(false)
const unmappedNote = ref('')

const totalSections = computed(() => current.value?.suggestions.length || 0)
const adoptedCount = computed(
  () => Object.values(decisions.value).filter((d) => d === 'adopt').length,
)
const selectedResume = computed(() => resumes.value.find((r) => r.id === resumeId.value))
const selectedJob = computed(() => jobs.value.find((j) => j.id === jobId.value))
const isDraft = computed(() => current.value?.status === 'draft')
const statusLabel = computed(() => {
  const s = current.value?.status
  if (s === 'draft') return '草案'
  if (s === 'applied') return '已应用'
  if (s === 'discarded') return '已放弃'
  return s || ''
})
const methodLabel = computed(() =>
  current.value?.method === 'llm-optimize-v1' ? '大模型润色' : '规则优化',
)
const quotaLeft = computed(() => membership.quotaLeft)
const canGenerate = computed(
  () => !!resumeId.value && !!jobId.value && quotaLeft.value > 0 && !working.value,
)
const missingHint = computed(() => {
  if (!resumes.value.length && !loading.value) return 'no-resume'
  if (!jobs.value.length && !loading.value) return 'no-job'
  if (!resumeId.value) return 'pick-resume'
  if (!jobId.value) return 'pick-job'
  if (quotaLeft.value <= 0) return 'no-quota'
  return ''
})

function splitSentences(text: string) {
  const raw = String(text || '')
  if (!raw.trim()) return [] as string[]
  return raw
    .split(/(?<=[。！？\n])/)
    .map((s) => s.trim())
    .filter(Boolean)
}

function normalizeSentence(s: string) {
  return s.replace(/\s+/g, '').trim()
}

function candidateParts(sec: SectionSuggestion) {
  const origSet = new Set(splitSentences(sec.original).map(normalizeSentence))
  const parts = splitSentences(sec.candidate)
  if (!parts.length) {
    return [{ text: sec.candidate || '（空）', changed: false }]
  }
  return parts.map((text) => ({
    text,
    changed: !origSet.has(normalizeSentence(text)),
  }))
}

function sectionLabel(section: string) {
  if (section === 'focus') return '本次聚焦'
  if (section === 'skills') return '专业技能'
  if (section === 'self_evaluation') return '自我评价'
  if (section.startsWith('work_')) return '工作经历'
  if (section.startsWith('project_')) return '项目经历'
  return section
}

function cardTitle(sec: SectionSuggestion) {
  if (sec.section !== 'focus') return sec.title
  const fromFocus = focus.value.trim()
  if (fromFocus) return fromFocus.length > 80 ? `${fromFocus.slice(0, 80)}…` : fromFocus
  const m = (sec.suggestion || '').match(/^本次聚焦问题：(.+?)(?:。|$)/)
  if (m?.[1]) {
    const t = m[1].trim()
    return t.length > 80 ? `${t.slice(0, 80)}…` : t
  }
  return sec.title !== '本次聚焦' ? sec.title : ''
}

function clearFocus() {
  focusCleared.value = true
  const next = { ...route.query } as Record<string, string | string[]>
  delete next.focus
  void router.replace({ path: route.path, query: next })
}

function decisionOf(section: string): Decision {
  return decisions.value[section] || 'pending'
}

function setDecision(section: string, d: Decision) {
  decisions.value = { ...decisions.value, [section]: d }
}

function adoptAll() {
  const next: Record<string, Decision> = {}
  for (const s of current.value?.suggestions || []) next[s.section] = 'adopt'
  decisions.value = next
}

function ignoreAll() {
  const next: Record<string, Decision> = {}
  for (const s of current.value?.suggestions || []) next[s.section] = 'ignore'
  decisions.value = next
}

function applyCandidate(
  content: ResumeStructuredContent,
  sec: SectionSuggestion,
): boolean {
  const key = sec.section
  const text = sec.candidate || ''
  if (key === 'focus') return true
  if (key === 'skills') {
    const names = text
      .split(/[,，、;；\n]+/)
      .map((s) => s.trim())
      .filter(Boolean)
    content.skills = names.map((name) => ({ name, level: '' }))
    return true
  }
  if (key === 'self_evaluation') {
    content.self_evaluation = text
    return true
  }
  const workMatch = /^work_(\d+)$/.exec(key)
  if (workMatch) {
    const idx = Number(workMatch[1])
    if (!content.work_experience[idx]) return false
    content.work_experience[idx].description = text
    return true
  }
  const projectMatch = /^project_(\d+)$/.exec(key)
  if (projectMatch) {
    const idx = Number(projectMatch[1])
    if (!content.projects[idx]) return false
    content.projects[idx].description = text
    return true
  }
  return false
}

function buildMergedContent(): { content: ResumeStructuredContent; unmapped: number } {
  const base = current.value!.original_content
  const content: ResumeStructuredContent = JSON.parse(JSON.stringify(base))
  let unmapped = 0
  for (const sec of current.value!.suggestions) {
    if (decisionOf(sec.section) !== 'adopt') continue
    if (!applyCandidate(content, sec)) unmapped += 1
  }
  return { content, unmapped }
}

async function loadOptions() {
  loading.value = true
  try {
    const [r, j] = await Promise.allSettled([
      listResumesApi(),
      listJobsApi({ page: 1, page_size: 50 }),
    ])
    if (r.status === 'fulfilled') {
      resumes.value = Array.isArray(r.value.data.data) ? r.value.data.data : []
    }
    if (j.status === 'fulfilled') {
      jobs.value = j.value.data.data.items || []
    }
  } finally {
    loading.value = false
  }
}

async function generate() {
  if (!resumeId.value) {
    ElMessage.warning('请先选择简历')
    return
  }
  if (!jobId.value) {
    ElMessage.warning('请先选择岗位')
    return
  }
  if (quotaLeft.value <= 0) {
    ElMessage.warning('AI 额度已用完')
    return
  }
  working.value = true
  genError.value = ''
  appliedOk.value = false
  unmappedNote.value = ''
  current.value = null
  decisions.value = {}
  try {
    const { data } = await createOptimizationApi(resumeId.value, {
      job_id: jobId.value,
      match_id: matchId.value || null,
      focus: focus.value.trim() || undefined,
    })
    current.value = data.data
    const next: Record<string, Decision> = {}
    for (const s of data.data.suggestions) next[s.section] = 'pending'
    decisions.value = next
    void membership.refresh()
    const isLlm = data.data.method === 'llm-optimize-v1'
    if (route.name === 'optimize') {
      ElMessage.success(isLlm ? '已生成优化草案' : '已生成规则化优化草案')
    } else {
      taskBadge.markDone('optimize')
    }
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    genError.value = typeof detail === 'string' ? detail : '生成失败'
    if (route.name === 'optimize') {
      ElMessage.error(genError.value)
    }
  } finally {
    working.value = false
  }
}

async function apply() {
  if (!current.value || !resumeId.value || !isDraft.value) return
  if (!adoptedCount.value) {
    ElMessage.warning('请先采纳至少一条建议')
    return
  }
  await ElMessageBox.confirm(
    `将把已采纳的 ${adoptedCount.value} 条建议写入简历并生成新版本。确认应用？`,
    '应用到简历',
    { type: 'warning', confirmButtonText: '应用', cancelButtonText: '取消' },
  )
  working.value = true
  unmappedNote.value = ''
  try {
    const { content, unmapped } = buildMergedContent()
    if (unmapped) {
      unmappedNote.value = `有 ${unmapped} 条未映射，已忽略`
    }
    const note =
      current.value.method === 'llm-optimize-v1'
        ? `采纳 ${adoptedCount.value} 条优化（含模型润色）`
        : `采纳 ${adoptedCount.value} 条优化`
    const updated = await updateOptimizationApi(resumeId.value, current.value.id, {
      optimized_content: content,
    })
    current.value = updated.data.data
    const applied = await applyOptimizationApi(resumeId.value, current.value.id, note)
    current.value = applied.data.data
    appliedOk.value = true
    void membership.refresh()
    ElMessage.success(
      `已生成新版本 v${applied.data.data.applied_version_number}${unmapped ? `（${unmappedNote.value}）` : ''}`,
    )
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '应用失败')
  } finally {
    working.value = false
  }
}

async function discard() {
  if (!current.value || !resumeId.value) return
  await ElMessageBox.confirm('放弃本次优化？未应用的草案将丢弃。', '放弃', {
    type: 'warning',
    confirmButtonText: '放弃',
    cancelButtonText: '取消',
  })
  working.value = true
  try {
    const { data } = await discardOptimizationApi(resumeId.value, current.value.id)
    current.value = data.data
    decisions.value = {}
    appliedOk.value = false
    ElMessage.success('已放弃')
  } finally {
    working.value = false
  }
}

async function loadLatestOptimization() {
  if (!resumeId.value) return
  try {
    const { data } = await listOptimizationsApi(resumeId.value)
    const items = Array.isArray(data.data) ? data.data : []
    const latest = items.find((x) => x.status !== 'discarded') || items[0]
    if (!latest) return
    current.value = latest
    if (!jobId.value) jobId.value = latest.job_id
    if (latest.match_id && !matchId.value) matchId.value = latest.match_id
    const next: Record<string, Decision> = {}
    for (const s of latest.suggestions) next[s.section] = 'pending'
    decisions.value = next
  } catch {
    // 历史记录加载失败不阻断页面
  }
}

function syncQueryFromRoute() {
  const q = route.query
  if (q.resumeId != null && q.resumeId !== '') {
    const id = Number(q.resumeId)
    if (Number.isFinite(id)) resumeId.value = id
  }
  if (q.jobId != null && q.jobId !== '') {
    const id = Number(q.jobId)
    if (Number.isFinite(id)) jobId.value = id
  }
  if (q.matchId != null && q.matchId !== '') {
    const id = Number(q.matchId)
    if (Number.isFinite(id)) matchId.value = id
  }
  if (q.focus != null && String(q.focus).trim()) {
    focusCleared.value = false
  }
}

watch(
  () => route.query,
  () => {
    syncQueryFromRoute()
  },
  { deep: true },
)

onActivated(() => {
  taskBadge.clear('optimize')
})

onMounted(async () => {
  syncQueryFromRoute()
  await Promise.all([loadOptions(), membership.ensure()])
  await loadLatestOptimization()
})
</script>

<template>
  <div class="optimize-page" v-loading="loading">
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">OPTIMISATION STUDIO</span></div>
        <h1>AI 简历优化</h1>
        <p class="sub">
          基于诊断结果改写简历，并生成可直接应用到简历的新版本。需要重新诊断请回到「AI 简历分析」。
        </p>
      </div>
      <div class="page-actions">
        <button
          class="btn btn-outline"
          type="button"
          :disabled="!resumeId"
          :title="resumeId ? '' : '先选择简历'"
          @click="router.push({ path: '/analysis', query: { resumeId: String(resumeId) } })"
        >
          查看诊断
        </button>
      </div>
    </div>

    <div class="banner banner-warn opt-banner">
      <div>
        <b>内容真实性保护：</b>
        优化建议仅基于你已有经历重写表达。{{ current?.disclaimer || '涉及新增技能或项目的建议会单独标注，系统不会自动写入。' }}
      </div>
    </div>

    <div v-if="focusPreview" class="banner banner-info opt-banner">
      <div class="grow">
        <b>本次重点优化：</b>{{ focusPreview }}
      </div>
      <button class="btn btn-ghost btn-sm" type="button" @click="clearFocus">清除焦点</button>
    </div>

    <!-- a. 准备区 -->
    <div class="card opt-prep">
      <div class="card-head">
        <div>
          <h3>准备</h3>
          <div class="tiny faint">选择简历与岗位后生成优化建议</div>
        </div>
        <span class="badge" :class="quotaLeft > 0 ? 'badge-blue' : 'badge-red'">
          剩余 AI 额度 {{ quotaLeft }}
        </span>
      </div>
      <div class="card-body">
        <div v-if="loading" class="empty">正在加载简历与岗位…</div>
        <div v-else-if="!resumes.length" class="empty">
          还没有简历，请先去简历中心创建或上传。
          <div class="row gap-8 wrap opt-empty-actions">
            <button class="btn btn-primary btn-sm" type="button" @click="router.push('/resumes')">去简历中心</button>
          </div>
        </div>
        <div v-else-if="!jobs.length" class="empty">
          还没有岗位，请先去岗位中心添加目标岗位。
          <div class="row gap-8 wrap opt-empty-actions">
            <button class="btn btn-primary btn-sm" type="button" @click="router.push('/jobs')">去岗位中心</button>
          </div>
        </div>
        <div v-else class="opt-prep-grid">
          <div class="field">
            <label>简历</label>
            <el-select v-model="resumeId" filterable clearable placeholder="搜索并选择简历" class="opt-select">
              <el-option
                v-for="r in resumes"
                :key="r.id"
                :label="`${r.title || r.basic_name || '未命名'} · v${r.current_version}`"
                :value="r.id"
              />
            </el-select>
          </div>
          <div class="field">
            <label>目标岗位</label>
            <el-select v-model="jobId" filterable clearable placeholder="搜索并选择岗位" class="opt-select">
              <el-option
                v-for="j in jobs"
                :key="j.id"
                :label="`${j.title} · ${j.company_name}`"
                :value="j.id"
              />
            </el-select>
          </div>
          <div class="opt-prep-actions">
            <button class="btn btn-primary" type="button" :disabled="!canGenerate" @click="generate">
              {{ working && !current ? '生成中…' : current ? '重新生成' : '生成优化建议' }}
            </button>
            <div v-if="missingHint === 'pick-resume'" class="tiny faint">
              请先选择简历
              <button class="btn btn-ghost btn-sm" type="button" @click="router.push('/resumes')">简历中心</button>
            </div>
            <div v-else-if="missingHint === 'pick-job'" class="tiny faint">
              请先选择岗位（无岗位无法生成）
              <button class="btn btn-ghost btn-sm" type="button" @click="router.push('/jobs')">岗位中心</button>
            </div>
            <div v-else-if="missingHint === 'no-quota'" class="tiny faint">
              AI 额度已用完，无法生成
              <button class="btn btn-ghost btn-sm" type="button" @click="router.push('/membership')">会员中心</button>
            </div>
            <div v-if="selectedResume && selectedJob" class="tiny faint">
              当前：{{ selectedResume.title }} × {{ selectedJob.title }}
            </div>
          </div>
        </div>

        <div v-if="genError" class="opt-gen-error">
          <span>{{ genError }}</span>
          <button class="btn btn-outline btn-sm" type="button" :disabled="working" @click="generate">重试</button>
        </div>
      </div>
    </div>

    <div v-if="working && !current" class="card card-pad opt-working">
      <div class="scan-ring" />
      <b>正在生成岗位定向优化建议…</b>
      <div class="tiny faint">仅重写表达，不新增未发生的经历</div>
    </div>

    <template v-if="current">
      <!-- b. 建议区 -->
      <div class="card opt-suggest-head">
        <div class="card-head">
          <div>
            <h3>优化建议</h3>
            <div class="tiny faint">已采纳 {{ adoptedCount }} / 共 {{ totalSections }}</div>
          </div>
          <div class="row gap-8 wrap">
            <button class="btn btn-sm btn-outline" type="button" :disabled="!isDraft" @click="adoptAll">全部采纳</button>
            <button class="btn btn-sm btn-ghost" type="button" :disabled="!isDraft" @click="ignoreAll">全部忽略</button>
          </div>
        </div>
      </div>

      <div v-if="!current.suggestions.length" class="card card-pad">
        <div class="empty">本次未发现可优化点</div>
      </div>

      <div v-else class="opt-cards">
        <div
          v-for="sec in current.suggestions"
          :key="sec.section"
          class="card opt-card"
          :class="{
            'is-adopt': decisionOf(sec.section) === 'adopt',
            'is-ignore': decisionOf(sec.section) === 'ignore',
          }"
        >
          <div class="opt-card-head">
            <div class="grow">
              <span class="badge badge-blue">{{ sectionLabel(sec.section) }}</span>
              <b v-if="cardTitle(sec)" class="opt-card-title">{{ cardTitle(sec) }}</b>
            </div>
            <span
              class="badge"
              :class="{
                'badge-green': decisionOf(sec.section) === 'adopt',
                'badge-amber': decisionOf(sec.section) === 'ignore',
              }"
            >
              {{
                decisionOf(sec.section) === 'adopt'
                  ? '已采纳'
                  : decisionOf(sec.section) === 'ignore'
                    ? '已忽略'
                    : '待决定'
              }}
            </span>
          </div>

          <div class="opt-compare">
            <div class="opt-pane origin">
              <div class="eyebrow">原文</div>
              <div class="opt-text">{{ sec.original || '（空）' }}</div>
            </div>
            <div class="opt-pane candidate">
              <div class="eyebrow">优化后</div>
              <div class="opt-text">
                <template v-if="sec.candidate">
                  <span
                    v-for="(p, i) in candidateParts(sec)"
                    :key="i"
                    :class="{ 'is-changed': p.changed }"
                  >{{ p.text }}</span>
                </template>
                <span v-else class="faint">（空）</span>
              </div>
            </div>
          </div>

          <p v-if="sec.suggestion" class="tiny muted opt-reason">{{ sec.suggestion }}</p>

          <details v-if="sec.rules_applied?.length" class="opt-fold">
            <summary class="tiny faint">应用规则（{{ sec.rules_applied.length }}）</summary>
            <div class="row gap-6 wrap opt-rules">
              <span v-for="r in sec.rules_applied" :key="r" class="kw hit">{{ r }}</span>
            </div>
          </details>

          <details v-if="sec.warnings?.length" class="opt-fold is-warn" open>
            <summary class="tiny">风险提示（{{ sec.warnings.length }}）</summary>
            <div v-for="(w, wi) in sec.warnings" :key="wi" class="opt-warn-line">{{ w }}</div>
          </details>

          <div class="opt-card-actions">
            <button
              class="btn btn-sm"
              :class="decisionOf(sec.section) === 'adopt' ? 'btn-soft' : 'btn-primary'"
              type="button"
              :disabled="!isDraft"
              @click="setDecision(sec.section, 'adopt')"
            >
              采纳
            </button>
            <button
              class="btn btn-sm"
              :class="decisionOf(sec.section) === 'ignore' ? 'btn-soft' : 'btn-outline'"
              type="button"
              :disabled="!isDraft"
              @click="setDecision(sec.section, 'ignore')"
            >
              忽略
            </button>
          </div>
        </div>
      </div>

      <!-- c. 应用区 -->
      <div class="opt-apply-bar">
        <div class="grow">
          <div class="tiny faint">
            状态 {{ statusLabel }} · 方法 {{ methodLabel }}
            <span v-if="current.applied_version_number"> · 已应用 v{{ current.applied_version_number }}</span>
          </div>
          <div v-if="unmappedNote" class="tiny opt-unmapped">{{ unmappedNote }}</div>
          <div v-if="appliedOk && resumeId" class="row gap-8 wrap">
            <span class="tiny">已写入新版本</span>
            <button class="btn btn-sm btn-outline" type="button" @click="router.push(`/resumes/${resumeId}/versions`)">
              去版本管理
            </button>
          </div>
        </div>
        <div class="row gap-8 wrap">
          <button class="btn btn-outline" type="button" :disabled="!isDraft || working" @click="discard">
            放弃本次优化
          </button>
          <button
            class="btn btn-primary"
            type="button"
            :disabled="!isDraft || working || !adoptedCount"
            @click="apply"
          >
            应用到简历（生成新版本）
          </button>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.optimize-page {
  min-height: 200px;
  padding-bottom: 88px;
}
.opt-banner {
  margin-bottom: 14px;
}
.opt-prep {
  margin-bottom: 16px;
}
.opt-prep-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 14px 18px;
  align-items: end;
}
.opt-select {
  width: 100%;
}
.opt-prep-actions {
  grid-column: 1 / -1;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}
.opt-empty-actions {
  justify-content: center;
  margin-top: 10px;
}
.opt-gen-error {
  margin-top: 12px;
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
  color: var(--red);
  font-size: 12.5px;
}
.opt-working {
  text-align: center;
  margin-bottom: 16px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}
.opt-suggest-head {
  margin-bottom: 12px;
}
.opt-cards {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 16px;
}
.opt-card {
  padding: 14px 16px;
}
.opt-card.is-adopt {
  border-color: #c9e9d8;
}
.opt-card.is-ignore {
  opacity: 0.72;
}
.opt-card-head {
  display: flex;
  gap: 10px;
  align-items: center;
  margin-bottom: 12px;
}
.opt-card-title {
  margin-left: 8px;
  font-size: 13px;
}
.opt-compare {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.opt-pane {
  border: 1px solid var(--line-2);
  border-radius: 10px;
  padding: 10px 12px;
  background: var(--surface-2);
  min-width: 0;
}
.opt-pane.candidate {
  background: #f7fbf9;
}
.opt-text {
  margin-top: 6px;
  font-size: 12.5px;
  line-height: 1.65;
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--ink-2);
}
.opt-text .is-changed {
  background: #dff7ea;
  border-radius: 3px;
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
}
.opt-reason {
  margin: 10px 0 0;
  line-height: 1.55;
}
.opt-fold {
  margin-top: 8px;
}
.opt-fold summary {
  cursor: pointer;
  user-select: none;
}
.opt-fold.is-warn summary {
  color: #95610b;
  font-weight: 550;
}
.opt-rules {
  margin-top: 6px;
}
.opt-warn-line {
  margin-top: 6px;
  font-size: 12px;
  line-height: 1.55;
  color: #a82a23;
  background: var(--red-wash);
  border: 1px solid #f8d6d2;
  border-radius: 8px;
  padding: 8px 10px;
}
.opt-card-actions {
  margin-top: 12px;
  display: flex;
  gap: 8px;
}
.opt-apply-bar {
  position: sticky;
  bottom: 12px;
  z-index: 20;
  display: flex;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
  padding: 12px 16px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 12px;
  box-shadow: var(--shadow-md);
}
.opt-unmapped {
  color: #95610b;
  margin-top: 2px;
}

@media (max-width: 1024px) {
  .opt-prep-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 768px) {
  .opt-compare {
    grid-template-columns: 1fr;
  }
  .optimize-page {
    padding-bottom: 120px;
  }
}
</style>
