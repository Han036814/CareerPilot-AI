<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { listResumesApi, type ResumeListItem, type ResumeStructuredContent } from '@/api/resume'
import { listJobsApi, type JobItem } from '@/api/job'
import {
  applyOptimizationApi,
  createOptimizationApi,
  discardOptimizationApi,
  updateOptimizationApi,
  type OptimizationOut,
  type SectionSuggestion,
} from '@/api/optimization'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const working = ref(false)
const resumes = ref<ResumeListItem[]>([])
const jobs = ref<JobItem[]>([])
const resumeId = ref<number | undefined>(
  route.query.resumeId ? Number(route.query.resumeId) : undefined,
)
const jobId = ref<number | undefined>(route.query.jobId ? Number(route.query.jobId) : undefined)
const matchId = ref<number | undefined>(
  route.query.matchId ? Number(route.query.matchId) : undefined,
)
const current = ref<OptimizationOut | null>(null)
const adopted = ref<Record<string, boolean>>({})
const editSelfEval = ref('')
const editSkills = ref('')

const totalSections = computed(() => current.value?.suggestions.length || 0)
const doneCount = computed(() => Object.keys(adopted.value).filter((k) => adopted.value[k]).length)
const progressPct = computed(() =>
  totalSections.value ? Math.round((doneCount.value / totalSections.value) * 100) : 0,
)
const selectedResume = computed(() => resumes.value.find((r) => r.id === resumeId.value))
const isDraft = computed(() => current.value?.status === 'draft')

async function loadOptions() {
  loading.value = true
  try {
    const [r, j] = await Promise.all([listResumesApi(), listJobsApi({ page: 1, page_size: 50 })])
    resumes.value = r.data.data
    jobs.value = j.data.data.items
    if (!resumeId.value && resumes.value.length) resumeId.value = resumes.value[0].id
    if (!jobId.value && jobs.value.length) jobId.value = jobs.value[0].id
  } finally {
    loading.value = false
  }
}

function syncEditors(opt: OptimizationOut) {
  editSelfEval.value = opt.optimized_content.self_evaluation || ''
  editSkills.value = opt.optimized_content.skills.map((s) => s.name).join('、')
  adopted.value = {}
}

async function generate() {
  if (!resumeId.value || !jobId.value) {
    ElMessage.warning('请选择简历和岗位')
    return
  }
  working.value = true
  try {
    const { data } = await createOptimizationApi(resumeId.value, {
      job_id: jobId.value,
      match_id: matchId.value || null,
    })
    current.value = data.data
    syncEditors(data.data)
    ElMessage.success('已生成规则化优化草案')
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '生成失败')
  } finally {
    working.value = false
  }
}

function toggleAdopt(sec: SectionSuggestion) {
  adopted.value[sec.section] = !adopted.value[sec.section]
  ElMessage.success(adopted.value[sec.section] ? `已采用「${sec.title}」` : `已撤销「${sec.title}」`)
}

async function saveDraft() {
  if (!current.value || !resumeId.value) return
  const content: ResumeStructuredContent = JSON.parse(
    JSON.stringify(current.value.optimized_content),
  )
  content.self_evaluation = editSelfEval.value
  const names = editSkills.value
    .split(/[,，、;；\n]+/)
    .map((s) => s.trim())
    .filter(Boolean)
  content.skills = names.map((name) => ({ name, level: '' }))
  working.value = true
  try {
    const { data } = await updateOptimizationApi(resumeId.value, current.value.id, {
      optimized_content: content,
    })
    current.value = data.data
    syncEditors(data.data)
    ElMessage.success('草案已保存')
  } finally {
    working.value = false
  }
}

async function apply() {
  if (!current.value || !resumeId.value) return
  if (!doneCount.value) {
    ElMessage.warning('请先确认至少一段优化')
    return
  }
  await saveDraft()
  await ElMessageBox.confirm(
    '将创建新的简历版本（不会覆盖历史版本）。确认应用？',
    '应用优化',
    { type: 'warning' },
  )
  working.value = true
  try {
    const { data } = await applyOptimizationApi(resumeId.value, current.value.id)
    current.value = data.data
    ElMessage.success(`已生成新版本 v${data.data.applied_version_number}`)
    router.push(`/resumes/${resumeId.value}/versions`)
  } finally {
    working.value = false
  }
}

