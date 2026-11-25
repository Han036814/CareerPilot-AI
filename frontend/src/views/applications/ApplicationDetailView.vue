<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  STATUS_LABELS,
  applicationHistoryApi,
  getApplicationApi,
  patchApplicationStatusApi,
  type ApplicationItem,
  type StatusHistoryItem,
} from '@/api/application'
import { ElMessage } from 'element-plus'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const item = ref<ApplicationItem | null>(null)
const history = ref<StatusHistoryItem[]>([])
const nextStatus = ref('')

async function load() {
  loading.value = true
  try {
    const id = Number(route.params.id)
    const [a, h] = await Promise.all([getApplicationApi(id), applicationHistoryApi(id)])
    item.value = a.data.data
    history.value = h.data.data
    nextStatus.value = a.data.data.status
  } finally {
    loading.value = false
  }
}

async function updateStatus() {
  if (!item.value) return
  const { data } = await patchApplicationStatusApi(item.value.id, nextStatus.value)
  item.value = data.data
  ElMessage.success('状态已更新')
  await load()
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>{{ item?.job_title || '投递详情' }}</h1>
        <p>{{ item?.company_name }} · {{ STATUS_LABELS[item?.status || ''] || item?.status }}</p>
      </div>
      <el-button @click="router.push('/applications')">返回</el-button>
    </div>
    <el-empty v-if="!item && !loading" description="记录不存在或无权访问" />
    <div v-if="item" class="grid-2">
      <div class="cp-card section-card">
        <h3>基本信息</h3>
        <ul class="muted" style="list-style: none; padding: 0; line-height: 2">
          <li>地点：{{ item.location || '—' }}</li>
          <li>薪资：{{ item.salary_text || '—' }}</li>
          <li>渠道：{{ item.channel || '—' }}</li>
          <li>投递日：{{ item.apply_date || '—' }}</li>
          <li>简历 ID：{{ item.resume_id || '—' }}</li>
          <li>岗位 ID：{{ item.job_id || '—' }}</li>
          <li>备注：{{ item.notes || '—' }}</li>
        </ul>
        <div style="display: flex; gap: 8px; margin-top: 12px">
          <el-select v-model="nextStatus" style="width: 180px">
            <el-option v-for="(lab, key) in STATUS_LABELS" :key="key" :label="lab" :value="key" />
          </el-select>
          <el-button type="primary" class="cp-btn-primary" @click="updateStatus">更新状态</el-button>
        </div>
      </div>
      <div class="cp-card section-card">
        <h3>状态历史</h3>
        <el-timeline>
          <el-timeline-item v-for="h in history" :key="h.id" :timestamp="new Date(h.created_at).toLocaleString()">
            {{ h.from_status || '（新建）' }} → {{ STATUS_LABELS[h.to_status] || h.to_status }}
            <span v-if="h.note" class="faint"> · {{ h.note }}</span>
          </el-timeline-item>
        </el-timeline>
      </div>
    </div>
  </div>
</template>
