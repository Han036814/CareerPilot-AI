<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  createResumeApi,
  deleteResumeApi,
  downloadResumeFile,
  listResumesApi,
  uploadResumeApi,
  type ResumeListItem,
} from '@/api/resume'

const router = useRouter()
const loading = ref(false)
const uploading = ref(false)
const items = ref<ResumeListItem[]>([])
const query = ref('')
const filter = ref<'all' | 'parsed' | 'failed' | 'parsing'>('all')
const viewMode = ref<'grid' | 'list'>('grid')
const fileInput = ref<HTMLInputElement | null>(null)
const menuId = ref<number | null>(null)

const filtered = computed(() =>
  items.value.filter((r) => {
    const status = r.parse_status
    let okStatus = true
    if (filter.value === 'parsed') okStatus = status === 'parsed'
    else if (filter.value === 'failed') okStatus = status === 'failed'
    else if (filter.value === 'parsing') okStatus = status === 'parsing' || status === 'pending'
    const q = query.value.trim().toLowerCase()
    const okQuery =
      !q ||
      r.title.toLowerCase().includes(q) ||
      (r.basic_name || '').toLowerCase().includes(q) ||
      (r.target_position || '').toLowerCase().includes(q)
    return okStatus && okQuery
  }),
)

const tabCounts = computed(() => ({
  all: items.value.length,
  parsed: items.value.filter((i) => i.parse_status === 'parsed').length,
  parsing: items.value.filter((i) => i.parse_status === 'parsing' || i.parse_status === 'pending').length,
  failed: items.value.filter((i) => i.parse_status === 'failed').length,
}))

const stats = computed(() => {
  const versions = items.value.reduce((a, i) => a + (i.current_version || 0), 0)
  const latest = items.value
    .slice()
    .sort((a, b) => String(b.updated_at || '').localeCompare(String(a.updated_at || '')))[0]
  return {
    versions,
    parsed: tabCounts.value.parsed,
    latestLabel: latest ? formatShort(latest.updated_at) : '—',
  }
})

function formatShort(iso?: string | null) {
  if (!iso) return '—'
  const s = iso.replace('T', ' ')
  return s.slice(0, 16)
}

function completeness(r: ResumeListItem) {
  let n = 20
  if (r.basic_name) n += 20
  if (r.target_position) n += 20
  if (r.parse_status === 'parsed') n += 30
  else if (r.parse_status === 'parsing' || r.parse_status === 'pending') n += 10
  if (r.original_filename) n += 10
  return Math.min(100, n)
}

function statusBadge(s: string) {
  if (s === 'parsed') return { cls: 'badge-green', text: '已解析' }
  if (s === 'failed') return { cls: 'badge-red', text: '解析失败' }
  if (s === 'parsing' || s === 'pending') return { cls: 'badge-blue', text: '解析中' }
  return { cls: 'badge', text: s || '草稿' }
}

function sourceBadge(r: ResumeListItem) {
  const src = (r.source || '').toLowerCase()
  if (r.file_ext === 'pdf' || src.includes('pdf') || (r.original_filename || '').endsWith('.pdf')) return 'PDF 上传'
  if (
    ['png', 'jpg', 'jpeg', 'webp'].includes((r.file_ext || '').toLowerCase()) ||
    (r.original_filename || '').match(/\.(png|jpe?g|webp)$/i)
  ) {
    return '图片上传'
  }
  if (
    r.file_ext === 'docx' ||
    r.file_ext === 'doc' ||
    src.includes('word') ||
    src.includes('docx') ||
    (r.original_filename || '').match(/\.docx?$/i)
  )
    return 'Word 上传'
  if (r.original_filename) return '文件上传'
  return r.source || '本地创建'
}

