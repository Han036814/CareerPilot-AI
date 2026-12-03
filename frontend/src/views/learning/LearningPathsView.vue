<script setup lang="ts">
import { computed, onActivated, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { createPathApi, deletePathApi, listPathsApi, type LearningPath } from '@/api/learning'
import { listResumesApi, type ResumeListItem } from '@/api/resume'
import { listJobsApi, type JobItem } from '@/api/job'
import { useTaskBadgeStore } from '@/stores/taskBadge'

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

function fmtPercent(v: number | null | undefined) {
  if (v == null || Number.isNaN(Number(v))) return '0'
  return Number(v).toFixed(0)
}

function progressText(row: LearningPath) {
  if (!row.total_tasks) return `0 个任务（${fmtPercent(row.progress_percent)}%）`
  return `${row.completed_tasks}/${row.total_tasks}（${fmtPercent(row.progress_percent)}%）`
}

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

const route = useRoute()
const router = useRouter()
const taskBadge = useTaskBadgeStore()
const loading = ref(false)
const loadFailed = ref(false)
const isNarrow = ref(false)
const paths = ref<LearningPath[]>([])
const dialog = ref(false)
const resumes = ref<ResumeListItem[]>([])
const jobs = ref<JobItem[]>([])
const form = ref({
  name: '',
  resume_id: undefined as number | undefined,
  job_id: undefined as number | undefined,
  daily_minutes: 60,
  intensity: 'medium',
})

let media: MediaQueryList | null = null

const listDisclaimer = computed(() => paths.value.find((p) => p.disclaimer)?.disclaimer || '')

function onMediaChange(e: MediaQueryListEvent | MediaQueryList) {
  isNarrow.value = e.matches
}

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    const { data } = await listPathsApi()
    paths.value = data.data
  } catch (err: unknown) {
    paths.value = []
    loadFailed.value = true
    ElMessage.error(errDetail(err, '学习路线加载失败'))
  } finally {
    loading.value = false
  }
}

async function openCreate() {
  dialog.value = true
  try {
    const [r, j] = await Promise.all([listResumesApi(), listJobsApi({ page: 1, page_size: 50 })])
    resumes.value = r.data.data
    jobs.value = j.data.data.items
    form.value.resume_id = resumes.value[0]?.id
    form.value.job_id = jobs.value[0]?.id
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '简历/岗位加载失败'))
  }
}

async function create() {
  if (!form.value.resume_id || !form.value.job_id) {
    ElMessage.warning('请选择简历与目标岗位')
    return
  }
  try {
    const { data } = await createPathApi({
      resume_id: form.value.resume_id,
      job_id: form.value.job_id,
      name: form.value.name || undefined,
      daily_minutes: form.value.daily_minutes,
      intensity: form.value.intensity,
    })
    dialog.value = false
    if (route.name === 'learning') {
      ElMessage.success('已生成学习路线')
      router.push(`/learning/${data.data.id}`)
    } else {
      taskBadge.markDone('learning')
    }
  } catch (err: unknown) {
    if (route.name === 'learning') {
      ElMessage.error(errDetail(err, '创建失败'))
    }
  }
}

async function remove(row: LearningPath) {
  try {
    await ElMessageBox.confirm(`删除路线「${row.name}」？`, '确认')
  } catch {
    return
  }
  try {
    await deletePathApi(row.id)
    ElMessage.success('已删除')
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '删除失败'))
  }
}

onActivated(() => {
  taskBadge.clear('learning')
})

onMounted(() => {
  taskBadge.clear('learning')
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
  <div v-loading="loading" class="paths-page">
    <div class="page-hero">
      <div>
        <h1>个性化学习路线</h1>
        <p>由规则算法根据技能差距生成学习路线；结果会标注来源，不会伪称大模型输出。</p>
      </div>
      <div class="hero-actions">
        <el-button @click="router.push('/learning/growth')">成长中心</el-button>
        <el-button @click="router.push('/learning/resources')">学习资源</el-button>
        <el-button type="primary" class="cp-btn-primary" @click="openCreate">创建路线</el-button>
      </div>
    </div>

    <el-alert
      v-if="listDisclaimer"
      :title="listDisclaimer"
      type="info"
      :closable="false"
      show-icon
      class="alert-row"
    />

    <div class="cp-card section-card">
      <div v-if="!loading && loadFailed" class="empty paths-empty">
        <h4>加载失败，请重试</h4>
        <button class="btn btn-primary btn-sm" type="button" @click="load">重试</button>
      </div>
      <el-empty v-else-if="!loading && !paths.length" description="暂无学习路线" />
      <el-table v-else-if="paths.length" :data="paths" stripe>
        <el-table-column prop="name" label="名称" min-width="160" />
        <el-table-column label="状态" width="110">
          <template #default="{ row }">{{ pathStatusLabel((row as LearningPath).status) }}</template>
        </el-table-column>
        <el-table-column label="进度" min-width="150">
          <template #default="{ row }">{{ progressText(row as LearningPath) }}</template>
        </el-table-column>
        <el-table-column v-if="!isNarrow" label="强度" width="90">
          <template #default="{ row }">{{ intensityLabel((row as LearningPath).intensity) }}</template>
        </el-table-column>
        <el-table-column v-if="!isNarrow" label="来源" width="130">
          <template #default="{ row }">{{ planSourceLabel((row as LearningPath).plan_source) }}</template>
        </el-table-column>
        <el-table-column label="操作" :width="isNarrow ? 120 : 160" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="router.push(`/learning/${(row as LearningPath).id}`)">详情</el-button>
            <el-button link type="danger" @click="remove(row as LearningPath)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="dialog" title="创建学习路线" :width="'min(520px, 94vw)'">
      <el-alert
        title="本学习路线由规则算法生成，配置 LLM_API_KEY 后可切换真实大模型。"
        type="info"
        :closable="false"
        show-icon
        class="dialog-alert"
      />
      <el-form label-width="100px">
        <el-form-item label="名称"><el-input v-model="form.name" placeholder="可选" /></el-form-item>
        <el-form-item label="简历">
          <el-select v-model="form.resume_id" class="full-select">
            <el-option v-for="r in resumes" :key="r.id" :label="r.title" :value="r.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="目标岗位">
          <el-select v-model="form.job_id" filterable class="full-select">
            <el-option v-for="j in jobs" :key="j.id" :label="j.title" :value="j.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="每日分钟">
          <el-input-number v-model="form.daily_minutes" :min="15" :max="480" />
        </el-form-item>
        <el-form-item label="强度">
          <el-select v-model="form.intensity" class="full-select">
            <el-option label="轻松" value="light" />
            <el-option label="适中" value="medium" />
            <el-option label="加强" value="intense" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" class="cp-btn-primary" @click="create">生成</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.paths-page {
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
.dialog-alert {
  margin-bottom: 12px;
}
.paths-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 28px 16px;
}
.full-select {
  width: 100%;
}
</style>
