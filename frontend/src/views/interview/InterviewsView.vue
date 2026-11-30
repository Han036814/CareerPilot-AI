<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { createInterviewApi, listInterviewsApi, type InterviewItem } from '@/api/interview'
import { listResumesApi, type ResumeListItem } from '@/api/resume'
import { listJobsApi, type JobItem } from '@/api/job'

const router = useRouter()
const loading = ref(false)
const creating = ref(false)
const items = ref<InterviewItem[]>([])
const total = ref(0)
const page = ref(1)
const resumes = ref<ResumeListItem[]>([])
const jobs = ref<JobItem[]>([])
const form = ref({
  resume_id: undefined as number | undefined,
  job_id: undefined as number | undefined,
  interview_type: '综合面试',
  difficulty: '中级',
  question_count: 6,
})

const selectedJob = computed(() => jobs.value.find((j) => j.id === form.value.job_id))
const selectedResume = computed(() => resumes.value.find((r) => r.id === form.value.resume_id))
const estMinutes = computed(() => form.value.question_count * 4)

const latestSourceBadge = computed(() => {
  const src = items.value[0]?.question_source
  if (!src) return '尚未开始'
  if (src === 'llm_generated') return '题目：大模型生成'
  if (src === 'mixed') return '题目：混合来源'
  if (src === 'rule_generated') return '题目：规则模板'
  if (src === 'demo') return '题目：演示数据'
  return '尚未开始'
})

const latestAnsweredReportId = computed(() => {
  const hit = items.value.find((iv) => (iv.answered_count || 0) > 0)
  return hit?.id
})

const typeOptions = ['自我介绍', '技术面试', '行为面试', '综合面试', '项目经验面试'] as const
const diffOptions = ['初级', '中级', '高级'] as const
const countOptions = computed(() =>
  form.value.interview_type === '自我介绍' ? ([1, 2, 3] as const) : ([4, 6, 8] as const),
)

function onSelectType(t: (typeof typeOptions)[number]) {
  form.value.interview_type = t
  if (t === '自我介绍') {
    form.value.question_count = 3
  } else if (form.value.question_count < 4) {
    form.value.question_count = 6
  }
}

function formatDate(iso: string) {
  return iso ? iso.replace('T', ' ').slice(0, 16) : '—'
}

function statusLabel(s: string) {
  if (s === 'ready') return '待开始'
  if (s === 'in_progress') return '进行中'
  if (s === 'paused') return '已暂停'
  if (s === 'submitted') return '已提交'
  return s || '—'
}

function statusBadge(s: string) {
  if (s === 'submitted') return 'badge-green'
  if (s === 'in_progress' || s === 'paused') return 'badge-blue'
  if (s === 'ready') return 'badge'
  return 'badge'
}

function questionSourceLabel(src: string) {
  if (src === 'llm_generated') return '大模型出题'
  if (src === 'rule_generated') return '规则出题'
  if (src === 'mixed') return '混合'
  if (src === 'demo') return '演示'
  return src || '—'
}

function questionSourceBadge(src: string) {
  if (src === 'llm_generated') return 'badge-violet'
  if (src === 'rule_generated') return 'badge-blue'
  if (src === 'mixed') return 'badge-amber'
  if (src === 'demo') return 'badge'
  return 'badge'
}

function evaluationLabel(s: string) {
  if (s === 'pending') return '待评价'
  if (s === 'rule_evaluated') return '规则评价'
  if (s === 'llm_evaluated') return '大模型评价'
  return s || '—'
}

function evaluationBadge(s: string) {
  if (s === 'llm_evaluated') return 'badge-violet'
  if (s === 'rule_evaluated') return 'badge-blue'
  if (s === 'pending') return 'badge-amber'
  return 'badge'
}

function answeredCount(iv: InterviewItem) {
  return iv.answered_count || 0
}

function isUnanswered(iv: InterviewItem) {
  return answeredCount(iv) <= 0
}

function rowAction(iv: InterviewItem) {
  if (iv.status !== 'submitted') {
    return { text: '继续作答', path: `/interview/${iv.id}` }
  }
  return { text: '查看报告', path: `/interview/${iv.id}/report` }
}

function openRow(iv: InterviewItem) {
  router.push(rowAction(iv).path)
}

async function load() {
  loading.value = true
  try {
    const [{ data }, r, j] = await Promise.all([
      listInterviewsApi({ page: page.value, page_size: 10 }),
      listResumesApi(),
      listJobsApi({ page: 1, page_size: 50 }),
    ])
    items.value = data.data.items
    total.value = data.data.total
    resumes.value = Array.isArray(r.data.data) ? r.data.data : []
    jobs.value = j.data.data.items || []
    if (form.value.resume_id == null && resumes.value.length) form.value.resume_id = resumes.value[0].id
    if (form.value.job_id == null && jobs.value.length) form.value.job_id = jobs.value[0].id
  } finally {
    loading.value = false
  }
}

