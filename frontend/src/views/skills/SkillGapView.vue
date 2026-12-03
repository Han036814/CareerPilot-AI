<script setup lang="ts">
import { onActivated, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { createGapAnalysisApi, type GapAnalysisOut, type PrioritizedSkill } from '@/api/skill'
import { listResumesApi, type ResumeListItem } from '@/api/resume'
import { listJobsApi, type JobItem } from '@/api/job'
import { createPathApi } from '@/api/learning'
import { useTaskBadgeStore } from '@/stores/taskBadge'

const route = useRoute()
const router = useRouter()
const taskBadge = useTaskBadgeStore()
const loading = ref(false)
const initFailed = ref(false)
const resumes = ref<ResumeListItem[]>([])
const jobs = ref<JobItem[]>([])
const resumeId = ref<number | undefined>()
const jobId = ref<number | undefined>()
const analysis = ref<GapAnalysisOut | null>(null)
const isNarrow = ref(false)

let media: MediaQueryList | null = null

function priorityLabel(p?: string | null) {
  if (p === 'high') return '高'
  if (p === 'medium') return '中'
  if (p === 'low') return '低'
  return p || '—'
}

function priorityTagType(p?: string | null): 'danger' | 'warning' | 'info' {
  if (p === 'high') return 'danger'
  if (p === 'medium') return 'warning'
  return 'info'
}

function statusLabel(status?: string | null) {
  const map: Record<string, string> = {
    evidenced: '简历已体现',
    confirmed: '用户已确认',
    learning: '学习中',
    to_learn: '待学习',
    insufficient: '信息不足',
  }
  const key = (status || '').trim()
  return map[key] || key || '—'
}

function scoreText(score: number | null | undefined) {
  return score == null ? '—' : Number(score).toFixed(1)
}

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

function onMediaChange(e: MediaQueryListEvent | MediaQueryList) {
  isNarrow.value = e.matches
}

async function init() {
  loading.value = true
  initFailed.value = false
  let shouldAuto = false
  try {
    const [r, j] = await Promise.all([listResumesApi(), listJobsApi({ page: 1, page_size: 50 })])
    resumes.value = r.data.data
    jobs.value = j.data.data.items
    resumeId.value = route.query.resumeId ? Number(route.query.resumeId) : resumes.value[0]?.id
    jobId.value = route.query.jobId ? Number(route.query.jobId) : jobs.value[0]?.id
    shouldAuto = route.query.auto === '1' && !!resumeId.value && !!jobId.value
    if (route.query.auto === '1') {
      const next = { ...route.query } as Record<string, string | string[]>
      delete next.auto
      await router.replace({ path: route.path, query: next })
    }
  } catch (err: unknown) {
    initFailed.value = true
    resumes.value = []
    jobs.value = []
    ElMessage.error(errDetail(err, '简历/岗位加载失败'))
  } finally {
    loading.value = false
  }
  if (shouldAuto) {
    await analyze()
  }
}

async function analyze() {
  if (!resumeId.value || !jobId.value) {
    ElMessage.warning('请选择简历和岗位')
    return
  }
  loading.value = true
  try {
    const { data } = await createGapAnalysisApi({
      resume_id: resumeId.value,
      job_id: jobId.value,
      match_id: route.query.matchId ? Number(route.query.matchId) : undefined,
    })
    analysis.value = data.data
    if (route.name !== 'skills-gap') {
      taskBadge.markDone('skills')
    }
  } catch (err: unknown) {
    analysis.value = null
    if (route.name === 'skills-gap') {
      ElMessage.error(errDetail(err, '差距分析失败，请稍后重试'))
    }
  } finally {
    loading.value = false
  }
}

async function createPath() {
  if (!analysis.value) return
  try {
    const { data } = await createPathApi({
      resume_id: analysis.value.resume_id,
      job_id: analysis.value.job_id,
      gap_analysis_id: analysis.value.id,
      name: '基于差距的学习路线',
    })
    ElMessage.success('已生成学习路线')
    router.push(`/learning/${data.data.id}`)
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '生成学习路线失败'))
  }
}

onActivated(() => {
  taskBadge.clear('skills')
})

onMounted(() => {
  taskBadge.clear('skills')
  media = window.matchMedia('(max-width: 900px)')
  onMediaChange(media)
  media.addEventListener('change', onMediaChange)
  void init()
})

onBeforeUnmount(() => {
  media?.removeEventListener('change', onMediaChange)
  media = null
})
</script>

