<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  addTaskRecordApi,
  completeTaskApi,
  getPathApi,
  getTaskApi,
  skipTaskApi,
  startTaskApi,
  type LearningTask,
} from '@/api/learning'

type TaskResource = { name?: string; url?: string | null; [key: string]: unknown }
type TaskDetail = LearningTask & { resources?: TaskResource[] }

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

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

function isHttpUrl(url?: string | null) {
  const u = (url || '').trim()
  return u.startsWith('http://') || u.startsWith('https://')
}

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const loadError = ref<'not_found' | 'failed' | null>(null)
const task = ref<TaskDetail | null>(null)
const depLabels = ref<string[]>([])
const minutes = ref(30)
const notes = ref('')
const practiceUrl = ref('')

const taskResources = computed(() => task.value?.resources || [])

async function resolveDeps(row: TaskDetail) {
  const ids = row.depends_on_task_ids || []
  if (!ids.length) {
    depLabels.value = []
    return
  }
  try {
    const { data } = await getPathApi(row.path_id)
    const map = new Map(data.data.tasks.map((t) => [t.id, `#${t.sort_order} ${t.title}`]))
    depLabels.value = ids.map((id) => map.get(id) || `#${id}（已删除）`)
  } catch {
    depLabels.value = ids.map((id) => `#${id}（已删除）`)
  }
}

async function load() {
  loading.value = true
  loadError.value = null
  try {
    const { data } = await getTaskApi(Number(route.params.id))
    task.value = data.data as TaskDetail
    notes.value = data.data.notes || ''
    await resolveDeps(task.value)
  } catch (err: unknown) {
    task.value = null
    depLabels.value = []
    const status = (err as { response?: { status?: number } })?.response?.status
    loadError.value = status === 404 ? 'not_found' : 'failed'
    ElMessage.error(errDetail(err, status === 404 ? '任务不存在' : '加载失败'))
  } finally {
    loading.value = false
  }
}

async function start() {
  if (!task.value) return
  try {
    const { data } = await startTaskApi(Number(route.params.id))
    task.value = data.data as TaskDetail
    ElMessage.success('已开始（技能可变为学习中，不会自动确认掌握）')
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '开始失败'))
  }
}

async function complete() {
  if (!task.value) return
  try {
    await ElMessageBox.confirm('完成后任务计入已完成数并可能改变路线进度，确认完成？', '标记完成', {
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    const { data } = await completeTaskApi(Number(route.params.id))
    task.value = data.data.task as TaskDetail
    ElMessage.warning(data.data.confirm_skill_hint)
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '标记完成失败'))
  }
}

async function skip() {
  if (!task.value) return
  try {
    await ElMessageBox.confirm('跳过不计入完成数，也不增加累计时长，确认跳过？', '跳过任务', {
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    const { data } = await skipTaskApi(Number(route.params.id))
    task.value = data.data.task as TaskDetail
    ElMessage.info(data.data.confirm_skill_hint)
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '跳过失败'))
  }
}

async function saveRecord() {
  if (!task.value) return
  const url = practiceUrl.value.trim()
  if (url && !isHttpUrl(url)) {
    ElMessage.warning('实践链接需以 http/https 开头')
    return
  }
  try {
    await addTaskRecordApi(Number(route.params.id), {
      duration_minutes: minutes.value,
      notes: notes.value,
      practice_url: url || undefined,
    })
    ElMessage.success('学习记录已保存')
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '保存记录失败'))
  }
}

onMounted(load)
</script>

