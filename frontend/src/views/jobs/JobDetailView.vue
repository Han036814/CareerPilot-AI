<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { favoriteJobApi, getJobApi, unfavoriteJobApi, type JobItem } from '@/api/job'
import { ElMessage } from 'element-plus'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const job = ref<JobItem | null>(null)

async function load() {
  loading.value = true
  try {
    const id = Number(route.params.id)
    const { data } = await getJobApi(id)
    job.value = data.data
  } finally {
    loading.value = false
  }
}

async function toggleFavorite() {
  if (!job.value) return
  if (job.value.is_favorite) {
    const { data } = await unfavoriteJobApi(job.value.id)
    job.value = data.data
    ElMessage.success('已取消收藏')
  } else {
    const { data } = await favoriteJobApi(job.value.id)
    job.value = data.data
    ElMessage.success('已收藏')
  }
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>{{ job?.title || '岗位详情' }}</h1>
        <p>{{ job?.company_name }} · {{ job?.location || '地点未填' }} · {{ job?.job_type }}</p>
      </div>
      <div style="display: flex; gap: 8px">
        <el-button @click="router.push('/jobs')">返回列表</el-button>
        <el-button @click="toggleFavorite">{{ job?.is_favorite ? '取消收藏' : '收藏' }}</el-button>
        <el-button
          @click="
            router.push({
              path: '/applications',
              query: { jobId: job?.id, create: '1' },
            })
          "
        >
          创建投递
        </el-button>
        <el-button type="primary" class="cp-btn-primary" @click="router.push({ path: '/match', query: { jobId: job?.id } })">
          去匹配
        </el-button>
      </div>
    </div>

    <el-empty v-if="!job && !loading" description="岗位不存在或无权访问" />

    <div v-if="job" class="grid-2">
      <div class="cp-card section-card">
        <h3>基本信息</h3>
        <ul class="muted" style="line-height: 2; padding-left: 0; list-style: none; margin: 0">
          <li>行业：{{ job.industry || '—' }}</li>
          <li>学历：{{ job.education_requirement || '—' }}</li>
          <li>年限：{{ job.years_text || (job.years_min != null ? `${job.years_min}+年` : '—') }}</li>
          <li>
            薪资：
            <template v-if="job.salary_negotiable">{{ job.salary_text || '面议' }}</template>
            <template v-else-if="job.salary_min != null || job.salary_max != null">
              {{ job.salary_min ?? '?' }}-{{ job.salary_max ?? '?' }}K
              <span v-if="job.salary_text" class="faint">（{{ job.salary_text }}）</span>
            </template>
            <template v-else>{{ job.salary_text || '—' }}</template>
          </li>
          <li>来源：{{ job.source || '—' }}</li>
          <li>状态：{{ job.status }}</li>
        </ul>
        <h3 style="margin-top: 18px">必需技能</h3>
        <div>
          <el-tag v-for="s in job.required_skills" :key="s" style="margin: 4px">{{ s }}</el-tag>
          <span v-if="!job.required_skills.length" class="faint">未填写</span>
        </div>
        <h3 style="margin-top: 18px">加分技能</h3>
        <div>
          <el-tag v-for="s in job.nice_to_have_skills" :key="'n' + s" type="info" style="margin: 4px">{{ s }}</el-tag>
          <span v-if="!job.nice_to_have_skills.length" class="faint">未填写</span>
        </div>
      </div>
      <div class="cp-card section-card">
        <h3>岗位描述</h3>
        <p class="muted" style="white-space: pre-wrap">{{ job.description || '—' }}</p>
        <h3>岗位职责</h3>
        <p class="muted" style="white-space: pre-wrap">{{ job.responsibilities || '—' }}</p>
        <h3>任职要求</h3>
        <p class="muted" style="white-space: pre-wrap">{{ job.requirements || '—' }}</p>
        <h3 v-if="job.raw_jd_text">原始 JD</h3>
        <p v-if="job.raw_jd_text" class="faint" style="white-space: pre-wrap; font-size: 12.5px">{{ job.raw_jd_text }}</p>
      </div>
    </div>
  </div>
</template>