async function discard() {
  if (!current.value || !resumeId.value) return
  await ElMessageBox.confirm('放弃本次优化？', '放弃', { type: 'warning' })
  const { data } = await discardOptimizationApi(resumeId.value, current.value.id)
  current.value = data.data
  adopted.value = {}
  ElMessage.success('已放弃')
}

function resetAdopted() {
  adopted.value = {}
  ElMessage.success('已撤销全部采用标记')
}

onMounted(loadOptions)
</script>

<template>
  <div>
    <div v-if="loading" class="tiny faint" style="margin-bottom: 12px">加载中…</div>

    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">OPTIMISATION STUDIO</span></div>
        <h1>AI 简历优化</h1>
        <p class="sub">
          逐段对比修改前后，确认后再写入简历。仅基于原简历真实信息调整表达与组织，不会编造技能、经历或成果。
        </p>
      </div>
      <div class="page-actions" style="flex-wrap: wrap">
        <select
          class="select"
          style="width: auto; height: 34px"
          :value="resumeId"
          @change="resumeId = Number(($event.target as HTMLSelectElement).value)"
        >
          <option v-for="r in resumes" :key="r.id" :value="r.id">{{ r.title }}</option>
        </select>
        <select
          class="select"
          style="width: auto; height: 34px; max-width: 220px"
          :value="jobId"
          @change="jobId = Number(($event.target as HTMLSelectElement).value)"
        >
          <option v-for="j in jobs" :key="j.id" :value="j.id">{{ j.title }}</option>
        </select>
        <button class="btn btn-outline" type="button" :disabled="working" @click="generate">
          {{ working && !current ? '生成中…' : current ? '重新生成' : '生成优化草案' }}
        </button>
        <button
          class="btn btn-primary"
          type="button"
          :disabled="!current || !isDraft || working"
          @click="apply"
        >
          保存优化版本
        </button>
      </div>
    </div>

    <div class="banner banner-warn" style="margin-bottom: 14px">
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
        <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
      </svg>
      <div>
        <b>内容真实性保护：</b>
        优化建议仅基于你已有的经历重写表达。涉及新增技能或项目的建议会单独标注，需要你手动确认，系统不会自动写入。
        {{ current?.disclaimer || '当前为规则化简历优化；配置 LLM_API_KEY 后可切换真实大模型。' }}
      </div>
    </div>

    <div
      v-if="current"
      class="card card-pad"
      style="margin-bottom: 14px; display: flex; gap: 18px; align-items: center; flex-wrap: wrap"
    >
      <div class="grow" style="min-width: 220px">
        <div class="row-between tiny" style="margin-bottom: 7px">
          <span class="muted">已采用优化</span>
          <b class="mono">{{ doneCount }} / {{ totalSections }} 段</b>
        </div>
        <div class="bar bar-green"><i :style="{ width: progressPct + '%' }" /></div>
      </div>
      <div class="diff-legend">
        <span><i style="background: #dff7ea" />候选表达</span>
        <span><i style="background: #fde6e4" />警告</span>
        <span><i style="background: #f7f9fd" />优化说明</span>
      </div>
      <div class="row gap-8">
        <button class="btn btn-sm btn-outline" type="button" :disabled="working" @click="generate">
          全部重新生成
        </button>
        <button class="btn btn-sm btn-ghost" type="button" @click="resetAdopted">撤销全部</button>
      </div>
      <div class="tiny faint" style="width: 100%">
        状态：{{ current.status }} · 方法：{{ current.method }}
        <span v-if="current.applied_version_number"> · 已应用版本 v{{ current.applied_version_number }}</span>
      </div>
    </div>

    <div v-if="!current && !working" class="card card-pad">
      <div class="empty">请选择简历与岗位后生成规则化优化草案</div>
    </div>

    <div v-if="working && !current" class="card" style="padding: 70px 20px; text-align: center">
      <div class="scan-ring" style="margin: 0 auto 18px" />
      <b style="font-size: 14px">正在生成优化草案…</b>
      <div class="tiny faint mt-8">仅重写表达，不新增未发生的经历</div>
    </div>

    <template v-if="current">
      <div class="opt-layout">
        <div class="opt-pane">
          <div class="opt-pane-head">
            <h3>
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" style="display: inline; vertical-align: -3px; margin-right: 4px">
                <path d="M7 3h7l5 5v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z" /><path d="M14 3v5h5" />
              </svg>
              原始简历
            </h3>
            <span class="badge">当前 v{{ selectedResume?.current_version || 1 }}</span>
          </div>
          <div class="opt-body">
            <div v-for="sec in current.suggestions" :key="'o' + sec.section" class="opt-section">
              <div class="sec-label">
                <span>{{ sec.title }}</span>
                <span>{{ (sec.original || '').length }} 字</span>
              </div>
              <div class="opt-block origin">{{ sec.original || '（空）' }}</div>
            </div>
          </div>
        </div>

        <div class="opt-pane">
          <div class="opt-pane-head">
            <h3>
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7" style="display: inline; vertical-align: -3px; margin-right: 4px">
                <path d="M12 3l2 5 5 .5-4 3.5 1.5 5L12 14.5 7.5 17l1.5-5-4-3.5 5-.5z" />
              </svg>
              AI 优化结果
            </h3>
            <div class="row gap-6">
              <span class="demo-note">规则输出</span>
              <span class="badge badge-blue">按岗位定制</span>
            </div>
          </div>
          <div class="opt-body">
            <div v-for="sec in current.suggestions" :key="'c' + sec.section" class="opt-section">
              <div class="opt-section-inner">
                <div class="sec-label">
                  <span>{{ sec.title }}</span>
                  <span class="badge" :class="adopted[sec.section] ? 'badge-green' : 'badge-blue'">
                    {{ adopted[sec.section] ? '已采用' : '待确认' }}
                  </span>
                </div>
                <div class="opt-block">{{ sec.candidate || '（空）' }}</div>
                <div class="opt-note">
                  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7">
                    <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
                  </svg>
                  <div>
                    <b style="color: var(--ink-2)">优化原因</b>
                    <p class="tiny" style="margin-top: 3px; line-height: 1.65">{{ sec.suggestion }}</p>
                    <div class="row gap-6 mt-8" style="flex-wrap: wrap">
                      <span class="tiny faint">规则：</span>
                      <span v-for="r in sec.rules_applied" :key="r" class="kw hit">{{ r }}</span>
                      <span v-if="!sec.rules_applied.length" class="tiny faint">—</span>
                    </div>
                    <div v-for="(w, wi) in sec.warnings" :key="wi" class="banner banner-warn mt-8" style="padding: 8px 10px">
                      {{ w }}
                    </div>
                  </div>
                </div>
                <div class="row-between mt-8" style="gap: 8px; flex-wrap: wrap">
                  <div class="row gap-6">
                    <button
                      class="btn btn-sm"
                      :class="adopted[sec.section] ? 'btn-soft' : 'btn-primary'"
                      type="button"
                      :disabled="!isDraft"
                      @click="toggleAdopt(sec)"
                    >
                      {{ adopted[sec.section] ? '已采用' : '采用修改' }}
                    </button>
                  </div>
                  <span class="mono tiny faint">
                    字数 {{ (sec.original || '').length }} → {{ (sec.candidate || '').length }}
                  </span>
                </div>
              </div>
            </div>

            <div class="card card-pad" style="box-shadow: none; background: var(--surface-2)">
              <div class="eyebrow" style="margin-bottom: 8px">手动微调（仍受真实性校验）</div>
              <div class="field">
                <label>专业技能</label>
                <textarea
                  v-model="editSkills"
                  class="textarea"
                  rows="2"
                  :disabled="!isDraft"
                  placeholder="用顿号分隔，只能保留原简历已体现的技能"
                />
              </div>
              <div class="field mt-12">
                <label>自我评价</label>
                <textarea
                  v-model="editSelfEval"
                  class="textarea"
                  rows="3"
                  :disabled="!isDraft"
                />
              </div>
              <div class="row gap-8 mt-12" style="flex-wrap: wrap">
                <button class="btn btn-sm btn-outline" type="button" :disabled="!isDraft || working" @click="saveDraft">
                  保存草案
                </button>
                <button class="btn btn-sm btn-primary" type="button" :disabled="!isDraft || working" @click="apply">
                  确认并生成新版本
                </button>
                <button class="btn btn-sm btn-ghost" type="button" :disabled="!isDraft" @click="discard">
                  放弃本次优化
                </button>
              </div>
              <div class="tiny faint mt-8">
                只能保留原简历已体现的技能，系统会拒绝写入未体现技能。
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