async function create() {
  const resumeId = form.value.resume_id
  const jobId = form.value.job_id
  if (resumeId == null || jobId == null) {
    ElMessage.warning('请选择简历和岗位')
    return
  }
  creating.value = true
  try {
    const { data } = await createInterviewApi({
      resume_id: resumeId,
      job_id: jobId,
      interview_type: form.value.interview_type,
      difficulty: form.value.difficulty,
      question_count: form.value.question_count,
    })
    const src = data.data.question_source
    ElMessage.success(src === 'llm_generated' ? '已生成大模型出题面试' : '已生成规则模板面试')
    router.push(`/interview/${data.data.id}`)
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '创建失败')
  } finally {
    creating.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="interviews-page">
    <div v-if="loading" class="tiny faint interviews-loading">加载中…</div>

    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">INTERVIEW SIMULATOR</span></div>
        <h1>AI 模拟面试</h1>
        <p class="sub">
          按目标岗位与简历生成面试题；提交后按题目与评价的真实来源标注，不会伪称大模型或规则结果。
        </p>
      </div>
      <div class="page-actions">
        <span class="badge badge-violet">Beta</span>
        <span class="demo-note">{{ latestSourceBadge }}</span>
      </div>
    </div>

    <div class="banner banner-info interviews-banner">
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
        <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
      </svg>
      <div>
        题目与评价均标注生成来源（大模型 / 规则引擎）；配置了大模型时优先使用，结果不会伪称来源。
      </div>
    </div>

    <div class="grid g-2-1 interviews-grid">
      <div class="card">
        <div class="card-head">
          <div>
            <h3>面试设置</h3>
            <div class="tiny faint">完成设置后开始，预计 {{ estMinutes }} 分钟</div>
          </div>
          <span class="badge">基于简历与岗位</span>
        </div>
        <div class="card-body">
          <div class="form-grid">
            <div class="field full">
              <label>目标岗位<span class="req">*</span></label>
              <select
                class="select"
                :value="form.job_id"
                @change="form.job_id = Number(($event.target as HTMLSelectElement).value)"
              >
                <option v-for="j in jobs" :key="j.id" :value="j.id">{{ j.title }}</option>
              </select>
              <div class="hint">面试题会围绕该岗位的 JD 关键词展开。</div>
            </div>
            <div class="field full">
              <label>参考简历<span class="req">*</span></label>
              <select
                class="select"
                :value="form.resume_id"
                @change="form.resume_id = Number(($event.target as HTMLSelectElement).value)"
              >
                <option v-for="r in resumes" :key="r.id" :value="r.id">{{ r.title }}</option>
              </select>
            </div>
          </div>

          <div class="field">
            <label>面试类型</label>
            <div class="segmented">
              <button
                v-for="t in typeOptions"
                :key="t"
                type="button"
                :class="{ 'is-active': form.interview_type === t }"
                @click="onSelectType(t)"
              >
                {{ t === '自我介绍' ? '自我介绍' : t.replace('面试', '') }}
              </button>
            </div>
            <div class="hint">
              「自我介绍」为专项模拟：完整介绍 + 压缩版 + 追问；提交后按结构给出反馈。
            </div>
          </div>

          <div class="form-grid">
            <div class="field">
              <label>面试难度</label>
              <div class="segmented">
                <button
                  v-for="t in diffOptions"
                  :key="t"
                  type="button"
                  :class="{ 'is-active': form.difficulty === t }"
                  @click="form.difficulty = t"
                >
                  {{ t }}
                </button>
              </div>
            </div>
            <div class="field">
              <label>题目数量</label>
              <div class="segmented">
                <button
                  v-for="n in countOptions"
                  :key="n"
                  type="button"
                  :class="{ 'is-active': form.question_count === n }"
                  @click="form.question_count = n"
                >
                  {{ n }} 题
                </button>
              </div>
            </div>
          </div>

          <div class="setting-row interviews-resume-note">
            <div class="grow">
              <b>题目生成说明</b>
              <span>题目生成会引用所选简历与岗位的关键词与经历，不支持脱离简历出题。</span>
            </div>
          </div>
        </div>
        <div class="card-foot row-between">
          <span class="tiny faint">回答内容仅用于本次练习</span>
          <button
            class="btn btn-primary"
            type="button"
            :disabled="creating || !form.resume_id || !form.job_id"
            @click="create"
          >
            {{ creating ? '创建中…' : '开始模拟面试' }}
          </button>
        </div>
      </div>

      <div class="col gap-16">
        <div class="card">
          <div class="card-head"><h3>本次设置</h3></div>
          <div class="card-body">
            <div class="def-list">
              <div class="def-row"><dt>岗位</dt><dd>{{ selectedJob?.title || '—' }}</dd></div>
              <div class="def-row"><dt>类型</dt><dd>{{ form.interview_type }}</dd></div>
              <div class="def-row"><dt>难度</dt><dd>{{ form.difficulty }}</dd></div>
              <div class="def-row">
                <dt>题量</dt>
                <dd>{{ form.question_count }} 题 · 约 {{ estMinutes }} 分钟</dd>
              </div>
              <div class="def-row"><dt>参考简历</dt><dd>{{ selectedResume?.title || '—' }}</dd></div>
            </div>
            <div class="banner banner-info mt-12">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
              </svg>
              <div>
                建议安静环境作答。自我介绍请覆盖背景、亮点、岗位匹配与量化结果，便于评价与反馈。
              </div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3>历史练习</h3>
            <span class="badge">{{ total }} 次</span>
          </div>
          <div class="card-body interviews-history-body">
            <div v-if="!items.length" class="empty">暂无面试记录</div>
            <div
              v-for="iv in items"
              :key="iv.id"
              class="list-row interviews-row"
              :class="{ 'is-unanswered': isUnanswered(iv) }"
              @click="openRow(iv)"
            >
              <div class="list-icon violet">
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                  <path d="M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3z" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
                </svg>
              </div>
              <div class="grow interviews-row-main">
                <div class="row-title">{{ iv.title || iv.job_title || '模拟面试' }}</div>
                <div class="row-sub">
                  {{ iv.interview_type }} · {{ iv.difficulty }} · {{ formatDate(iv.created_at) }}
                </div>
                <div class="row gap-6 wrap interviews-row-tags">
                  <span class="badge" :class="questionSourceBadge(iv.question_source)">
                    {{ questionSourceLabel(iv.question_source) }}
                  </span>
                  <span class="badge" :class="evaluationBadge(iv.evaluation_status)">
                    {{ evaluationLabel(iv.evaluation_status) }}
                  </span>
                  <span v-if="isUnanswered(iv)" class="badge interviews-unanswered-badge">
                    未作答 {{ answeredCount(iv) }}/{{ iv.question_count }}
                  </span>
                  <span v-else class="mono tiny faint">
                    已答 {{ answeredCount(iv) }}/{{ iv.question_count }}
                  </span>
                </div>
              </div>
              <div class="interviews-row-side">
                <span class="badge" :class="statusBadge(iv.status)">{{ statusLabel(iv.status) }}</span>
                <button
                  class="btn btn-sm btn-outline"
                  type="button"
                  @click.stop="router.push(rowAction(iv).path)"
                >
                  {{ rowAction(iv).text }}
                </button>
              </div>
            </div>

            <div v-if="total > items.length" class="row gap-8 mt-12 interviews-pager">
              <button
                class="btn btn-sm btn-outline"
                type="button"
                :disabled="page <= 1"
                @click="page -= 1; load()"
              >
                上一页
              </button>
              <button
                class="btn btn-sm btn-outline"
                type="button"
                :disabled="page * 10 >= total"
                @click="page += 1; load()"
              >
                下一页
              </button>
            </div>

            <button
              v-if="latestAnsweredReportId"
              class="btn btn-outline btn-sm btn-block mt-12"
              type="button"
              @click="router.push(`/interview/${latestAnsweredReportId}/report`)"
            >
              查看最近有作答的报告
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.interviews-page {
  min-width: 0;
}
.interviews-loading {
  margin-bottom: 12px;
}
.interviews-banner {
  margin-bottom: 14px;
}
.interviews-grid {
  align-items: start;
}
.interviews-resume-note {
  border-top: 1px solid var(--line-2);
  margin-top: 4px;
}
.interviews-history-body {
  padding-top: 6px;
}
.interviews-row {
  cursor: pointer;
  align-items: flex-start;
  gap: 10px;
}
.interviews-row.is-unanswered {
  opacity: 0.78;
}
.interviews-row-main {
  min-width: 0;
}
.interviews-row-tags {
  margin-top: 6px;
}
.interviews-unanswered-badge {
  background: var(--surface-2);
  color: var(--faint);
  border-color: var(--line-2);
}
.interviews-row-side {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 8px;
  flex: none;
}
.interviews-pager {
  justify-content: center;
}

@media (max-width: 768px) {
  .interviews-row {
    flex-wrap: wrap;
  }
  .interviews-row-side {
    width: 100%;
    flex-direction: row;
    justify-content: space-between;
    align-items: center;
  }
}
</style>
