<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { favoriteJobApi, getJobApi, unfavoriteJobApi, type JobItem } from '@/api/job'
import { ElMessage } from 'element-plus'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const job = ref<JobItem | null>(null)
const loadError = ref<'not_found' | 'failed' | null>(null)

function sourceLabel(source?: string | null) {
  const src = (source || '').trim()
  if (src === 'demo') return '演示数据'
  if (src === '手动录入') return '手动录入'
  if (!src) return '—'
  return src
}

function statusLabel(status?: string | null) {
  if (status === 'active') return '在招'
  if (status === 'closed') return '已关闭'
  if (status === 'draft') return '草稿'
  return status || '—'
}

function salaryLabel(row: JobItem) {
  if (row.salary_negotiable) return row.salary_text || '面议'
  if (row.salary_min != null && row.salary_max != null) {
    return `${row.salary_min}-${row.salary_max}K`
  }
  if (row.salary_min != null) return `${row.salary_min}K 起`
  if (row.salary_max != null) return `最高 ${row.salary_max}K`
  return row.salary_text || '—'
}

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

const isNotFound = computed(() => loadError.value === 'not_found')
const isFailed = computed(() => loadError.value === 'failed')

async function load() {
  loading.value = true
  loadError.value = null
  try {
    const id = Number(route.params.id)
    const { data } = await getJobApi(id)
    job.value = data.data
  } catch (err: unknown) {
    job.value = null
    const status = (err as { response?: { status?: number } })?.response?.status
    loadError.value = status === 404 ? 'not_found' : 'failed'
    if (status !== 404) {
      ElMessage.error(errDetail(err, '岗位加载失败'))
    }
  } finally {
    loading.value = false
  }
}

async function toggleFavorite() {
  if (!job.value) return
  try {
    if (job.value.is_favorite) {
      const { data } = await unfavoriteJobApi(job.value.id)
      job.value = data.data
      ElMessage.success('已取消收藏')
    } else {
      const { data } = await favoriteJobApi(job.value.id)
      job.value = data.data
      ElMessage.success('已收藏')
    }
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '操作失败'))
  }
}

watch(
  () => route.params.id,
  () => {
    void load()
  },
)

onMounted(load)
</script>

<template>
  <div class="job-detail-page" v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>{{ job?.title || '岗位详情' }}</h1>
        <p v-if="job">
          {{
            [job.company_name, job.location || '地点未填', job.job_type]
              .filter(Boolean)
              .join(' · ')
          }}
        </p>
      </div>
      <div class="job-detail-actions">
        <el-button @click="router.push('/jobs')">返回列表</el-button>
        <el-button :disabled="!job" @click="toggleFavorite">{{ job?.is_favorite ? '取消收藏' : '收藏' }}</el-button>
        <el-button
          :disabled="!job"
          @click="
            router.push({
              path: '/applications',
              query: { jobId: job?.id, create: '1' },
            })
          "
        >
          创建投递
        </el-button>
        <el-button
          type="primary"
          class="cp-btn-primary"
          :disabled="!job"
          @click="router.push({ path: '/match', query: { jobId: job?.id } })"
        >
          去匹配
        </el-button>
      </div>
    </div>

    <div v-if="!job && !loading && isNotFound" class="empty job-detail-empty">
      <h4>岗位不存在或无权访问</h4>
      <button class="btn btn-outline btn-sm" type="button" @click="router.push('/jobs')">返回岗位列表</button>
    </div>

    <div v-else-if="!job && !loading && isFailed" class="empty job-detail-empty">
      <h4>岗位加载失败</h4>
      <p>网络或服务异常，请稍后重试。</p>
      <button class="btn btn-primary btn-sm" type="button" @click="load">重试</button>
    </div>

    <div v-if="job" class="grid-2">
      <div class="cp-card section-card">
        <h3>基本信息</h3>
        <ul class="muted job-info-list">
          <li>行业：{{ job.industry || '—' }}</li>
          <li>学历：{{ job.education_requirement || '—' }}</li>
          <li>年限：{{ job.years_text || (job.years_min != null ? `${job.years_min}+年` : '—') }}</li>
          <li>薪资：{{ salaryLabel(job) }}</li>
          <li>来源：{{ sourceLabel(job.source) }}</li>
          <li>状态：{{ statusLabel(job.status) }}</li>
        </ul>
        <h3 class="job-block-title">必需技能</h3>
        <div>
          <el-tag v-for="s in job.required_skills" :key="s" class="job-skill-tag">{{ s }}</el-tag>
          <span v-if="!job.required_skills.length" class="faint">未填写</span>
        </div>
        <h3 class="job-block-title">加分技能</h3>
        <div>
          <el-tag v-for="s in job.nice_to_have_skills" :key="'n' + s" type="info" class="job-skill-tag">{{ s }}</el-tag>
          <span v-if="!job.nice_to_have_skills.length" class="faint">未填写</span>
        </div>
      </div>
      <div class="cp-card section-card">
        <h3>岗位描述</h3>
        <p class="muted job-pre">{{ job.description || '—' }}</p>
        <h3>岗位职责</h3>
        <p class="muted job-pre">{{ job.responsibilities || '—' }}</p>
        <h3>任职要求</h3>
        <p class="muted job-pre">{{ job.requirements || '—' }}</p>
        <h3 v-if="job.raw_jd_text">原始 JD</h3>
        <p v-if="job.raw_jd_text" class="faint job-pre job-raw">{{ job.raw_jd_text }}</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.job-detail-page {
  min-width: 0;
}
.job-detail-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.job-detail-empty {
  padding: 36px 16px;
}
.job-info-list {
  line-height: 2;
  padding-left: 0;
  list-style: none;
  margin: 0;
}
.job-block-title {
  margin-top: 18px;
}
.job-skill-tag {
  margin: 4px;
}
.job-pre {
  white-space: pre-wrap;
  word-break: break-word;
}
.job-raw {
  font-size: 12.5px;
}

@media (max-width: 768px) {
  .grid-2 {
    display: flex;
    flex-direction: column;
  }
}
</style>
