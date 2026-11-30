<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adminFeedbackApi, adminFeedbackPatchApi, type FeedbackItem } from '@/api/admin'

const items = ref<FeedbackItem[]>([])
const total = ref(0)
const drawer = ref<FeedbackItem | null>(null)
const loading = ref(false)
const loadFailed = ref(false)
const filters = reactive({ status: '', page: 1, page_size: 20 })

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / filters.page_size)))

function fmtTime(v?: string | null) {
  if (!v) return '—'
  return String(v).slice(0, 16).replace('T', ' ')
}

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    const { data } = await adminFeedbackApi({
      status: filters.status || undefined,
      page: filters.page,
      page_size: filters.page_size,
    })
    items.value = data.data.items
    total.value = data.data.total
  } catch {
    items.value = []
    loadFailed.value = true
    ElMessage.error('加载反馈失败')
  } finally {
    loading.value = false
  }
}

function onFilterChange() {
  filters.page = 1
  load()
}

function prevPage() {
  if (filters.page <= 1) return
  filters.page -= 1
  load()
}

function nextPage() {
  if (filters.page >= totalPages.value) return
  filters.page += 1
  load()
}

async function reply(fb: FeedbackItem) {
  let value: string
  try {
    const res = await ElMessageBox.prompt('回复内容', `处理 FB-${fb.id}`, {
      inputValue: '',
    })
    value = res.value
  } catch {
    return
  }
  if (!value.trim()) {
    ElMessage.warning('回复内容不能为空')
    return
  }
  try {
    await adminFeedbackPatchApi(fb.id, { status: '已处理', reply: value.trim() })
    ElMessage.success('已回复并标记处理')
    await load()
    drawer.value = items.value.find((x) => x.id === fb.id) || null
  } catch {
    ElMessage.error('回复失败')
  }
}

async function setStatus(fb: FeedbackItem, status: string) {
  try {
    await adminFeedbackPatchApi(fb.id, { status })
    ElMessage.success('状态已更新')
    await load()
    drawer.value = items.value.find((x) => x.id === fb.id) || null
  } catch {
    ElMessage.error('状态更新失败')
  }
}

onMounted(load)
</script>

<template>
  <div class="feedback-page">
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">SUPPORT</span></div>
        <h1>用户反馈</h1>
        <p class="sub">列表、详情、状态流转与回复。</p>
      </div>
    </div>

    <div class="card filter-card">
      <div class="card-body row gap-10 wrap">
        <select v-model="filters.status" class="input filter-status" @change="onFilterChange">
          <option value="">全部状态</option>
          <option>待处理</option>
          <option>处理中</option>
          <option>已处理</option>
        </select>
        <button class="btn btn-primary" type="button" :disabled="loading" @click="load">刷新</button>
      </div>
    </div>

    <div v-if="loading" class="tiny faint load-hint">正在加载反馈…</div>
    <div v-if="loadFailed && !loading" class="tiny faint load-hint">加载失败，请重试</div>

    <div class="card">
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr><th>ID</th><th>用户</th><th>类型</th><th>内容</th><th>评分</th><th>状态</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="7" class="tiny faint">加载中…</td>
            </tr>
            <tr v-else-if="!items.length">
              <td colspan="7" class="tiny faint">暂无反馈</td>
            </tr>
            <template v-else>
              <tr v-for="f in items" :key="f.id">
                <td class="mono">FB-{{ f.id }}</td>
                <td>{{ f.user_label }}</td>
                <td>{{ f.feedback_type }}</td>
                <td class="content-cell">{{ f.content }}</td>
                <td class="num">{{ f.rating ?? '—' }}</td>
                <td>
                  <span
                    class="badge"
                    :class="f.status === '已处理' ? 'badge-green' : f.status === '处理中' ? 'badge-blue' : 'badge-amber'"
                  >
                    {{ f.status }}
                  </span>
                </td>
                <td><button class="btn btn-sm btn-ghost" type="button" @click="drawer = f">详情</button></td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <div class="card-foot list-foot">
        <span class="tiny faint">共 {{ total }} 条 · 第 {{ filters.page }} / {{ totalPages }} 页</span>
        <div class="row gap-8">
          <button class="btn btn-sm btn-outline" type="button" :disabled="loading || filters.page <= 1" @click="prevPage">
            上一页
          </button>
          <button
            class="btn btn-sm btn-outline"
            type="button"
            :disabled="loading || filters.page >= totalPages"
            @click="nextPage"
          >
            下一页
          </button>
        </div>
      </div>
    </div>

    <div v-if="drawer" class="admin-drawer-mask" @click.self="drawer = null">
      <div class="admin-drawer">
        <div class="row-between drawer-head">
          <h3>FB-{{ drawer.id }}</h3>
          <button class="btn btn-sm btn-ghost" type="button" @click="drawer = null">关闭</button>
        </div>
        <div class="tiny faint drawer-meta">{{ drawer.user_label }} · {{ drawer.feedback_type }}</div>
        <p class="drawer-content">{{ drawer.content }}</p>
        <div class="drawer-info">
          <div class="tiny"><span class="faint">评分</span> {{ drawer.rating ?? '—' }}</div>
          <div class="tiny"><span class="faint">处理人</span> {{ drawer.handled_by ?? '未处理' }}</div>
          <div class="tiny"><span class="faint">处理时间</span> {{ fmtTime(drawer.handled_at) }}</div>
          <div class="tiny"><span class="faint">提交时间</span> {{ fmtTime(drawer.created_at) }}</div>
        </div>
        <div v-if="drawer.reply" class="card reply-card">
          <div class="tiny faint">回复</div>
          <div>{{ drawer.reply }}</div>
        </div>
        <div class="row gap-8 wrap">
          <button class="btn btn-sm btn-outline" type="button" @click="setStatus(drawer, '处理中')">标为处理中</button>
          <button class="btn btn-sm btn-primary" type="button" @click="reply(drawer)">回复并完成</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.feedback-page {
  min-width: 0;
}
.filter-card {
  margin-bottom: 14px;
}
.filter-status {
  max-width: 160px;
}
.load-hint {
  margin-bottom: 10px;
}
.content-cell {
  max-width: 280px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.list-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.drawer-head {
  margin-bottom: 12px;
}
.drawer-meta {
  margin-bottom: 8px;
}
.drawer-content {
  line-height: 1.6;
  margin-bottom: 12px;
}
.drawer-info {
  display: grid;
  gap: 6px;
  margin-bottom: 12px;
}
.reply-card {
  padding: 10px;
  margin-bottom: 12px;
}
.admin-drawer-mask {
  position: fixed;
  inset: 0;
  background: rgba(10, 23, 48, 0.28);
  z-index: 40;
  display: flex;
  justify-content: flex-end;
}
.admin-drawer {
  width: min(420px, 100%);
  background: #fff;
  padding: 20px;
  box-shadow: -8px 0 30px rgba(10, 23, 48, 0.12);
}

@media (max-width: 768px) {
  .filter-status {
    max-width: none;
    width: 100%;
  }
  .content-cell {
    max-width: 160px;
  }
}
</style>
