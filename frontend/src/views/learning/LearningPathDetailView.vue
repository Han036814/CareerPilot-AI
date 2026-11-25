<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  getPathApi,
  pausePathApi,
  replanPathApi,
  resumePathApi,
  type LearningPathDetail,
} from '@/api/learning'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const detail = ref<LearningPathDetail | null>(null)

async function load() {
  loading.value = true
  try {
    const { data } = await getPathApi(Number(route.params.id))
    detail.value = data.data
  } finally {
    loading.value = false
  }
}

async function pause() {
  const { data } = await pausePathApi(Number(route.params.id))
  ElMessage.success('已暂停')
  if (detail.value) Object.assign(detail.value, data.data)
}

async function resume() {
  const { data } = await resumePathApi(Number(route.params.id))
  ElMessage.success('已继续')
  if (detail.value) Object.assign(detail.value, data.data)
}

async function replan() {
  loading.value = true
  try {
    const { data } = await replanPathApi(Number(route.params.id))
    detail.value = data.data
    ElMessage.success('已重新规划，进度已重算')
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>{{ detail?.name || '路线详情' }}</h1>
        <p v-if="detail">
          {{ detail.status }} · 进度 {{ detail.completed_tasks }}/{{ detail.total_tasks }}（{{ detail.progress_percent }}%）
          · 跳过不计入完成
        </p>
      </div>
      <div style="display: flex; gap: 8px; flex-wrap: wrap">
        <el-button @click="router.push('/learning')">返回</el-button>
        <el-button v-if="detail?.status !== 'paused'" @click="pause">暂停</el-button>
        <el-button v-else @click="resume">继续</el-button>
        <el-button @click="replan">重新规划</el-button>
      </div>
    </div>

    <el-alert
      v-if="detail"
      :title="detail.disclaimer"
      type="warning"
      :closable="false"
      show-icon
      style="margin-bottom: 14px"
    />

    <div class="cp-card section-card" v-if="detail">
      <el-empty v-if="!detail.tasks.length" description="暂无任务" />
      <el-table v-else :data="detail.tasks" stripe>
        <el-table-column prop="sort_order" label="#" width="50" />
        <el-table-column prop="title" label="任务" min-width="160" />
        <el-table-column prop="skill_name" label="技能" width="110" />
        <el-table-column prop="priority" label="优先级" width="80" />
        <el-table-column prop="status" label="状态" width="100" />
        <el-table-column prop="estimated_minutes" label="预计分钟" width="100" />
        <el-table-column label="前置" width="100">
          <template #default="{ row }">{{ (row as { depends_on_task_ids: number[] }).depends_on_task_ids.length || '—' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="100">
          <template #default="{ row }">
            <el-button link type="primary" @click="router.push(`/learning/tasks/${(row as { id: number }).id}`)">详情</el-button>
          </template>
        </el-table-column>
      </el-table>
      <p v-if="detail.dependency_warnings?.length" class="faint" style="margin-top: 10px">
        依赖提示：{{ detail.dependency_warnings.join('；') }}
      </p>
    </div>
  </div>
</template>
