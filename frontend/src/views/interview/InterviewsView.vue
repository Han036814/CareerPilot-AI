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
  use_resume: true,
})

const selectedJob = computed(() => jobs.value.find((j) => j.id === form.value.job_id))
const selectedResume = computed(() => resumes.value.find((r) => r.id === form.value.resume_id))
const estMinutes = computed(() => form.value.question_count * 4)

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
    resumes.value = r.data.data
    jobs.value = j.data.data.items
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
    ElMessage.success('已创建规则化面试')
    router.push(`/interview/${data.data.id}`)
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '创建失败')
  } finally {
    creating.value = false
  }
}

function formatDate(iso: string) {
  return iso ? iso.replace('T', ' ').slice(0, 16) : '—'
}

function statusBadge(s: string) {
  if (s === 'completed' || s === 'submitted') return 'badge-green'
  if (s === 'in_progress' || s === 'started') return 'badge-blue'
  return 'badge'
}

onMounted(load)
</script>

<template>
  <div>
    <div v-if="loading" class="tiny faint" style="margin-bottom: 12px">加载中…</div>

    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">INTERVIEW SIMULATOR</span></div>
        <h1>AI 模拟面试</h1>
        <p class="sub">
          按目标岗位与简历生成专属面试题，支持语音作答；含自我介绍专项，提交后 AI/规则打分并给出扣分原因。
        </p>
      </div>
      <div class="page-actions">
        <span class="badge badge-violet">Beta</span>
        <span class="demo-note">规则出题 · 非大模型</span>
      </div>
    </div>

    <div class="banner banner-info" style="margin-bottom: 14px">
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
        <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
      </svg>
      <div>当前为规则模板出题 + 规则评价；配置 LLM_API_KEY 后可切换真实大模型。</div>
    </div>

    <div class="grid g-2-1" style="align-items: start">
      <div class="card">
        <div class="card-head">
          <div>
            <h3>面试设置</h3>
            <div class="tiny faint">完成设置后开始，预计 {{ estMinutes }} 分钟</div>
          </div>
          <span class="badge">基于简历生成</span>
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
              <label>参考简历</label>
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
              「自我介绍」为专项模拟：完整介绍 + 压缩版 + 追问，提交后按结构打分并列出扣分原因；各类型答题页均支持语音输入。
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

          <div class="setting-row" style="border-top: 1px solid var(--line-2); margin-top: 4px">
            <div class="grow">
              <b>根据简历生成专属题目</b>
              <span>会引用你的项目经历、技能与投递岗位，追问更具体。</span>
            </div>
            <label class="switch">
              <input v-model="form.use_resume" type="checkbox" />
            </label>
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
                建议安静环境；答题页可点「语音输入」。自我介绍请覆盖背景、亮点、岗位匹配与量化结果，便于打分与扣分说明。
              </div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3>历史练习</h3>
            <span class="badge badge-green">{{ total }} 次</span>
          </div>
          <div class="card-body" style="padding-top: 6px">
            <div v-if="!items.length" class="empty">暂无面试记录</div>
            <div
              v-for="iv in items"
              :key="iv.id"
              class="list-row"
              style="cursor: pointer"
              @click="router.push(`/interview/${iv.id}`)"
            >
              <div class="list-icon violet">
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                  <path d="M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3z" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
                </svg>
              </div>
              <div class="grow">
                <div class="row-title">{{ iv.title || iv.job_title || '模拟面试' }}</div>
                <div class="row-sub">
                  {{ iv.interview_type }} · {{ iv.difficulty }} · {{ formatDate(iv.created_at) }}
                </div>
              </div>
              <span class="badge" :class="statusBadge(iv.status)">{{ iv.status }}</span>
              <b class="mono" style="margin-left: 8px">{{ iv.answered_count || 0 }}/{{ iv.question_count }}</b>
            </div>
            <div v-if="total > items.length" class="row gap-8 mt-12" style="justify-content: center">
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
              v-if="items.length"
              class="btn btn-outline btn-sm btn-block mt-12"
              type="button"
              @click="router.push(`/interview/${items[0].id}/report`)"
            >
              查看最近报告
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
