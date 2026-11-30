<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  createResumeApi,
  deleteResumeApi,
  listResumesApi,
  uploadResumeApi,
  type ResumeListItem,
} from '@/api/resume'

const router = useRouter()
const loading = ref(false)
const uploading = ref(false)
const items = ref<ResumeListItem[]>([])
const filter = ref<'all' | 'failed' | 'parsing'>('all')
const sortBy = ref<'updated' | 'created'>('updated')
const fileInput = ref<HTMLInputElement | null>(null)
const expandedIds = ref<Set<number>>(new Set())
const errorFullIds = ref<Set<number>>(new Set())

const tabCounts = computed(() => ({
  all: items.value.length,
  parsing: items.value.filter((i) => i.parse_status === 'parsing' || i.parse_status === 'pending').length,
  failed: items.value.filter((i) => i.parse_status === 'failed').length,
}))

const sortedFiltered = computed(() => {
  const list = items.value.filter((r) => {
    if (filter.value === 'failed') return r.parse_status === 'failed'
    if (filter.value === 'parsing') return r.parse_status === 'parsing' || r.parse_status === 'pending'
    return true
  })
  const key = sortBy.value === 'created' ? 'created_at' : 'updated_at'
  return list.slice().sort((a, b) => String(b[key] || '').localeCompare(String(a[key] || '')))
})

const emptyKind = computed(() => {
  if (loading.value) return 'loading'
  if (!items.value.length) return 'none'
  if (!sortedFiltered.value.length) return 'filter'
  return 'list'
})

const filterEmptyText = computed(() => {
  if (filter.value === 'failed') return '没有解析失败的简历'
  if (filter.value === 'parsing') return '没有正在解析的简历'
  return '没有匹配的简历'
})

