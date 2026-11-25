<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  addTaskRecordApi,
  completeTaskApi,
  getTaskApi,
  skipTaskApi,
  startTaskApi,
  type LearningTask,
} from '@/api/learning'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const task = ref<LearningTask | null>(null)
const minutes = ref(30)
const notes = ref('')
const practiceUrl = ref('')

async function load() {
  loading.value = true
  try {
    const { data } = await getTaskApi(Number(route.params.id))
    task.value = data.data
    notes.value = data.data.notes || ''
  } finally {
    loading.value = false
  }
}

async function start() {
  const { data } = await startTaskApi(Number(route.params.id))
  task.value = data.data
  ElMessage.success('已开始（技能可变为学习中，不会自动确认掌握）')
}

async function complete() {
  const { data } = await completeTaskApi(Number(route.params.id))
  task.value = data.data.task
  ElMessage.warning(data.data.confirm_skill_hint)
}

async function skip() {
  const { data } = await skipTaskApi(Number(route.params.id))
  task.value = data.data.task
  ElMessage.info(data.data.confirm_skill_hint)
}

async function saveRecord() {
  await addTaskRecordApi(Number(route.params.id), {
    duration_minutes: minutes.value,
    notes: notes.value,
    practice_url: practiceUrl.value || undefined,
  })
  ElMessage.success('学习记录已保存')
  await load()
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>{{ task?.title || '任务详情' }}</h1>
        <p v-if="task">{{ task.skill_name }} · {{ task.status }} · 优先级 {{ task.priority }}</p>
      </div>
      <div style="display: flex; gap: 8px">
        <el-button @click="router.push(`/learning/${task?.path_id}`)">返回路线</el-button>
        <el-button v-if="task?.status === 'pending' || task?.status === 'learning'" type="primary" class="cp-btn-primary" @click="start">开始</el-button>
        <el-button v-if="task && task.status !== 'completed' && task.status !== 'skipped'" @click="complete">标记完成</el-button>
        <el-button v-if="task && task.status !== 'completed' && task.status !== 'skipped'" @click="skip">跳过</el-button>
      </div>
    </div>

    <div class="grid-2" v-if="task">
      <div class="cp-card section-card">
        <h3>学习目标</h3>
        <p>{{ task.learning_goal || '—' }}</p>
        <h3>说明</h3>
        <p style="white-space: pre-wrap">{{ task.description || '—' }}</p>
        <h3>完成条件</h3>
        <p>{{ task.completion_criteria || '—' }}</p>
        <p class="faint">前置任务 ID：{{ task.depends_on_task_ids.join(', ') || '无' }}</p>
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
          style="margin-top: 14px"
          title="完成后不会自动标记技能为已掌握，请到技能画像主动确认。"
          type="info"
          :closable="false"
          show-icon
        />
      </div>
    </div>
  </div>
</template>
