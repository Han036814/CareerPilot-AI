<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { deleteMatchApi, listMatchesApi, type MatchRecord } from '@/api/matching'

const router = useRouter()
const loading = ref(false)
const loadFailed = ref(false)
const items = ref<MatchRecord[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(10)
const isNarrow = ref(false)

let media: MediaQueryList | null = null

function onMediaChange(e: MediaQueryListEvent | MediaQueryList) {
  isNarrow.value = e.matches
}

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

function cellText(_row: MatchRecord, _col: unknown, cell: unknown) {
  const text = typeof cell === 'string' ? cell.trim() : cell == null ? '' : String(cell).trim()
  return text || '—'
}

function scoreText(row: MatchRecord) {
  return Number(row.total_score).toFixed(1)
}

function formatTime(iso: string) {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '—'
  if (!isNarrow.value) return d.toLocaleString()
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  const dd = String(d.getDate()).padStart(2, '0')
  const hh = String(d.getHours()).padStart(2, '0')
  const mi = String(d.getMinutes()).padStart(2, '0')
  return `${mm}-${dd} ${hh}:${mi}`
}

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    const { data } = await listMatchesApi({ page: page.value, page_size: pageSize.value })
    items.value = data.data.items
    total.value = data.data.total
  } catch (err: unknown) {
    items.value = []
    total.value = 0
    loadFailed.value = true
    ElMessage.error(errDetail(err, '匹配历史加载失败'))
  } finally {
    loading.value = false
  }
}

function handleSizeChange() {
  page.value = 1
  void load()
}

async function onDelete(row: MatchRecord) {
  try {
    await ElMessageBox.confirm('确认删除该匹配历史？报告快照将不再可见。', '删除', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteMatchApi(row.id)
    ElMessage.success('已删除')
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '删除失败'))
  }
}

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
  <div v-loading="loading" class="match-history-page">
    <div class="page-hero">
      <div>
        <h1>匹配历史</h1>
        <p>历史报告保存当时的算法版本、权重与简历/JD 快照；后续修改不会自动改写历史。</p>
      </div>
      <el-button type="primary" class="cp-btn-primary" @click="router.push('/match')">新建匹配</el-button>
    </div>

    <div class="cp-card section-card">
      <div v-if="!loading && loadFailed" class="empty history-empty">
        <h4>加载失败，请重试</h4>
        <button class="btn btn-primary btn-sm" type="button" @click="load">重试</button>
      </div>
      <el-empty v-else-if="!loading && !items.length" description="暂无匹配记录" />
      <template v-else-if="items.length">
        <el-table :data="items" stripe>
          <el-table-column prop="resume_title" label="简历" min-width="140" :formatter="cellText" />
          <el-table-column prop="job_title" label="岗位" min-width="140" :formatter="cellText" />
          <el-table-column
            v-if="!isNarrow"
            prop="company_name"
            label="公司"
            width="120"
            :formatter="cellText"
          />
          <el-table-column label="总分" width="80">
            <template #default="{ row }">{{ scoreText(row as MatchRecord) }}</template>
          </el-table-column>
          <el-table-column prop="match_level" label="等级" width="110" />
          <el-table-column v-if="!isNarrow" prop="algorithm_version" label="算法" width="120" />
          <el-table-column label="时间" :width="isNarrow ? 110 : 170">
            <template #default="{ row }">{{ formatTime((row as MatchRecord).created_at) }}</template>
          </el-table-column>
          <el-table-column label="操作" :width="isNarrow ? 110 : 120" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="router.push(`/match/${(row as MatchRecord).id}`)">报告</el-button>
              <el-button link type="danger" @click="onDelete(row as MatchRecord)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
        <div class="history-pager">
          <el-pagination
            v-model:current-page="page"
            v-model:page-size="pageSize"
            :total="total"
            layout="total, prev, pager, next"
            @current-change="load"
            @size-change="handleSizeChange"
          />
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.match-history-page {
  min-width: 0;
}
.history-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 28px 16px;
}
.history-pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
  flex-wrap: wrap;
}
</style>
