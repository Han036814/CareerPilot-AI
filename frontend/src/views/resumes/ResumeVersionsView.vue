<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  compareVersionsApi,
  getResumeApi,
  listVersionsApi,
  restoreVersionApi,
  type ResumeDetail,
  type ResumeVersionItem,
  type VersionCompareResult,
} from '@/api/resume'

const route = useRoute()
const router = useRouter()
const resumeId = Number(route.params.id)
const loading = ref(false)
const detail = ref<ResumeDetail | null>(null)
const versions = ref<ResumeVersionItem[]>([])
const left = ref<number>()
const right = ref<number>()
const compare = ref<VersionCompareResult | null>(null)

async function load() {
  loading.value = true
  try {
    const [d, v] = await Promise.all([getResumeApi(resumeId), listVersionsApi(resumeId)])
    detail.value = d.data.data
    versions.value = v.data.data
    if (versions.value.length >= 2) {
      left.value = versions.value[1].version_number
      right.value = versions.value[0].version_number
    } else if (versions.value.length === 1) {
      left.value = versions.value[0].version_number
      right.value = versions.value[0].version_number
    }
  } catch {
    ElMessage.error('无法加载版本信息')
    router.replace('/resumes')
  } finally {
    loading.value = false
  }
}

async function doCompare() {
  if (!left.value || !right.value) return
  const { data } = await compareVersionsApi(resumeId, left.value, right.value)
  compare.value = data.data
}

async function restore(v: ResumeVersionItem) {
  await ElMessageBox.confirm(
    `将恢复到 v${v.version_number} 的内容快照，并生成新的版本记录（不会删除历史版本）。`,
    '恢复历史版本',
    { type: 'warning', confirmButtonText: '恢复' },
  )
  const { data } = await restoreVersionApi(resumeId, v.version_number)
  ElMessage.success(`已恢复，当前版本 v${data.data.current_version}`)
  await load()
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>版本管理</h1>
        <p>
          {{ detail?.title }} · 当前
          <b>v{{ detail?.current_version }}</b>
          。历史版本只增不删，恢复会写入新版本。
        </p>
      </div>
      <div style="display: flex; gap: 8px">
        <el-button @click="router.push(`/resumes/${resumeId}/edit`)">返回编辑</el-button>
        <el-button type="primary" class="cp-btn-primary" @click="doCompare">对比所选版本</el-button>
      </div>
    </div>

    <div class="grid-2">
      <div class="cp-card section-card">
        <h3>历史版本</h3>
        <el-table :data="versions" style="width: 100%">
          <el-table-column label="版本" width="90">
            <template #default="{ row }">
              v{{ row.version_number }}
              <el-tag v-if="row.is_current" size="small" type="success" style="margin-left: 4px">当前</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="title" label="标题" min-width="140" />
          <el-table-column prop="change_note" label="说明" min-width="140" />
          <el-table-column prop="created_at" label="时间" min-width="160" />
          <el-table-column label="操作" width="120">
            <template #default="{ row }">
              <el-button link type="primary" :disabled="row.is_current" @click="restore(row as ResumeVersionItem)">恢复</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <div class="cp-card section-card">
        <h3>版本对比</h3>
        <div style="display: flex; gap: 10px; margin-bottom: 12px; flex-wrap: wrap">
          <el-select v-model="left" placeholder="左侧版本" style="width: 140px">
            <el-option v-for="v in versions" :key="'l'+v.version_number" :label="'v'+v.version_number" :value="v.version_number" />
          </el-select>
          <el-select v-model="right" placeholder="右侧版本" style="width: 140px">
            <el-option v-for="v in versions" :key="'r'+v.version_number" :label="'v'+v.version_number" :value="v.version_number" />
          </el-select>
          <el-button @click="doCompare">对比</el-button>
        </div>

        <el-empty v-if="!compare" description="选择两个版本后点击对比" />
        <div v-else>
          <p class="muted">
            v{{ compare.left_version }}「{{ compare.left_title }}」 ↔ v{{ compare.right_version }}「{{ compare.right_title }}」
          </p>
          <el-tag
            v-for="s in compare.changed_sections"
            :key="s"
            style="margin: 6px 6px 0 0"
            type="warning"
            effect="plain"
          >
            {{ s }}
          </el-tag>
          <el-divider />
          <div v-for="d in compare.diff_summary" :key="d.section" class="diff-block">
            <b>{{ d.section }}</b>
            <pre>{{ JSON.stringify({ left: d.left, right: d.right }, null, 2) }}</pre>
          </div>
          <p v-if="!compare.changed_sections.length" class="faint">两个版本内容一致。</p>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.diff-block {
  margin-bottom: 12px;
}
.diff-block pre {
  margin: 6px 0 0;
  padding: 10px;
  background: var(--bg);
  border-radius: 8px;
  font-size: 12px;
  overflow: auto;
  max-height: 220px;
}
</style>
