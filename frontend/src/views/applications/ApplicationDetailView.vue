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
const loadError = ref<'not_found' | 'failed' | null>(null)
const item = ref<ApplicationItem | null>(null)
const history = ref<StatusHistoryItem[]>([])
const nextStatus = ref('')
const statusNote = ref('')
const updating = ref(false)

function fromLabel(h: StatusHistoryItem) {
  if (h.from_status == null || h.from_status === '') return '新建'
  return STATUS_LABELS[h.from_status] || h.from_status
}

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

async function load() {
  loading.value = true
  loadError.value = null
  try {
    const id = Number(route.params.id)
    const [a, h] = await Promise.all([getApplicationApi(id), applicationHistoryApi(id)])
    item.value = a.data.data
    history.value = h.data.data
    nextStatus.value = a.data.data.status
  } catch (err: unknown) {
    item.value = null
    history.value = []
    const status = (err as { response?: { status?: number } })?.response?.status
    loadError.value = status === 404 ? 'not_found' : 'failed'
    ElMessage.error(errDetail(err, status === 404 ? '记录不存在或无权访问' : '加载失败'))
  } finally {
    loading.value = false
  }
}

async function updateStatus() {
  if (!item.value) return
  if (nextStatus.value === item.value.status) {
    ElMessage.info('当前已是该状态')
    return
  }
  updating.value = true
  try {
    const { data } = await patchApplicationStatusApi(
      item.value.id,
      nextStatus.value,
      statusNote.value.trim() || undefined,
    )
    item.value = data.data
    ElMessage.success(`已更新为「${STATUS_LABELS[nextStatus.value] || nextStatus.value}」`)
    statusNote.value = ''
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '状态更新失败'))
  } finally {
    updating.value = false
  }
}

onMounted(load)
</script>

<template>
  <div v-loading="loading" class="app-detail-page">
    <div class="page-hero">
      <div>
        <h1>{{ item?.job_title || '投递详情' }}</h1>
        <p v-if="item">{{ item.company_name }} · {{ STATUS_LABELS[item.status] || item.status }}</p>
      </div>
      <el-button @click="router.push('/applications')">返回</el-button>
    </div>

    <div v-if="!item && !loading && loadError === 'not_found'" class="empty detail-empty">
      <h4>记录不存在或无权访问</h4>
      <button class="btn btn-outline btn-sm" type="button" @click="router.push('/applications')">返回列表</button>
    </div>

    <div v-else-if="!item && !loading && loadError === 'failed'" class="empty detail-empty">
      <h4>加载失败</h4>
      <p>网络或服务异常，请稍后重试。</p>
      <button class="btn btn-primary btn-sm" type="button" @click="load">重试</button>
    </div>

    <div v-if="item" class="grid-2">
      <div class="cp-card section-card">
        <h3>基本信息</h3>
        <ul class="muted detail-list">
          <li>地点：{{ item.location || '—' }}</li>
          <li>薪资：{{ item.salary_text || '—' }}</li>
          <li>渠道：{{ item.channel || '—' }}</li>
          <li>投递日：{{ item.apply_date || '—' }}</li>
          <li class="link-row">
            <span>{{ item.job_id ? '已关联岗位' : '未关联岗位' }}</span>
            <button
              v-if="item.job_id"
              class="btn btn-outline btn-sm"
              type="button"
              @click="router.push(`/jobs/${item.job_id}`)"
            >
              查看岗位
            </button>
          </li>
          <li class="link-row">
            <span>{{ item.resume_id ? '已关联简历' : '未关联简历' }}</span>
            <button
              v-if="item.resume_id"
              class="btn btn-outline btn-sm"
              type="button"
              @click="router.push('/resumes')"
            >
              到简历中心查看
            </button>
          </li>
          <li>备注：{{ item.notes || '—' }}</li>
        </ul>
        <div class="status-actions">
          <el-select v-model="nextStatus" class="status-select">
            <el-option v-for="(lab, key) in STATUS_LABELS" :key="key" :label="lab" :value="key" />
          </el-select>
          <el-input
            v-model="statusNote"
            class="status-note"
            placeholder="可选：变更原因"
            clearable
          />
          <el-button type="primary" class="cp-btn-primary" :loading="updating" @click="updateStatus">
            更新状态
          </el-button>
        </div>
      </div>
      <div class="cp-card section-card">
        <h3>状态历史</h3>
        <div v-if="!history.length" class="faint tiny history-empty">暂无状态变更记录</div>
        <el-timeline v-else>
          <el-timeline-item
            v-for="h in history"
            :key="h.id"
            :timestamp="new Date(h.created_at).toLocaleString()"
          >
            {{ fromLabel(h) }} → {{ STATUS_LABELS[h.to_status] || h.to_status }}
            <span v-if="h.note" class="faint"> · {{ h.note }}</span>
          </el-timeline-item>
        </el-timeline>
      </div>
    </div>
  </div>
</template>

<style scoped>
.app-detail-page {
  min-width: 0;
}
.detail-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 28px 16px;
}
.detail-list {
  list-style: none;
  padding: 0;
  margin: 0;
  line-height: 2;
}
.link-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.status-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
  align-items: center;
}
.status-select {
  width: 180px;
}
.status-note {
  flex: 1 1 160px;
  min-width: 140px;
  max-width: 280px;
}
.history-empty {
  padding: 12px 0;
}

@media (max-width: 768px) {
  .grid-2 {
    display: flex;
    flex-direction: column;
  }
  .status-select {
    width: 100%;
  }
  .status-note {
    max-width: none;
    width: 100%;
  }
}
</style>