async function load() {
  loading.value = true
  try {
    const { data } = await listResumesApi()
    items.value = data.data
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
  menuId.value = null
  await ElMessageBox.confirm(`确定删除「${row.title}」？历史版本将一并不可见。`, '删除简历', {
    type: 'warning',
    confirmButtonText: '删除',
  })
  await deleteResumeApi(row.id)
  ElMessage.success('已删除')
  await load()
}

async function onDownload(row: ResumeListItem) {
  menuId.value = null
  try {
    await downloadResumeFile(row.id, row.original_filename || undefined)
  } catch (e: unknown) {
    ElMessage.error((e as Error).message || '下载失败')
  }
}

function openEdit(row: ResumeListItem) {
  menuId.value = null
  router.push(`/resumes/${row.id}/edit`)
}

function openVersions(row: ResumeListItem) {
  menuId.value = null
  router.push(`/resumes/${row.id}/versions`)
}

function toggleMenu(id: number, e: Event) {
  e.stopPropagation()
  menuId.value = menuId.value === id ? null : id
}

function onDocClick() {
  menuId.value = null
}

onMounted(() => {
  load()
  document.addEventListener('click', onDocClick)
})
onUnmounted(() => document.removeEventListener('click', onDocClick))
</script>

<template>
  <div style="min-height: 200px">
    <div v-if="loading || uploading" class="tiny faint" style="margin-bottom: 12px">
      {{ uploading ? '正在上传并解析…' : '加载中…' }}
    </div>

    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">RESUME WORKSPACE</span></div>
        <h1>简历中心</h1>
        <p class="sub">
          集中管理投递用的每一份简历：上传 PDF / DOCX / 图片（PNG、JPG、WEBP）、规则解析与结构化编辑、版本管理。图片简历暂不 OCR，可手动完善字段。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn btn-outline" type="button" :disabled="uploading" @click="triggerUpload">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" width="16" height="16">
            <path d="M12 16V4" /><path d="M7.5 8.5L12 4l4.5 4.5" /><path d="M4 15v3.5A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5V15" />
          </svg>
          上传简历
        </button>
        <button class="btn btn-primary" type="button" @click="onCreate">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" width="16" height="16">
            <path d="M12 5v14M5 12h14" />
          </svg>
          新建简历
        </button>
        <input
          ref="fileInput"
          type="file"
          class="sr-only"
          accept=".pdf,.docx,.png,.jpg,.jpeg,.webp,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,image/png,image/jpeg,image/webp"
          @change="onFileChange"
        />
      </div>
    </div>

    <div class="card card-pad" style="margin-bottom: 16px; display: flex; gap: 20px; align-items: center; flex-wrap: wrap">
      <div class="row gap-12">
        <div class="list-icon blue" style="width: 38px; height: 38px; border-radius: 10px">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 3l9 5-9 5-9-5 9-5z" /><path d="M3 12.5l9 5 9-5" /><path d="M3 17l9 5 9-5" />
          </svg>
        </div>
        <div>
          <div class="tiny faint">简历版本总数</div>
          <b class="mono" style="font-size: 18px">{{ stats.versions }}</b>
        </div>
      </div>
      <div style="width: 1px; height: 32px; background: var(--line-2)" />
      <div class="row gap-12">
        <div class="list-icon green" style="width: 38px; height: 38px; border-radius: 10px">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="12" cy="8" r="5" /><path d="M4 20c1.5-3.5 4.5-5 8-5s6.5 1.5 8 5" />
          </svg>
        </div>
        <div>
          <div class="tiny faint">已解析简历</div>
          <b class="mono" style="font-size: 18px">
            {{ stats.parsed }} <span class="tiny faint">/ {{ tabCounts.all }}</span>
          </b>
        </div>
      </div>
      <div style="width: 1px; height: 32px; background: var(--line-2)" />
      <div class="row gap-12">
        <div class="list-icon amber" style="width: 38px; height: 38px; border-radius: 10px">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="12" cy="12" r="9" /><path d="M12 7v6l3.5 2" />
          </svg>
        </div>
        <div>
          <div class="tiny faint">最近更新</div>
          <b style="font-size: 18px">{{ stats.latestLabel }}</b>
        </div>
      </div>
      <div class="grow" />
      <div class="tiny faint" style="max-width: 260px; line-height: 1.6">
        支持 PDF / Word 上传；解析结果来自规则提取，需人工核对。
      </div>
    </div>

    <div class="toolbar">
      <div class="row gap-6 wrap">
        <button
          class="chip-toggle"
          :class="{ 'is-on': filter === 'all' }"
          type="button"
          @click="filter = 'all'"
        >
          全部 <span class="mono" style="opacity: 0.6">{{ tabCounts.all }}</span>
        </button>
        <button
          class="chip-toggle"
          :class="{ 'is-on': filter === 'parsed' }"
          type="button"
          @click="filter = 'parsed'"
        >
          已解析 <span class="mono" style="opacity: 0.6">{{ tabCounts.parsed }}</span>
        </button>
        <button
          class="chip-toggle"
          :class="{ 'is-on': filter === 'parsing' }"
          type="button"
          @click="filter = 'parsing'"
        >
          解析中 <span class="mono" style="opacity: 0.6">{{ tabCounts.parsing }}</span>
        </button>
        <button
          class="chip-toggle"
          :class="{ 'is-on': filter === 'failed' }"
          type="button"
          @click="filter = 'failed'"
        >
          失败 <span class="mono" style="opacity: 0.6">{{ tabCounts.failed }}</span>
        </button>
      </div>
      <div class="search input-icon" style="margin-left: 8px">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round">
          <circle cx="11" cy="11" r="7" /><path d="M20 20l-3.6-3.6" />
        </svg>
        <input v-model="query" class="input" placeholder="搜索简历名称或目标岗位" />
      </div>
      <div class="view-switch">
        <button
          type="button"
          :class="{ 'is-active': viewMode === 'grid' }"
          aria-label="卡片视图"
          @click="viewMode = 'grid'"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
            <rect x="3.5" y="3.5" width="7" height="7" rx="1.5" />
            <rect x="13.5" y="3.5" width="7" height="7" rx="1.5" />
            <rect x="3.5" y="13.5" width="7" height="7" rx="1.5" />
            <rect x="13.5" y="13.5" width="7" height="7" rx="1.5" />
          </svg>
        </button>
        <button
          type="button"
          :class="{ 'is-active': viewMode === 'list' }"
          aria-label="列表视图"
          @click="viewMode = 'list'"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
            <path d="M8 6h13M8 12h13M8 18h13" />
            <circle cx="4" cy="6" r="1.2" fill="currentColor" stroke="none" />
            <circle cx="4" cy="12" r="1.2" fill="currentColor" stroke="none" />
            <circle cx="4" cy="18" r="1.2" fill="currentColor" stroke="none" />
          </svg>
        </button>
      </div>
    </div>

    <div v-if="!filtered.length" class="empty">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
        <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
        <path d="M14 3v5h5" /><path d="M9 13h6M9 17h4" />
      </svg>
      <h4>没有匹配的简历</h4>
      <p>换个关键词，或上传一份现有简历开始解析。</p>
      <button class="btn btn-primary btn-sm" type="button" @click="triggerUpload">上传简历</button>
    </div>

    <div v-else-if="viewMode === 'grid'" class="resume-grid">
      <div
        v-for="r in filtered"
        :key="r.id"
        class="resume-card"
        @click="openEdit(r)"
      >
        <div class="rc-top">
          <img class="rc-photo" src="/demo/resume-id-photo.jpg" alt="证件照" />
          <div class="grow" style="min-width: 0">
            <div class="row gap-6 wrap" style="margin-bottom: 2px">
              <span class="badge" style="height: 18px; font-size: 9.5px">{{ sourceBadge(r) }}</span>
              <span
                class="badge"
                :class="statusBadge(r.parse_status).cls"
                style="height: 18px; font-size: 9.5px"
              >
                {{ statusBadge(r.parse_status).text }}
              </span>
            </div>
            <h3 class="clamp-2">{{ r.title }}</h3>
            <div class="rc-sub">
              {{ r.basic_name || '姓名待完善' }} · {{ r.target_position || '目标岗位待完善' }}
            </div>
          </div>
          <div class="rc-menu" @click.stop>
            <button class="icon-btn" type="button" aria-label="简历操作" @click="toggleMenu(r.id, $event)">
              <svg viewBox="0 0 24 24" fill="currentColor" width="18" height="18">
                <circle cx="12" cy="5" r="1.6" /><circle cx="12" cy="12" r="1.6" /><circle cx="12" cy="19" r="1.6" />
              </svg>
            </button>
            <div v-if="menuId === r.id" class="menu" style="position: absolute; right: 0; top: 36px; z-index: 20">
              <button type="button" @click="openEdit(r)">编辑简历</button>
              <button type="button" @click="openVersions(r)">版本管理（{{ r.current_version }}）</button>
              <button v-if="r.original_filename" type="button" @click="onDownload(r)">下载原文件</button>
              <hr />
              <button class="danger" type="button" @click="onDelete(r)">删除简历</button>
            </div>
          </div>
        </div>

        <div class="rc-score">
          <template v-if="r.parse_status === 'parsed'">
            <div>
              <div class="tiny faint">解析状态</div>
              <b class="mono" style="font-size: 18px">OK</b>
            </div>
            <div class="grow">
              <div class="row-between tiny" style="margin-bottom: 5px">
                <span class="muted">完整度</span>
                <span class="mono">{{ completeness(r) }}%</span>
              </div>
              <div class="bar bar-sm"><i :style="{ width: completeness(r) + '%' }" /></div>
            </div>
          </template>
          <template v-else-if="r.parse_status === 'failed'">
            <div class="grow" style="padding: 4px 0">
              <div style="font-size: 12px; font-weight: 550; color: var(--red)">解析失败</div>
              <div class="tiny faint" style="margin-top: 4px">{{ r.parse_error || '请重新上传或手动编辑' }}</div>
            </div>
          </template>
          <template v-else>
            <div class="grow" style="padding: 4px 0">
              <div class="row gap-8">
                <span class="list-icon blue" style="width: 28px; height: 28px">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round">
                    <path d="M4 12a8 8 0 0 1 14.5-4.5" /><path d="M20 12a8 8 0 0 1-14.5 4.5" /><path d="M20 4v4h-4M4 20v-4h4" />
                  </svg>
                </span>
                <div>
                  <div style="font-size: 12px; font-weight: 550">正在解析</div>
                  <div class="tiny faint">规则提取文本与结构</div>
                </div>
              </div>
              <div class="bar bar-sm" style="margin-top: 8px"><i :style="{ width: completeness(r) + '%' }" /></div>
            </div>
          </template>
        </div>

        <div class="rc-foot">
          <span>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" width="12" height="12" style="vertical-align: -1px">
              <circle cx="12" cy="12" r="9" /><path d="M12 7v6l3.5 2" />
            </svg>
            {{ formatShort(r.updated_at) }}
          </span>
          <span>{{ statusBadge(r.parse_status).text }} · v{{ r.current_version }}</span>
        </div>
      </div>
    </div>

    <div v-else class="card">
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>简历名称</th>
              <th>目标岗位</th>
              <th>更新时间</th>
              <th>完整度</th>
              <th>状态</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="r in filtered"
              :key="r.id"
              style="cursor: pointer"
              @click="openEdit(r)"
            >
              <td>
                <div class="row-title-cell">
                  <b>{{ r.title }}</b>
                  <span>v{{ r.current_version }} · {{ sourceBadge(r) }}</span>
                </div>
              </td>
              <td class="muted">{{ r.target_position || '—' }}</td>
              <td class="mono">{{ formatShort(r.updated_at) }}</td>
              <td>
                <div class="row gap-6" style="min-width: 110px">
                  <div class="bar bar-sm" style="flex: 1"><i :style="{ width: completeness(r) + '%' }" /></div>
                  <span class="mono tiny">{{ completeness(r) }}%</span>
                </div>
              </td>
              <td>
                <span class="badge" :class="statusBadge(r.parse_status).cls">
                  {{ statusBadge(r.parse_status).text }}
                </span>
              </td>
              <td class="right" @click.stop>
                <div class="table-actions" style="position: relative">
                  <button class="icon-btn" type="button" aria-label="更多" @click="toggleMenu(r.id, $event)">
                    <svg viewBox="0 0 24 24" fill="currentColor" width="18" height="18">
                      <circle cx="12" cy="5" r="1.6" /><circle cx="12" cy="12" r="1.6" /><circle cx="12" cy="19" r="1.6" />
                    </svg>
                  </button>
                  <div
                    v-if="menuId === r.id"
                    class="menu"
                    style="position: absolute; right: 0; top: 36px; z-index: 20"
                  >
                    <button type="button" @click="openEdit(r)">编辑简历</button>
                    <button type="button" @click="openVersions(r)">版本管理</button>
                    <button v-if="r.original_filename" type="button" @click="onDownload(r)">下载</button>
                    <hr />
                    <button class="danger" type="button" @click="onDelete(r)">删除</button>
                  </div>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
