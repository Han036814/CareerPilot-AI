<script setup lang="ts">
import { onActivated, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  getPathApi,
  pausePathApi,
  replanPathApi,
  resumePathApi,
  type LearningPathDetail,
  type LearningTask,
} from '@/api/learning'
import { useTaskBadgeStore } from '@/stores/taskBadge'

defineOptions({ name: 'LearningPathDetailView' })

function pathStatusLabel(status?: string | null) {
  const map: Record<string, string> = {
    pending: '待开始',
    in_progress: '进行中',
    paused: '已暂停',
    completed: '已完成',
  }
  const key = (status || '').trim()
  return map[key] || key || '—'
}

function intensityLabel(intensity?: string | null) {
  const map: Record<string, string> = {
    light: '轻松',
    medium: '适中',
    intense: '加强',
  }
  const key = (intensity || '').trim()
  return map[key] || key || '—'
}

function planSourceLabel(source?: string | null) {
  const map: Record<string, string> = {
    rule: '规则生成',
    demo: '演示数据',
    llm: '大模型生成',
  }
  const key = (source || '').trim()
  return map[key] || key || '—'
}

function taskStatusLabel(status?: string | null) {
  const map: Record<string, string> = {
    pending: '待开始',
    in_progress: '进行中',
    completed: '已完成',
    skipped: '已跳过',
  }
  const key = (status || '').trim()
  return map[key] || key || '—'
}

function priorityLabel(priority?: string | null) {
  const map: Record<string, string> = {
    high: '高',
    medium: '中',
    low: '低',
  }
  const key = (priority || '').trim()
  return map[key] || key || '—'
}

function fmtPercent(v: number | null | undefined) {
  if (v == null || Number.isNaN(Number(v))) return '0'
  return Number(v).toFixed(0)
}

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

const route = useRoute()
const router = useRouter()
const taskBadge = useTaskBadgeStore()
const loading = ref(false)
const loadError = ref<'not_found' | 'failed' | null>(null)
const isNarrow = ref(false)
const detail = ref<LearningPathDetail | null>(null)

let media: MediaQueryList | null = null

function onMediaChange(e: MediaQueryListEvent | MediaQueryList) {
  isNarrow.value = e.matches
}

async function load() {
  loading.value = true
  loadError.value = null
  try {
    const { data } = await getPathApi(Number(route.params.id))
    detail.value = data.data
  } catch (err: unknown) {
    detail.value = null
    const status = (err as { response?: { status?: number } })?.response?.status
    loadError.value = status === 404 ? 'not_found' : 'failed'
    ElMessage.error(errDetail(err, status === 404 ? '路线不存在' : '学习路线加载失败'))
  } finally {
    loading.value = false
  }
}

async function pause() {
  if (!detail.value) return
  try {
    const { data } = await pausePathApi(Number(route.params.id))
    ElMessage.success('已暂停')
    Object.assign(detail.value, data.data)
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '暂停失败'))
  }
}

async function resume() {
  if (!detail.value) return
  try {
    const { data } = await resumePathApi(Number(route.params.id))
    ElMessage.success('已继续')
    Object.assign(detail.value, data.data)
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '继续失败'))
  }
}

async function replan() {
  if (!detail.value) return
  try {
    await ElMessageBox.confirm(
      '重新规划会按当前差距重算任务与进度，可能覆盖当前任务状态，确认继续？',
      '重新规划',
      { type: 'warning' },
    )
  } catch {
    return
  }
  loading.value = true
  try {
    const { data } = await replanPathApi(Number(route.params.id))
    detail.value = data.data
    if (route.name === 'learning-detail') {
      ElMessage.success('已重新规划，进度已重算')
    } else {
      taskBadge.markDone('learning')
    }
  } catch (err: unknown) {
    if (route.name === 'learning-detail') {
      ElMessage.error(errDetail(err, '重新规划失败'))
    }
  } finally {
    loading.value = false
  }
}

watch(
  () => Number(route.params.id),
  (id, prev) => {
    if (!Number.isFinite(id) || id <= 0 || id === prev) return
    void load()
  },
)

