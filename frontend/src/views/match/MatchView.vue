<script setup lang="ts">
import { computed, onActivated, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { listResumesApi, type ResumeListItem } from '@/api/resume'
import { listJobsApi, type JobItem } from '@/api/job'
import { createMatchApi } from '@/api/matching'
import { useTaskBadgeStore } from '@/stores/taskBadge'

defineOptions({ name: 'MatchView' })

const route = useRoute()
const router = useRouter()
const taskBadge = useTaskBadgeStore()
const loading = ref(false)
const loadFailed = ref(false)
const matching = ref(false)
const resumes = ref<ResumeListItem[]>([])
const jobs = ref<JobItem[]>([])
const resumeId = ref<number | undefined>(
  route.query.resumeId ? Number(route.query.resumeId) : undefined,
)
const jobId = ref<number | undefined>(route.query.jobId ? Number(route.query.jobId) : undefined)

const selectedJob = computed(() => jobs.value.find((j) => j.id === jobId.value))
const jobPicks = computed(() => {
  const list = jobs.value.slice(0, 3)
  if (jobId.value && !list.some((j) => j.id === jobId.value)) {
    const cur = jobs.value.find((j) => j.id === jobId.value)
    if (cur) return [cur, ...list].slice(0, 3)
  }
  return list
})
const showResumeSelect = computed(() => resumes.value.length > 5)

function salaryText(j: JobItem) {
  if (j.salary_negotiable) return '面议'
  if (j.salary_min != null && j.salary_max != null) {
    return `${j.salary_min}-${j.salary_max}K`
  }
  if (j.salary_min != null) return `${j.salary_min}K 起`
  if (j.salary_max != null) return `最高 ${j.salary_max}K`
  return j.salary_text || '—'
}

function jobLogo(name: string) {
  return (name || '?').trim().charAt(0).toUpperCase()
}

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    const [r, j] = await Promise.all([
      listResumesApi(),
      listJobsApi({ page: 1, page_size: 50 }),
    ])
    resumes.value = r.data.data
    jobs.value = j.data.data.items
    if (!resumeId.value && resumes.value.length) resumeId.value = resumes.value[0].id
    if (!jobId.value && jobs.value.length) jobId.value = jobs.value[0].id
  } catch (err: unknown) {
    resumes.value = []
    jobs.value = []
    loadFailed.value = true
    ElMessage.error(errDetail(err, '加载简历/岗位失败'))
  } finally {
    loading.value = false
  }
}

async function runMatch() {
  if (!resumeId.value || !jobId.value) {
    ElMessage.warning('请选择简历和岗位')
    return
  }
  matching.value = true
  try {
    const { data } = await createMatchApi({ resume_id: resumeId.value, job_id: jobId.value })
    const row = data.data
    if (route.name === 'match') {
      ElMessage.success(`匹配完成 · ${row.total_score} 分（${row.algorithm_version}）`)
      router.push(`/match/${row.id}`)
    } else {
      taskBadge.markDone('match')
    }
  } catch (err: unknown) {
    if (route.name === 'match') {
      ElMessage.error(errDetail(err, '匹配失败'))
    }
  } finally {
    matching.value = false
  }
}

watch(
  () => [route.query.resumeId, route.query.jobId] as const,
  ([rid, jid]) => {
    if (rid != null && rid !== '') {
      const id = Number(rid)
      if (Number.isFinite(id)) resumeId.value = id
    }
    if (jid != null && jid !== '') {
      const id = Number(jid)
      if (Number.isFinite(id)) jobId.value = id
    }
  },
)

onActivated(() => {
  taskBadge.clear('match')
})

onMounted(load)
</script>