function formatDate(iso?: string | null) {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 10)
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${m}-${day}`
}

function displayTitle(r: ResumeListItem) {
  return r.title || r.basic_name || '未命名简历'
}

function statusBadge(s: string) {
  if (s === 'parsed' || s === 'ready' || s === 'analyzed') return { cls: 'badge-green', text: '已解析' }
  if (s === 'failed') return { cls: 'badge-red', text: '解析失败' }
  if (s === 'parsing' || s === 'pending') return { cls: 'badge-blue', text: '解析中' }
  return { cls: 'badge', text: s || '草稿' }
}

function fileKind(r: ResumeListItem) {
  const ext = (r.file_ext || '').toLowerCase()
  if (ext === 'pdf') return { label: 'PDF', cls: 'is-pdf' }
  if (ext === 'docx' || ext === 'doc') return { label: 'DOCX', cls: 'is-docx' }
  if (['png', 'jpg', 'jpeg', 'webp'].includes(ext)) return { label: ext.toUpperCase(), cls: 'is-img' }
  if (r.original_filename) {
    const name = r.original_filename.toLowerCase()
    if (name.endsWith('.pdf')) return { label: 'PDF', cls: 'is-pdf' }
    if (name.endsWith('.docx') || name.endsWith('.doc')) return { label: 'DOCX', cls: 'is-docx' }
  }
  return { label: '手动', cls: 'is-manual' }
}

function fileCaption(r: ResumeListItem) {
  return r.original_filename || '手动创建'
}

function isExpanded(id: number) {
  return expandedIds.value.has(id)
}

function isErrorFull(id: number) {
  return errorFullIds.value.has(id)
}

function toggleExpand(id: number) {
  const next = new Set(expandedIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  expandedIds.value = next
}

function toggleErrorFull(id: number) {
  const next = new Set(errorFullIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  errorFullIds.value = next
}

async function load() {
  loading.value = true
  try {
    const { data } = await listResumesApi()
    items.value = Array.isArray(data.data) ? data.data : []
  } finally {
    loading.value = false
  }
}

async function onCreate() {
  const { value } = await ElMessageBox.prompt('请输入简历标题', '新建简历', {
    inputValue: '未命名简历',
    confirmButtonText: '创建',
    cancelButtonText: '取消',
  })
  const { data } = await createResumeApi({ title: value || '未命名简历' })
  ElMessage.success('已创建')
  router.push(`/resumes/${data.data.id}/edit`)
}

function triggerUpload() {
  fileInput.value?.click()
}

async function onFileChange(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  uploading.value = true
  try {
    const { data } = await uploadResumeApi(file)
    const isImage = ['png', 'jpg', 'jpeg', 'webp'].includes((data.data.file_ext || '').toLowerCase())
    if (data.data.parse_status === 'parsed') {
      ElMessage.success(isImage ? '图片简历已上传，请手动完善字段（暂无 OCR）' : '上传并解析成功（规则提取，非 AI）')
    } else {
      ElMessage.warning(data.data.parse_error || '上传完成，但解析失败')
    }
    await load()
    router.push(`/resumes/${data.data.id}/edit`)
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(detail || '上传失败')
  } finally {
    uploading.value = false
  }
}

async function onDelete(row: ResumeListItem) {
  await ElMessageBox.confirm(
    `确定删除「${displayTitle(row)}」？历史版本将一并不可见。`,
    '删除简历',
    { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
  )
  await deleteResumeApi(row.id)
  ElMessage.success('已删除')
  await load()
}

function openEdit(row: ResumeListItem) {
  router.push(`/resumes/${row.id}/edit`)
}

function openAnalyze(row: ResumeListItem) {
  router.push({ path: '/analysis', query: { resumeId: String(row.id) } })
}

function openVersions(row: ResumeListItem) {
  router.push(`/resumes/${row.id}/versions`)
}

function openDetail(row: ResumeListItem) {
  router.push(`/resumes/${row.id}`)
}

onMounted(load)
</script>

<template>
  <div class="resumes-page" v-loading="loading || uploading">
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">RESUME WORKSPACE</span></div>
        <h1>简历中心</h1>
        <p class="sub">集中管理投递用的每一份简历：上传、规则解析、结构化编辑与版本管理。</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-outline" type="button" :disabled="uploading" @click="triggerUpload">上传简历</button>
        <button class="btn btn-primary" type="button" @click="onCreate">新建简历</button>
        <input
          ref="fileInput"
          type="file"
          class="sr-only"
          accept=".pdf,.docx,.png,.jpg,.jpeg,.webp,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,image/png,image/jpeg,image/webp"
          @change="onFileChange"
        />
      </div>
    </div>

    <div class="toolbar resumes-toolbar">
      <div class="row gap-6 wrap">
        <button class="chip-toggle" :class="{ 'is-on': filter === 'all' }" type="button" @click="filter = 'all'">
          全部 <span class="mono count">{{ tabCounts.all }}</span>
        </button>
        <button class="chip-toggle" :class="{ 'is-on': filter === 'failed' }" type="button" @click="filter = 'failed'">
          解析失败 <span class="mono count">{{ tabCounts.failed }}</span>
        </button>
        <button class="chip-toggle" :class="{ 'is-on': filter === 'parsing' }" type="button" @click="filter = 'parsing'">
          解析中 <span class="mono count">{{ tabCounts.parsing }}</span>
        </button>
      </div>
      <div class="row gap-6 wrap resumes-toolbar-right">
        <button class="chip-toggle" :class="{ 'is-on': sortBy === 'updated' }" type="button" @click="sortBy = 'updated'">
          最近更新
        </button>
        <button class="chip-toggle" :class="{ 'is-on': sortBy === 'created' }" type="button" @click="sortBy = 'created'">
          创建时间
        </button>
        <span class="badge">{{ sortedFiltered.length }}</span>
      </div>
    </div>

    <div v-if="emptyKind === 'none'" class="empty resumes-empty-guide">
      <h4>还没有简历</h4>
      <p>上传一份 PDF / DOCX，或从空白模板开始新建。</p>
      <div class="row gap-8 wrap resumes-empty-actions">
        <button class="btn btn-outline" type="button" :disabled="uploading" @click="triggerUpload">上传简历</button>
        <button class="btn btn-primary" type="button" @click="onCreate">新建简历</button>
      </div>
    </div>

    <div v-else-if="emptyKind === 'filter'" class="empty">
      <h4>{{ filterEmptyText }}</h4>
      <p>切换筛选条件，或返回「全部」查看所有简历。</p>
      <button class="btn btn-outline btn-sm" type="button" @click="filter = 'all'">查看全部</button>
    </div>

    <div v-else class="resumes-list">
      <div
        v-for="r in sortedFiltered"
        :key="r.id"
        class="card resumes-item"
        :class="{ 'is-failed': r.parse_status === 'failed' }"
      >
        <div class="resumes-item-main" role="link" tabindex="0" @click="openDetail(r)" @keydown.enter="openDetail(r)">
          <div class="resumes-thumb" :class="fileKind(r).cls">
            <span class="resumes-thumb-ext">{{ fileKind(r).label }}</span>
            <span class="tiny faint resumes-thumb-name">{{ fileCaption(r) }}</span>
          </div>
          <div class="resumes-mid grow">
            <div class="row-title">{{ displayTitle(r) }}</div>
            <div class="row-sub">{{ r.target_position || '未填写目标岗位' }}</div>
            <div class="tiny faint">更新于 {{ formatDate(r.updated_at) }} · v{{ r.current_version || 1 }}</div>
          </div>
        </div>

        <div class="resumes-item-foot" @click.stop>
          <span class="badge" :class="statusBadge(r.parse_status).cls">
            {{ statusBadge(r.parse_status).text }}
          </span>
          <div class="resumes-actions">
            <button class="btn btn-ghost btn-sm" type="button" @click.stop="openEdit(r)">编辑</button>
            <button class="btn btn-ghost btn-sm" type="button" @click.stop="openAnalyze(r)">分析</button>
            <button class="btn btn-ghost btn-sm" type="button" @click.stop="openVersions(r)">版本</button>
            <button class="btn btn-ghost btn-sm resumes-del" type="button" @click.stop="onDelete(r)">删除</button>
          </div>
        </div>

        <div v-if="r.parse_status === 'failed'" class="resumes-fail" @click.stop>
          <button class="btn btn-ghost btn-sm" type="button" @click.stop="toggleExpand(r.id)">
            {{ isExpanded(r.id) ? '收起错误信息' : '查看解析错误' }}
          </button>
          <div v-if="isExpanded(r.id)" class="resumes-fail-body">
            <p
              class="resumes-fail-text"
              :class="{ 'is-full': isErrorFull(r.id) }"
            >
              {{ r.parse_error || '解析失败，未返回具体原因' }}
            </p>
            <button
              v-if="(r.parse_error || '').length > 80"
              class="btn btn-ghost btn-sm"
              type="button"
              @click.stop="toggleErrorFull(r.id)"
            >
              {{ isErrorFull(r.id) ? '收起' : '展开全文' }}
            </button>
            <p class="tiny faint">建议：删除后重新上传一份更清晰的 PDF / DOCX。</p>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.resumes-page {
  min-height: 200px;
}
.resumes-toolbar {
  margin-bottom: 14px;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.resumes-toolbar-right {
  margin-left: auto;
}
.resumes-toolbar .count {
  opacity: 0.6;
}
.resumes-empty-guide {
  padding: 36px 20px;
}
.resumes-empty-actions {
  justify-content: center;
  margin-top: 12px;
}
.resumes-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 16px;
}
.resumes-item {
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  transition: transform .2s, box-shadow .2s, border-color .2s;
}
.resumes-item:hover {
  transform: translateY(-2px);
}
.resumes-item-main {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr);
  gap: 14px;
  align-items: center;
  cursor: pointer;
  min-width: 0;
}
.resumes-item-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
.resumes-thumb {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 72px;
  min-height: 72px;
  border-radius: 10px;
  border: 1px solid var(--line-2);
  background: var(--surface-2);
  padding: 8px 6px;
  text-align: center;
}
.resumes-thumb-ext {
  font-size: 11px;
  font-weight: 650;
  letter-spacing: 0.04em;
  color: var(--blue-ink);
}
.resumes-thumb.is-pdf .resumes-thumb-ext {
  color: #a82a23;
}
.resumes-thumb.is-docx .resumes-thumb-ext {
  color: #1d48d6;
}
.resumes-thumb.is-manual .resumes-thumb-ext {
  color: var(--ink-2);
}
.resumes-thumb-name {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  word-break: break-all;
  max-width: 100%;
  line-height: 1.3;
}
.resumes-mid {
  min-width: 0;
}
.resumes-mid .row-title {
  font-size: 14px;
  font-weight: 600;
}
.resumes-mid .row-sub {
  margin-top: 3px;
  font-size: 12px;
  color: var(--muted);
}
.resumes-mid .tiny {
  margin-top: 4px;
}
.resumes-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
  justify-content: flex-end;
}
.resumes-del {
  color: var(--red);
}
.resumes-fail {
  padding-top: 10px;
  border-top: 1px dashed var(--line-2);
}
.resumes-fail-body {
  margin-top: 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  align-items: flex-start;
}
.resumes-fail-text {
  margin: 0;
  font-size: 12px;
  line-height: 1.5;
  color: #a82a23;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  white-space: pre-wrap;
  word-break: break-word;
}
.resumes-fail-text.is-full {
  display: block;
  -webkit-line-clamp: unset;
  overflow: visible;
}

@media (max-width: 1024px) {
  .resumes-item-main {
    grid-template-columns: 64px minmax(0, 1fr);
  }
}

@media (max-width: 768px) {
  .resumes-list {
    grid-template-columns: 1fr;
  }
  .resumes-item-main {
    grid-template-columns: 56px minmax(0, 1fr);
    gap: 10px;
  }
  .resumes-toolbar-right {
    margin-left: 0;
    width: 100%;
  }
}
</style>