<template>
  <div v-loading="loading" class="gap-page">
    <div class="page-hero">
      <div>
        <h1>技能差距分析</h1>
        <p>复用 Phase 3 rule-match-v1；本页仅增加分类与优先级，不修改匹配算法。</p>
      </div>
      <el-button @click="router.push('/skills')">返回画像</el-button>
    </div>

    <div class="cp-card section-card toolbar-card">
      <el-form :inline="true" class="toolbar">
        <el-form-item label="简历">
          <el-select v-model="resumeId" class="form-select">
            <el-option v-for="r in resumes" :key="r.id" :label="r.title" :value="r.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="岗位">
          <el-select v-model="jobId" filterable class="form-select-job">
            <el-option v-for="j in jobs" :key="j.id" :label="j.title" :value="j.id" />
          </el-select>
        </el-form-item>
        <el-button type="primary" class="cp-btn-primary" @click="analyze">分析差距</el-button>
        <el-button v-if="analysis" @click="createPath">生成学习路线</el-button>
      </el-form>
    </div>

    <el-alert
      v-if="analysis"
      :title="analysis.result.disclaimer"
      type="info"
      :closable="false"
      show-icon
      class="alert-row"
    />

    <el-empty
      v-if="!loading && !analysis"
      :description="initFailed ? '加载失败' : '选择简历与岗位后开始分析'"
    >
      <el-button v-if="initFailed" type="primary" class="cp-btn-primary" @click="init">重试</el-button>
    </el-empty>

    <div v-if="analysis" class="gap-stack">
      <div class="cp-card section-card">
        <h3>A 简历已体现 · B 建议提升</h3>
        <p class="faint match-meta">
          匹配分 {{ scoreText(analysis.result.match_total_score) }}
          · {{ analysis.result.match_algorithm_version || '—' }}
          <template v-if="analysis.match_id">
            ·
            <el-button link type="primary" @click="router.push(`/match/${analysis.match_id}`)">
              查看匹配报告
            </el-button>
          </template>
        </p>

        <h4 class="bucket-title">已体现 ({{ analysis.result.evidenced.length }})</h4>
        <div class="skills-tags">
          <el-tag
            v-for="s in analysis.result.evidenced"
            :key="'e' + s.canonical"
            type="success"
          >
            {{ s.skill }}
          </el-tag>
          <span v-if="!analysis.result.evidenced.length" class="faint">无</span>
        </div>

        <h4 class="bucket-title">待提升 ({{ analysis.result.to_improve.length }})</h4>
        <div v-if="!analysis.result.to_improve.length" class="faint">无</div>
        <el-table v-else :data="analysis.result.to_improve" size="small" class="improve-table">
          <el-table-column label="技能" min-width="120">
            <template #default="{ row }">
              <div>{{ (row as PrioritizedSkill).skill }}</div>
              <div class="tiny faint">{{ statusLabel((row as PrioritizedSkill).status) }}</div>
            </template>
          </el-table-column>
          <el-table-column label="优先级" min-width="72">
            <template #default="{ row }">
              <el-tag :type="priorityTagType((row as PrioritizedSkill).priority)" size="small">
                {{ priorityLabel((row as PrioritizedSkill).priority) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="priority_reason" label="原因" min-width="140" show-overflow-tooltip />
          <el-table-column
            v-if="!isNarrow"
            prop="why_learn"
            label="为何学习"
            min-width="140"
            show-overflow-tooltip
          />
        </el-table>
      </div>

      <div class="cp-card section-card">
        <h3>C 信息不足 · D 用户已确认</h3>

        <h4 class="bucket-title">信息不足 ({{ analysis.result.insufficient.length }})</h4>
        <div class="skills-tags">
          <el-tag
            v-for="s in analysis.result.insufficient"
            :key="'i' + s.canonical"
            type="warning"
          >
            {{ s.skill }}
          </el-tag>
          <span v-if="!analysis.result.insufficient.length" class="faint">无</span>
        </div>

        <h4 class="bucket-title">用户已确认 ({{ analysis.result.user_confirmed.length }})</h4>
        <div class="skills-tags">
          <el-tag
            v-for="s in analysis.result.user_confirmed"
            :key="'c' + s.canonical"
            type="info"
          >
            {{ s.skill }}
          </el-tag>
          <span v-if="!analysis.result.user_confirmed.length" class="faint">无</span>
        </div>

        <h4 class="bucket-title">学习建议</h4>
        <ul class="muted">
          <li v-for="(s, i) in analysis.result.learning_suggestions" :key="i">{{ s }}</li>
        </ul>
        <div v-if="!analysis.result.learning_suggestions.length" class="faint">无</div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.gap-page {
  min-width: 0;
}
.toolbar-card {
  margin-bottom: 14px;
}
.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 8px;
}
.form-select {
  width: 200px;
}
.form-select-job {
  width: 240px;
}
.alert-row {
  margin-bottom: 14px;
}
.gap-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.match-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  margin: 6px 0 10px;
}
.bucket-title {
  margin-top: 12px;
  margin-bottom: 8px;
  font-size: 13px;
}
.bucket-title:first-of-type {
  margin-top: 0;
}
.skills-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  min-height: 24px;
}
.improve-table {
  width: 100%;
}

@media (max-width: 900px) {
  .form-select,
  .form-select-job {
    width: 100%;
    max-width: 100%;
  }
  .toolbar :deep(.el-form-item) {
    margin-right: 0;
    width: 100%;
  }
}
</style>
