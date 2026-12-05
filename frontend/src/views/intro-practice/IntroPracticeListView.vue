<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  deleteIntroPracticeApi,
  listIntroPracticesApi,
  type IntroPracticeItem,
} from '@/api/introPractice'

const router = useRouter()
const loading = ref(false)
const listFailed = ref(false)
const items = ref<IntroPracticeItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 10

function formatDate(iso: string) {
  return iso ? iso.replace('T', ' ').slice(0, 16) : '—'
}

function formatDuration(ms: number | null | undefined) {
  if (ms == null || ms < 0) return '—'
  const sec = Math.round(ms / 1000)
  if (sec < 60) return `${sec} 秒`
  const m = Math.floor(sec / 60)
  const s = sec % 60
  return s ? `${m} 分 ${s} 秒` : `${m} 分钟`
}

function statusLabel(s: string) {
  if (s === 'ready') return '待开始'
  if (s === 'in_progress') return '进行中'
  if (s === 'completed') return '已录制'
  if (s === 'analyzing') return '分析中'
  if (s === 'transcribed') return '已转写·待综合报告'
  if (s === 'analyzed') return '综合报告完成'
  if (s === 'abandoned') return '已放弃'
  if (s === 'failed') return '分析失败'
  return s || '—'
}

function statusBadge(s: string) {
  if (s === 'analyzed' || s === 'transcribed') return 'badge-green'
  if (s === 'completed') return 'badge-blue'
  if (s === 'in_progress' || s === 'analyzing') return 'badge-violet'
  if (s === 'abandoned' || s === 'failed') return 'badge-amber'
  return 'badge'
}

function scoreText(item: IntroPracticeItem) {
  if (item.overall_score == null && !item.score) return '—'
  const score = item.score
  if (score?.score_mode === 'invalid') return '无效练习'
  if (score?.score_mode === 'insufficient') {
    const val = score.overall_score ?? item.overall_score
    if (val == null) return '数据不足'
    return `${Math.round(Number(val))}（数据不足）`
  }
  const val = score?.overall_score ?? item.overall_score
  if (val == null) return '—'
  const rounded = Math.round(Number(val))
  if (score?.score_mode === 'pro_rata') return `${rounded}（参考）`
  return String(rounded)
}

async function load() {
  loading.value = true
  listFailed.value = false
  try {
    const settled = await Promise.allSettled([
      listIntroPracticesApi({ page: page.value, page_size: pageSize }),
    ])
    const listRes = settled[0]
    if (listRes.status === 'fulfilled') {
      items.value = listRes.value.data.data.items || []
      total.value = listRes.value.data.data.total || 0
    } else {
      items.value = []
      total.value = 0
      listFailed.value = true
    }
  } finally {
    loading.value = false
  }
}

async function removeItem(item: IntroPracticeItem) {
  try {
    await ElMessageBox.confirm(
      `将删除训练「${item.title}」。此操作不可恢复，是否继续？`,
      '删除训练记录',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await deleteIntroPracticeApi(item.id)
    ElMessage.success('已删除')
    await load()
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '删除失败')
  }
}

onMounted(load)
</script>

<template>
  <div class="intro-list-page">
    <div v-if="loading" class="tiny faint intro-loading">加载中…</div>

    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">INTRO PRACTICE</span></div>
        <h1>自我介绍训练</h1>
        <p class="sub">
          独立于 AI 模拟面试的专项训练。本阶段仅管理训练记录；录制、ASR 与 AI 评分将在后续开放。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn btn-primary" type="button" @click="router.push('/intro-practice/new')">
          开始新训练
        </button>
      </div>
    </div>

    <div class="card">
      <div class="card-head">
        <div>
          <h3>训练历史</h3>
          <div class="tiny faint">仅展示当前账号下的记录</div>
        </div>
        <span class="badge">{{ total }} 次</span>
      </div>
      <div class="card-body">
        <div v-if="listFailed" class="empty">训练列表加载失败，请稍后重试</div>
        <div v-else-if="!items.length" class="empty intro-empty">
          <p>暂无自我介绍训练记录</p>
          <button class="btn btn-primary" type="button" @click="router.push('/intro-practice/new')">
            开始训练
          </button>
        </div>
        <div
          v-for="item in items"
          :key="item.id"
          class="list-row intro-row"
          @click="router.push(`/intro-practice/${item.id}`)"
        >
          <div class="list-icon violet">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
              <path d="M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3z" />
              <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
            </svg>
          </div>
          <div class="grow intro-row-main">
            <div class="row-title">{{ item.title || '自我介绍训练' }}</div>
            <div class="row-sub">
              {{ formatDate(item.created_at) }}
              · 岗位 {{ item.job_title || '自由练习' }}
              · 简历 {{ item.resume_title || '未选择' }}
            </div>
            <div class="row gap-6 wrap intro-row-tags">
              <span class="badge" :class="statusBadge(item.status)">{{ statusLabel(item.status) }}</span>
              <span class="mono tiny faint">时长 {{ formatDuration(item.duration_ms) }}</span>
              <span class="mono tiny faint">评分 {{ scoreText(item) }}</span>
            </div>
          </div>
          <div class="intro-row-side">
            <button
              class="btn btn-sm btn-outline"
              type="button"
              @click.stop="router.push(`/intro-practice/${item.id}/report`)"
            >
              查看报告
            </button>
            <button class="btn btn-sm btn-outline" type="button" @click.stop="removeItem(item)">
              删除
            </button>
          </div>
        </div>

        <div v-if="total > items.length" class="row gap-8 mt-12 intro-pager">
          <button
            class="btn btn-sm btn-outline"
            type="button"
            :disabled="page <= 1"
            @click="page -= 1; load()"
          >
            上一页
          </button>
          <button
            class="btn btn-sm btn-outline"
            type="button"
            :disabled="page * pageSize >= total"
            @click="page += 1; load()"
          >
            下一页
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.intro-list-page {
  min-width: 0;
}
.intro-loading {
  margin-bottom: 8px;
}
.intro-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 28px 12px;
}
.intro-row {
  cursor: pointer;
}
.intro-row-main {
  min-width: 0;
}
.intro-row-tags {
  margin-top: 4px;
}
.intro-row-side {
  display: flex;
  flex-direction: column;
  gap: 6px;
  align-items: stretch;
  flex-shrink: 0;
}
.intro-pager {
  justify-content: flex-end;
}
@media (max-width: 1024px) {
  .intro-row {
    align-items: flex-start;
  }
}
@media (max-width: 768px) {
  .intro-row-side {
    width: 100%;
    flex-direction: row;
    flex-wrap: wrap;
  }
}
</style>
