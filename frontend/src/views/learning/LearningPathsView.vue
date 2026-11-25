<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { createPathApi, deletePathApi, listPathsApi, type LearningPath } from '@/api/learning'
import { listResumesApi, type ResumeListItem } from '@/api/resume'
import { listJobsApi, type JobItem } from '@/api/job'

const router = useRouter()
const loading = ref(false)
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

async function load() {
  loading.value = true
  try {
    const { data } = await listPathsApi()
    paths.value = data.data
  } finally {
    loading.value = false
  }
}

async function openCreate() {
  const [r, j] = await Promise.all([listResumesApi(), listJobsApi({ page: 1, page_size: 50 })])
  resumes.value = r.data.data
  jobs.value = j.data.data.items
  form.value.resume_id = resumes.value[0]?.id
  form.value.job_id = jobs.value[0]?.id
  dialog.value = true
}

async function create() {
  if (!form.value.resume_id || !form.value.job_id) return
  const { data } = await createPathApi({
    resume_id: form.value.resume_id,
    job_id: form.value.job_id,
    name: form.value.name || undefined,
    daily_minutes: form.value.daily_minutes,
    intensity: form.value.intensity,
  })
  ElMessage.success(data.data.disclaimer)
  dialog.value = false
  router.push(`/learning/${data.data.id}`)
}

async function remove(row: LearningPath) {
  await ElMessageBox.confirm(`删除路线「${row.name}」？`, '确认')
  await deletePathApi(row.id)
  await load()
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>个性化学习路线</h1>
        <p>由规则算法根据技能差距生成学习路线；结果会标注来源，不会伪称大模型输出。</p>
      </div>
      <div style="display: flex; gap: 8px">
        <el-button @click="router.push('/learning/growth')">成长中心</el-button>
        <el-button @click="router.push('/learning/resources')">学习资源</el-button>
        <el-button type="primary" class="cp-btn-primary" @click="openCreate">创建路线</el-button>
      </div>
    </div>

    <div class="cp-card section-card">
      <el-empty v-if="!paths.length" description="暂无学习路线" />
      <el-table v-else :data="paths" stripe>
        <el-table-column prop="name" label="名称" min-width="160" />
        <el-table-column prop="status" label="状态" width="110" />
        <el-table-column label="进度" width="160">
          <template #default="{ row }">
            {{ (row as LearningPath).completed_tasks }}/{{ (row as LearningPath).total_tasks }}
            （{{ (row as LearningPath).progress_percent }}%）
          </template>
        </el-table-column>
        <el-table-column prop="intensity" label="强度" width="90" />
        <el-table-column prop="plan_source" label="来源" width="130" />
        <el-table-column label="操作" width="160">
          <template #default="{ row }">
            <el-button link type="primary" @click="router.push(`/learning/${(row as LearningPath).id}`)">详情</el-button>
            <el-button link type="danger" @click="remove(row as LearningPath)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="dialog" title="创建学习路线" width="520px">
      <el-alert title="本学习路线由规则算法生成，配置 LLM_API_KEY 后可切换真实大模型。" type="info" :closable="false" show-icon style="margin-bottom: 12px" />
      <el-form label-width="100px">
        <el-form-item label="名称"><el-input v-model="form.name" placeholder="可选" /></el-form-item>
        <el-form-item label="简历">
          <el-select v-model="form.resume_id" style="width: 100%">
            <el-option v-for="r in resumes" :key="r.id" :label="r.title" :value="r.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="目标岗位">
          <el-select v-model="form.job_id" filterable style="width: 100%">
            <el-option v-for="j in jobs" :key="j.id" :label="j.title" :value="j.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="每日分钟">
          <el-input-number v-model="form.daily_minutes" :min="15" :max="480" />
        </el-form-item>
        <el-form-item label="强度">
          <el-select v-model="form.intensity" style="width: 100%">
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
