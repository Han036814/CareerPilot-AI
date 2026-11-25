<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { createGapAnalysisApi, type GapAnalysisOut } from '@/api/skill'
import { listResumesApi, type ResumeListItem } from '@/api/resume'
import { listJobsApi, type JobItem } from '@/api/job'
import { createPathApi } from '@/api/learning'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const resumes = ref<ResumeListItem[]>([])
const jobs = ref<JobItem[]>([])
const resumeId = ref<number | undefined>()
const jobId = ref<number | undefined>()
const analysis = ref<GapAnalysisOut | null>(null)

async function init() {
  const [r, j] = await Promise.all([listResumesApi(), listJobsApi({ page: 1, page_size: 50 })])
  resumes.value = r.data.data
  jobs.value = j.data.data.items
  resumeId.value = route.query.resumeId ? Number(route.query.resumeId) : resumes.value[0]?.id
  jobId.value = route.query.jobId ? Number(route.query.jobId) : jobs.value[0]?.id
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
  } finally {
    loading.value = false
  }
}

async function createPath() {
  if (!analysis.value) return
  const { data } = await createPathApi({
    resume_id: analysis.value.resume_id,
    job_id: analysis.value.job_id,
    gap_analysis_id: analysis.value.id,
    name: '基于差距的学习路线',
  })
  ElMessage.success(data.data.disclaimer)
  router.push(`/learning/${data.data.id}`)
}

onMounted(init)
</script>

<template>
  <div v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>技能差距分析</h1>
        <p>复用 Phase 3 rule-match-v1；本页仅增加分类与优先级，不修改匹配算法。</p>
      </div>
      <el-button @click="router.push('/skills')">返回画像</el-button>
    </div>

    <div class="cp-card section-card" style="margin-bottom: 14px">
      <el-form :inline="true">
        <el-form-item label="简历">
          <el-select v-model="resumeId" style="width: 200px">
            <el-option v-for="r in resumes" :key="r.id" :label="r.title" :value="r.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="岗位">
          <el-select v-model="jobId" filterable style="width: 240px">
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
      style="margin-bottom: 14px"
    />

    <el-empty v-if="!analysis" description="选择简历与岗位后开始分析" />

    <div v-if="analysis" class="grid-2">
      <div class="cp-card section-card">
        <h3>A. 已体现 · B. 待提升</h3>
        <p class="faint">匹配分 {{ analysis.result.match_total_score }} · {{ analysis.result.match_algorithm_version }} · match #{{ analysis.match_id }}</p>
        <h4>已体现</h4>
        <el-tag v-for="s in analysis.result.evidenced" :key="'e'+s.canonical" type="success" style="margin: 3px">{{ s.skill }}</el-tag>
        <h4 style="margin-top: 12px">待提升</h4>
        <el-table :data="analysis.result.to_improve" size="small">
          <el-table-column prop="skill" label="技能" width="120" />
          <el-table-column prop="priority" label="优先级" width="80" />
          <el-table-column prop="priority_reason" label="原因" min-width="180" />
          <el-table-column prop="why_learn" label="为何学习" min-width="180" show-overflow-tooltip />
        </el-table>
      </div>
      <div class="cp-card section-card">
        <h3>C. 信息不足 · D. 用户确认</h3>
        <el-tag v-for="s in analysis.result.insufficient" :key="'i'+s.canonical" type="warning" style="margin: 3px">{{ s.skill }}</el-tag>
        <div v-if="!analysis.result.insufficient.length" class="faint">无</div>
        <h4 style="margin-top: 12px">用户已确认</h4>
        <el-tag v-for="s in analysis.result.user_confirmed" :key="'c'+s.canonical" type="info" style="margin: 3px">{{ s.skill }}</el-tag>
        <h4 style="margin-top: 12px">学习建议</h4>
        <ul class="muted">
          <li v-for="(s, i) in analysis.result.learning_suggestions" :key="i">{{ s }}</li>
        </ul>
      </div>
    </div>
  </div>
</template>
