<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { deleteMatchApi, listMatchesApi, type MatchRecord } from '@/api/matching'

const router = useRouter()
const loading = ref(false)
const items = ref<MatchRecord[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(10)

async function load() {
  loading.value = true
  try {
    const { data } = await listMatchesApi({ page: page.value, page_size: pageSize.value })
    items.value = data.data.items
    total.value = data.data.total
  } finally {
    loading.value = false
  }
}

async function onDelete(row: MatchRecord) {
  await ElMessageBox.confirm('确认删除该匹配历史？报告快照将不再可见。', '删除', { type: 'warning' })
  await deleteMatchApi(row.id)
  ElMessage.success('已删除')
  await load()
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>匹配历史</h1>
        <p>历史报告保存当时的算法版本、权重与简历/JD 快照；后续修改不会自动改写历史。</p>
      </div>
      <el-button type="primary" class="cp-btn-primary" @click="router.push('/match')">新建匹配</el-button>
    </div>

    <div class="cp-card section-card">
      <el-empty v-if="!items.length" description="暂无匹配记录" />
      <el-table v-else :data="items" stripe>
        <el-table-column prop="resume_title" label="简历" min-width="140" />
        <el-table-column prop="job_title" label="岗位" min-width="140" />
        <el-table-column prop="company_name" label="公司" width="120" />
        <el-table-column prop="total_score" label="总分" width="80" />
        <el-table-column prop="match_level" label="等级" width="110" />
        <el-table-column prop="algorithm_version" label="算法" width="120" />
        <el-table-column label="时间" width="170">
          <template #default="{ row }">{{ new Date(row.created_at).toLocaleString() }}</template>
        </el-table-column>
        <el-table-column label="操作" width="160" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="router.push(`/match/${(row as MatchRecord).id}`)">报告</el-button>
            <el-button link type="danger" @click="onDelete(row as MatchRecord)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <div style="display: flex; justify-content: flex-end; margin-top: 14px">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          layout="total, prev, pager, next"
          @current-change="load"
        />
      </div>
    </div>
  </div>
</template>