<template>
  <div v-loading="loading" class="task-page">
    <div class="page-hero">
      <div>
        <h1>{{ task?.title || '任务详情' }}</h1>
        <p v-if="task">
          {{ task.skill_name }} · {{ taskStatusLabel(task.status) }} · 优先级 {{ priorityLabel(task.priority) }}
        </p>
        <p v-if="task" class="faint meta-row">
          预计 {{ task.estimated_minutes }} 分钟 ·
          {{ task.actual_minutes > 0 ? `实际 ${task.actual_minutes} 分钟` : '尚未记录时长' }}
        </p>
      </div>
      <div class="hero-actions">
        <el-button @click="router.push(task ? `/learning/${task.path_id}` : '/learning')">返回路线</el-button>
        <el-button
          v-if="task && (task.status === 'pending' || task.status === 'in_progress')"
          type="primary"
          class="cp-btn-primary"
          @click="start"
        >
          开始
        </el-button>
        <el-button
          v-if="task && task.status !== 'completed' && task.status !== 'skipped'"
          @click="complete"
        >
          标记完成
        </el-button>
        <el-button
          v-if="task && task.status !== 'completed' && task.status !== 'skipped'"
          @click="skip"
        >
          跳过
        </el-button>
      </div>
    </div>

    <div v-if="!task && !loading && loadError === 'not_found'" class="empty task-empty">
      <h4>任务不存在</h4>
      <button class="btn btn-outline btn-sm" type="button" @click="router.push('/learning')">返回路线</button>
    </div>

    <div v-else-if="!task && !loading && loadError === 'failed'" class="empty task-empty">
      <h4>加载失败</h4>
      <button class="btn btn-primary btn-sm" type="button" @click="load">重试</button>
    </div>

    <div class="grid-2" v-if="task">
      <div class="cp-card section-card">
        <h3>学习目标</h3>
        <p>{{ task.learning_goal || '—' }}</p>
        <h3>说明</h3>
        <p class="desc-text">{{ task.description || '—' }}</p>
        <h3>完成条件</h3>
        <p>{{ task.completion_criteria || '—' }}</p>
        <h3>前置依赖</h3>
        <p v-if="!task.depends_on_task_ids.length" class="faint">无前置依赖</p>
        <ul v-else class="dep-list muted">
          <li v-for="(lab, i) in depLabels" :key="i">{{ lab }}</li>
        </ul>
        <h3>关联资源</h3>
        <ul v-if="taskResources.length" class="res-list">
          <li v-for="(r, i) in taskResources" :key="i">
            <a
              v-if="isHttpUrl(r.url)"
              :href="r.url!"
              target="_blank"
              rel="noopener"
            >{{ r.name || r.url }}</a>
            <span v-else>{{ r.name || '未命名资源' }}</span>
          </li>
        </ul>
        <div v-else class="faint res-empty">
          暂无关联资源
          <el-button link type="primary" @click="router.push('/learning/resources')">去学习资源页</el-button>
        </div>
      </div>
      <div class="cp-card section-card">
        <h3>记录学习</h3>
        <el-form label-width="100px">
          <el-form-item label="时长(分)"><el-input-number v-model="minutes" :min="1" :max="720" /></el-form-item>
          <el-form-item label="笔记"><el-input v-model="notes" type="textarea" :rows="4" /></el-form-item>
          <el-form-item label="实践链接"><el-input v-model="practiceUrl" placeholder="https://..." /></el-form-item>
          <el-button type="primary" class="cp-btn-primary" @click="saveRecord">保存记录</el-button>
        </el-form>
        <el-alert
          class="hint-row"
          title="完成后不会自动标记技能为已掌握，请到技能画像主动确认。"
          type="info"
          :closable="false"
          show-icon
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.task-page {
  min-width: 0;
}
.hero-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.meta-row {
  margin-top: 4px;
}
.desc-text {
  white-space: pre-wrap;
  word-break: break-word;
}
.hint-row {
  margin-top: 14px;
}
.dep-list,
.res-list {
  margin: 0;
  padding-left: 18px;
  line-height: 1.7;
}
.res-empty {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
}
.task-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 28px 16px;
}

@media (max-width: 768px) {
  .grid-2 {
    display: flex;
    flex-direction: column;
  }
}
</style>