<template>
  <div class="match-page">
    <div v-if="loading" class="tiny faint match-loading">加载中…</div>

    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">MATCH ANALYSIS</span></div>
        <h1>岗位匹配分析</h1>
        <p class="sub">
          选择一份简历与一个目标岗位，从技能、经验、项目、学历与关键词五个维度给出匹配结论与差距清单。使用确定性规则算法，不调用大模型。
        </p>
      </div>
      <div class="page-actions">
        <span class="demo-note">规则匹配 · 非大模型</span>
        <button class="btn btn-outline" type="button" @click="router.push('/match/history')">匹配历史</button>
        <button class="btn btn-outline" type="button" @click="router.push('/optimize')">优化简历</button>
      </div>
    </div>

    <div class="banner banner-warn match-banner">
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
        <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
      </svg>
      <div>
        本功能由规则匹配算法生成，不代表大模型 AI 分析结果。算法版本 rule-match-v1。五个维度加权（技能、工作经验、学历、项目经历、关键词），具体权重与分值构成见匹配报告页。
      </div>
    </div>

    <div class="card match-card">
      <div class="card-head">
        <div>
          <h3>选择匹配对象</h3>
          <div class="tiny faint">建议使用与该岗位最接近的简历版本</div>
        </div>
        <button class="btn btn-sm btn-ghost" type="button" @click="router.push('/jobs')">
          换一个岗位 →
        </button>
      </div>
      <div class="card-body">
        <div class="match-setup">
          <div>
            <div class="eyebrow match-section-label">01 · 选择简历</div>
            <div class="col gap-8">
              <div
                v-for="r in resumes.slice(0, 5)"
                :key="r.id"
                class="pick-card"
                :class="{ 'is-on': resumeId === r.id }"
                @click="resumeId = r.id"
              >
                <div class="list-icon blue match-resume-icon">
                  <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                    <path d="M7 3h7l5 5v13a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z" /><path d="M14 3v5h5" />
                  </svg>
                </div>
                <div class="grow">
                  <b>{{ r.title }}</b>
                  <span>{{ r.target_position || '未设岗位' }} · v{{ r.current_version }}</span>
                </div>
              </div>
              <select
                v-if="showResumeSelect"
                class="select mt-8"
                :value="resumeId"
                @change="resumeId = Number(($event.target as HTMLSelectElement).value)"
              >
                <option v-for="r in resumes" :key="r.id" :value="r.id">
                  {{ r.title }} · v{{ r.current_version }}
                </option>
              </select>
              <div v-if="!loading && loadFailed" class="empty match-empty">
                <p>加载失败，请重试</p>
                <button class="btn btn-sm btn-outline" type="button" @click="load">重试</button>
              </div>
              <div v-else-if="!loading && !resumes.length" class="empty">暂无简历</div>
            </div>
          </div>
          <div>
            <div class="eyebrow match-section-label">02 · 选择目标岗位</div>
            <div class="col gap-8">
              <div
                v-for="j in jobPicks"
                :key="j.id"
                class="pick-card"
                :class="{ 'is-on': jobId === j.id }"
                @click="jobId = j.id"
              >
                <div class="job-logo">{{ jobLogo(j.company_name) }}</div>
                <div class="grow">
                  <b>{{ j.title }}</b>
                  <span>{{ j.company_name }} · {{ salaryText(j) }}</span>
                </div>
              </div>
              <div v-if="!loading && loadFailed" class="empty match-empty">
                <p>加载失败，请重试</p>
                <button class="btn btn-sm btn-outline" type="button" @click="load">重试</button>
              </div>
              <div v-else-if="!loading && !jobs.length" class="empty">暂无岗位，请先添加</div>
            </div>
            <select
              v-if="jobs.length"
              class="select mt-8"
              :value="jobId"
              @change="jobId = Number(($event.target as HTMLSelectElement).value)"
            >
              <option v-for="j in jobs" :key="j.id" :value="j.id">
                {{ j.title }}
              </option>
            </select>
          </div>
        </div>
        <div class="row-between mt-20 match-footer">
          <div class="tiny faint">
            匹配基于岗位 JD 与简历文本，结果仅作为投递参考。
            <span v-if="selectedJob">当前：{{ selectedJob.title }}</span>
          </div>
          <button
            class="btn btn-primary"
            type="button"
            :disabled="!resumeId || !jobId || matching"
            @click="runMatch"
          >
            {{ matching ? '匹配中…' : '开始匹配分析' }}
          </button>
        </div>
      </div>
    </div>

    <div v-if="matching" class="card match-scanning">
      <div class="scan-ring match-scan-ring" />
      <b class="match-scan-title">正在比对简历与岗位要求…</b>
      <div class="tiny faint mt-8">技能抽取 → 经验对齐 → 项目相关性 → 关键词覆盖</div>
      <div class="scan-line match-scan-line" />
    </div>
  </div>
</template>

<style scoped>
.match-page {
  min-width: 0;
}
.match-loading {
  margin-bottom: 12px;
}
.match-banner {
  margin-bottom: 14px;
}
.match-card {
  margin-bottom: 16px;
}
.match-section-label {
  margin-bottom: 8px;
}
.match-resume-icon {
  width: 34px;
  height: 34px;
}
.match-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}
.match-footer {
  padding-top: 16px;
  border-top: 1px dashed var(--line-2);
  flex-wrap: wrap;
  gap: 12px;
}
.match-scanning {
  padding: 70px 20px;
  text-align: center;
}
.match-scan-ring {
  margin: 0 auto 18px;
}
.match-scan-title {
  font-size: 14px;
}
.match-scan-line {
  width: 60%;
  margin: 18px auto 0;
}

@media (max-width: 768px) {
  .match-footer {
    flex-direction: column;
    align-items: stretch;
  }
  .match-footer .btn {
    width: 100%;
  }
}
</style>