onActivated(() => {
  taskBadge.clear('learning')
})

onMounted(() => {
  media = window.matchMedia('(max-width: 900px)')
  onMediaChange(media)
  media.addEventListener('change', onMediaChange)
  void load()
})

onBeforeUnmount(() => {
  media?.removeEventListener('change', onMediaChange)
  media = null
})
</script>

<template>
  <div v-loading="loading" class="path-detail-page">
    <div class="page-hero">
      <div>
        <h1>{{ detail?.name || '路线详情' }}</h1>
        <p v-if="detail">
          {{ pathStatusLabel(detail.status) }} · 进度 {{ detail.completed_tasks }}/{{ detail.total_tasks }}（{{ fmtPercent(detail.progress_percent) }}%）
          · 跳过不计入完成
        </p>
        <p v-if="detail?.status === 'paused'" class="faint pause-hint">已暂停，学习进度不再累计</p>
      </div>
      <div class="hero-actions">
        <el-button @click="router.push('/learning')">返回</el-button>
        <el-button v-if="detail && detail.status !== 'paused'" @click="pause">暂停</el-button>
        <el-button v-else-if="detail && detail.status === 'paused'" @click="resume">继续</el-button>
        <el-button v-if="detail" @click="replan">重新规划</el-button>
      </div>
    </div>

    <div v-if="!detail && !loading && loadError === 'not_found'" class="empty detail-empty">
      <h4>路线不存在</h4>
      <button class="btn btn-outline btn-sm" type="button" @click="router.push('/learning')">返回列表</button>
    </div>

    <div v-else-if="!detail && !loading && loadError === 'failed'" class="empty detail-empty">
      <h4>加载失败</h4>
      <button class="btn btn-primary btn-sm" type="button" @click="load">重试</button>
    </div>

    <el-alert
      v-if="detail"
      :title="detail.disclaimer"
      type="warning"
      :closable="false"
      show-icon
      class="alert-row"
    />

    <div class="cp-card section-card" v-if="detail">
      <el-empty v-if="!loading && !detail.tasks.length" description="暂无任务" />
      <el-table v-else-if="detail.tasks.length" :data="detail.tasks" stripe>
        <el-table-column prop="sort_order" label="#" width="50" />
        <el-table-column prop="title" label="任务" min-width="160" />
        <el-table-column v-if="!isNarrow" prop="skill_name" label="技能" width="110" />
        <el-table-column label="优先级" width="80">
          <template #default="{ row }">{{ priorityLabel((row as LearningTask).priority) }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">{{ taskStatusLabel((row as LearningTask).status) }}</template>
        </el-table-column>
        <el-table-column v-if="!isNarrow" label="预计分钟" width="120">
          <template #default="{ row }">
            <div>{{ (row as LearningTask).estimated_minutes }}′</div>
            <div
              v-if="(row as LearningTask).actual_minutes && (row as LearningTask).actual_minutes! > 0"
              class="tiny faint"
            >
              实际 {{ (row as LearningTask).actual_minutes }}′
            </div>
          </template>
        </el-table-column>
        <el-table-column v-if="!isNarrow" label="前置" width="100">
          <template #default="{ row }">
            {{ (row as LearningTask).depends_on_task_ids.length || '—' }}
          </template>
        </el-table-column>
        <el-table-column label="操作" :width="isNarrow ? 90 : 100" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="router.push(`/learning/tasks/${(row as LearningTask).id}`)">详情</el-button>
          </template>
        </el-table-column>
      </el-table>
      <p v-if="detail.dependency_warnings?.length" class="faint dep-warn">
        依赖提示：{{ detail.dependency_warnings.join('；') }}
      </p>
    </div>
  </div>
</template>

<style scoped>
.path-detail-page {
  min-width: 0;
}
.hero-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.alert-row {
  margin-bottom: 14px;
}
.pause-hint {
  margin-top: 4px;
}
.detail-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 28px 16px;
}
.dep-warn {
  margin-top: 10px;
}
</style>
