<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  STATUS_LABELS,
  applicationBoardApi,
  createApplicationApi,
  deleteApplicationApi,
  listApplicationsApi,
  patchApplicationStatusApi,
  type ApplicationItem,
  type BoardColumn,
} from '@/api/application'
import { listResumesApi, type ResumeListItem } from '@/api/resume'
import { listJobsApi, type JobItem } from '@/api/job'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const loadFailed = ref(false)
const mode = ref<'board' | 'list'>('board')
const items = ref<ApplicationItem[]>([])
const board = ref<BoardColumn[]>([])
const total = ref(0)
const page = ref(1)
const statusFilter = ref('')
const company = ref('')
const boardQuery = ref('')
const dialog = ref(false)
const statusDialog = ref(false)
const statusSaving = ref(false)
const statusForm = ref({ id: 0, status: 'pending', note: '' })
const resumes = ref<ResumeListItem[]>([])
const jobs = ref<JobItem[]>([])
const dragId = ref<number | null>(null)
const overStatus = ref<string | null>(null)
const form = ref({
  company_name: '',
  job_title: '',
  location: '',
  salary_text: '',
  channel: '',
  status: 'pending',
  job_id: undefined as number | undefined,
  resume_id: undefined as number | undefined,
  notes: '',
})

const COL_COLORS: Record<string, string> = {
  pending: '#94A3B8',
  applied: '#2456F6',
  screening: '#6C5CE7',
  written_test: '#B26205',
  interviewing: '#6C5CE7',
  offered: '#0E9F6E',
  rejected: '#DA3A32',
  withdrawn: '#94A3B8',
}

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / 10)))

const filteredBoard = computed(() => {
  const q = boardQuery.value.trim().toLowerCase()
  if (!q) return board.value
  return board.value.map((col) => ({
    ...col,
    items: col.items.filter(
      (a) =>
        a.company_name.toLowerCase().includes(q) ||
        a.job_title.toLowerCase().includes(q),
    ),
  }))
})

const kpis = computed(() => {
  const all = board.value.flatMap((c) => c.items)
  return {
    total: all.length || total.value,
    interviewing: all.filter((a) => a.status === 'interviewing').length,
    offered: all.filter((a) => a.status === 'offered').length,
    pending: all.filter((a) => a.status === 'pending' || a.status === 'applied').length,
  }
})

function colColor(status: string) {
  return COL_COLORS[status] || '#94A3B8'
}

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    if (mode.value === 'board') {
      const { data } = await applicationBoardApi()
      board.value = data.data
    } else {
      const { data } = await listApplicationsApi({
        page: page.value,
        page_size: 10,
        status: statusFilter.value || undefined,
        company: company.value || undefined,
      })
      items.value = data.data.items
      total.value = data.data.total
    }
  } catch (err: unknown) {
    if (mode.value === 'board') board.value = []
    else {
      items.value = []
      total.value = 0
    }
    loadFailed.value = true
    ElMessage.error(errDetail(err, '加载投递失败'))
  } finally {
    loading.value = false
  }
}

function switchMode(next: 'board' | 'list') {
  mode.value = next
  void load()
}

function prevPage() {
  if (page.value <= 1) return
  page.value -= 1
  void load()
}

function nextPage() {
  if (page.value >= totalPages.value) return
  page.value += 1
  void load()
}

async function openCreate(presetStatus?: string) {
  form.value = {
    company_name: '',
    job_title: '',
    location: '',
    salary_text: '',
    channel: '',
    status: presetStatus || 'pending',
    job_id: route.query.jobId ? Number(route.query.jobId) : undefined,
    resume_id: route.query.resumeId ? Number(route.query.resumeId) : undefined,
    notes: '',
  }
  dialog.value = true
  try {
    const [r, j] = await Promise.all([listResumesApi(), listJobsApi({ page: 1, page_size: 50 })])
    resumes.value = r.data.data
    jobs.value = j.data.data.items
    if (form.value.job_id) {
      const job = jobs.value.find((x) => x.id === form.value.job_id)
      if (job) {
        form.value.company_name = job.company_name
        form.value.job_title = job.title
        form.value.location = job.location || ''
        form.value.salary_text = job.salary_text || ''
      }
    }
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '加载简历/岗位失败，可手工填写'))
  }
}

function onJobPick(id: number) {
  const j = jobs.value.find((x) => x.id === id)
  if (j) {
    form.value.company_name = j.company_name
    form.value.job_title = j.title
    form.value.location = j.location || ''
    form.value.salary_text = j.salary_text || ''
  }
}

async function save() {
  if (!form.value.company_name.trim() || !form.value.job_title.trim()) {
    ElMessage.warning('公司与岗位必填')
    return
  }
  try {
    await createApplicationApi(form.value)
    ElMessage.success('已创建投递记录')
    dialog.value = false
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '保存失败'))
  }
}

function changeStatus(row: ApplicationItem) {
  statusForm.value = { id: row.id, status: row.status, note: '' }
  statusDialog.value = true
}

async function saveStatus() {
  statusSaving.value = true
  try {
    const { id, status, note } = statusForm.value
    await patchApplicationStatusApi(id, status, note.trim() || undefined)
    ElMessage.success(`已更新为「${STATUS_LABELS[status] || status}」`)
    statusDialog.value = false
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '状态更新失败'))
  } finally {
    statusSaving.value = false
  }
}

async function onDelete(row: ApplicationItem) {
  try {
    await ElMessageBox.confirm(`删除投递「${row.job_title}」？`, '删除', { type: 'warning' })
  } catch {
    return
  }
  try {
    await deleteApplicationApi(row.id)
    ElMessage.success('已删除')
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '删除失败'))
  }
}

function onDragStart(id: number, e: DragEvent) {
  dragId.value = id
  e.dataTransfer?.setData('text/plain', String(id))
  if (e.dataTransfer) e.dataTransfer.effectAllowed = 'move'
}

function onDragEnd() {
  dragId.value = null
  overStatus.value = null
}

async function onDrop(status: string) {
  overStatus.value = null
  const id = dragId.value
  dragId.value = null
  if (id == null) return
  const all = board.value.flatMap((c) => c.items)
  const item = all.find((a) => a.id === id)
  if (!item || item.status === status) return
  try {
    await patchApplicationStatusApi(id, status, '看板拖拽更新')
    ElMessage.success(`已更新为「${STATUS_LABELS[status] || status}」`)
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '状态更新失败'))
    await load()
  }
}

onMounted(async () => {
  await load()
  if (route.query.create === '1') void openCreate()
})
</script>

<template>
  <div class="apps-page">
    <div v-if="loading" class="tiny faint apps-loading">加载中…</div>

    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">APPLICATION PIPELINE</span></div>
        <h1>投递管理</h1>
        <p class="sub">
          用看板管理每一次投递的状态与跟进。状态变更会写入历史，数据用于求职分析中心。
        </p>
      </div>
      <div class="page-actions">
        <button
          class="btn btn-outline"
          type="button"
          @click="switchMode(mode === 'board' ? 'list' : 'board')"
        >
          {{ mode === 'board' ? '列表视图' : '看板视图' }}
        </button>
        <button class="btn btn-primary" type="button" @click="openCreate()">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" width="16" height="16">
            <path d="M12 5v14M5 12h14" />
          </svg>
          新增投递
        </button>
      </div>
    </div>

    <div class="grid g-4 two-up apps-kpis">
      <div class="kpi">
        <div class="kpi-label"><span>投递记录</span></div>
        <div class="kpi-value">{{ kpis.total }}<small>个</small></div>
        <div class="kpi-foot">全量 {{ kpis.total }} 条</div>
      </div>
      <div class="kpi">
        <div class="kpi-label"><span>面试进行中</span></div>
        <div class="kpi-value">{{ kpis.interviewing }}<small>个</small></div>
        <div class="kpi-foot">状态=面试中</div>
      </div>
      <div class="kpi">
        <div class="kpi-label"><span>Offer</span></div>
        <div class="kpi-value">{{ kpis.offered }}<small>个</small></div>
        <div class="kpi-foot">状态=已录用</div>
      </div>
      <div class="kpi">
        <div class="kpi-label"><span>待处理</span></div>
        <div class="kpi-value">{{ kpis.pending }}<small>个</small></div>
        <div class="kpi-foot">待投递 + 已投递</div>
      </div>
    </div>

    <template v-if="mode === 'board'">
      <div v-if="!loading && loadFailed" class="empty apps-empty">
        <h4>加载失败，请重试</h4>
        <button class="btn btn-primary btn-sm" type="button" @click="load">重试</button>
      </div>
      <template v-else>
        <div class="toolbar apps-toolbar">
          <div class="search input-icon apps-search-board">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round">
              <circle cx="11" cy="11" r="7" /><path d="M20 20l-3.6-3.6" />
            </svg>
            <input v-model="boardQuery" class="input" placeholder="搜索公司或岗位" />
          </div>
          <span class="grow" />
          <span class="tiny faint">拖动卡片可修改状态</span>
        </div>

        <div class="kanban">
          <div
            v-for="col in filteredBoard"
            :key="col.status"
            class="kcol"
            :class="{ 'is-over': overStatus === col.status }"
            @dragover.prevent="overStatus = col.status"
            @dragleave="overStatus = overStatus === col.status ? null : overStatus"
            @drop.prevent="onDrop(col.status)"
          >
            <div class="kcol-head">
              <i class="dot" v-bind:style='{ background: colColor(col.status) }' />
              {{ col.label }}
              <span class="count">{{ col.items.length }}</span>
            </div>
            <div class="kcol-body">
              <div
                v-for="item in col.items"
                :key="item.id"
                class="kcard p-mid"
                :class="{ 'is-dragging': dragId === item.id }"
                draggable="true"
                @dragstart="onDragStart(item.id, $event)"
                @dragend="onDragEnd"
                @click="router.push(`/applications/${item.id}`)"
              >
                <div class="kc-top">
                  <div class="priority" />
                  <div class="grow">
                    <div class="kc-company">{{ item.company_name }}</div>
                    <h4>{{ item.job_title }}</h4>
                  </div>
                </div>
                <div class="kc-meta">
                  <span v-if="item.salary_text" class="mono kc-salary">{{ item.salary_text }}</span>
                  <span v-if="item.apply_date">· {{ item.apply_date }} 投递</span>
                  <span v-else class="badge kc-pending-badge">未投递</span>
                </div>
                <div class="kc-foot">
                  <span class="kc-note">{{ item.notes ? '有备注' : '无备注' }}</span>
                  <span>{{ item.channel || item.location || '—' }}</span>
                </div>
              </div>
            </div>
            <button class="kcol-add" type="button" @click="openCreate(col.status)">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" width="13" height="13">
                <path d="M12 5v14M5 12h14" />
              </svg>
              添加
            </button>
          </div>
        </div>
      </template>
    </template>

    <div v-else class="card">
      <div class="card-body">
        <div class="toolbar apps-toolbar">
          <div class="search input-icon apps-search-list">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
              <circle cx="11" cy="11" r="7" /><path d="M20 20l-3.6-3.6" />
            </svg>
            <input v-model="company" class="input" placeholder="公司" @keyup.enter="() => { page = 1; load() }" />
          </div>
          <select v-model="statusFilter" class="select apps-status-filter" @change="() => { page = 1; load() }">
            <option value="">全部状态</option>
            <option v-for="(lab, key) in STATUS_LABELS" :key="key" :value="key">{{ lab }}</option>
          </select>
          <button class="btn btn-primary btn-sm" type="button" @click="() => { page = 1; load() }">查询</button>
        </div>

        <div v-if="!loading && loadFailed" class="empty apps-empty">
          <h4>加载失败，请重试</h4>
          <button class="btn btn-primary btn-sm" type="button" @click="load">重试</button>
        </div>

        <div v-else-if="!loading && !items.length" class="empty">
          <h4>暂无投递记录</h4>
          <p>创建第一条投递，开始跟踪求职进度。</p>
          <button class="btn btn-primary btn-sm" type="button" @click="openCreate()">新增投递</button>
        </div>

        <template v-else-if="items.length">
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>公司</th>
                  <th>岗位</th>
                  <th>渠道</th>
                  <th>状态</th>
                  <th>投递日</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in items" :key="row.id">
                  <td><b>{{ row.company_name }}</b></td>
                  <td>{{ row.job_title }}</td>
                  <td class="muted">{{ row.channel || '—' }}</td>
                  <td>
                    <span class="badge badge-blue">{{ STATUS_LABELS[row.status] || row.status }}</span>
                  </td>
                  <td class="mono">{{ row.apply_date || '—' }}</td>
                  <td class="right">
                    <button class="btn btn-sm btn-ghost" type="button" @click="router.push(`/applications/${row.id}`)">详情</button>
                    <button class="btn btn-sm btn-ghost" type="button" @click="changeStatus(row)">改状态</button>
                    <button class="btn btn-sm btn-ghost apps-del-btn" type="button" @click="onDelete(row)">删除</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-if="total > 0" class="row-between apps-pager">
            <span class="tiny faint">共 {{ total }} 条 · 第 {{ page }} / {{ totalPages }} 页</span>
            <div class="pager-btns">
              <button type="button" :disabled="page <= 1" @click="prevPage">‹</button>
              <button class="is-active" type="button">{{ page }}</button>
              <button type="button" :disabled="page >= totalPages" @click="nextPage">›</button>
            </div>
          </div>
        </template>
      </div>
    </div>

    <el-dialog v-model="dialog" title="新增投递" :width="'min(560px, 94vw)'" class="apps-dialog">
      <el-form label-width="90px">
        <el-form-item label="关联岗位">
          <el-select
            v-model="form.job_id"
            clearable
            filterable
            class="apps-full-select"
            @change="onJobPick"
          >
            <el-option v-for="j in jobs" :key="j.id" :label="j.title" :value="j.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="关联简历">
          <el-select v-model="form.resume_id" clearable class="apps-full-select">
            <el-option v-for="r in resumes" :key="r.id" :label="r.title" :value="r.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="公司" required><el-input v-model="form.company_name" /></el-form-item>
        <el-form-item label="岗位" required><el-input v-model="form.job_title" /></el-form-item>
        <el-form-item label="地点"><el-input v-model="form.location" /></el-form-item>
        <el-form-item label="薪资"><el-input v-model="form.salary_text" /></el-form-item>
        <el-form-item label="渠道"><el-input v-model="form.channel" /></el-form-item>
        <el-form-item label="状态">
          <el-select v-model="form.status" class="apps-full-select">
            <el-option v-for="(lab, key) in STATUS_LABELS" :key="key" :label="lab" :value="key" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="form.notes" type="textarea" /></el-form-item>
      </el-form>
      <template #footer>
        <button class="btn btn-outline" type="button" @click="dialog = false">取消</button>
        <button class="btn btn-primary" type="button" @click="save">保存</button>
      </template>
    </el-dialog>

    <el-dialog v-model="statusDialog" title="更新状态" :width="'min(420px, 94vw)'" class="apps-dialog">
      <el-form label-width="72px">
        <el-form-item label="状态">
          <el-select v-model="statusForm.status" class="apps-full-select">
            <el-option v-for="(lab, key) in STATUS_LABELS" :key="key" :label="lab" :value="key" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="statusForm.note" type="textarea" placeholder="可选，将写入状态历史" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <button class="btn btn-outline" type="button" @click="statusDialog = false">取消</button>
        <button class="btn btn-primary" type="button" :disabled="statusSaving" @click="saveStatus">确认</button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.apps-page {
  min-width: 0;
}
.apps-loading {
  margin-bottom: 12px;
}
.apps-kpis {
  margin-bottom: 16px;
}
.apps-toolbar {
  margin-bottom: 12px;
}
.apps-search-board {
  max-width: 280px;
}
.apps-search-list {
  max-width: 220px;
}
.apps-status-filter {
  width: 140px;
  height: 34px;
}
.apps-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 28px 16px;
}
.kc-salary {
  color: #b26205;
}
.kc-pending-badge {
  height: 17px;
  font-size: 9px;
}
.apps-del-btn {
  color: var(--red);
}
.apps-pager {
  margin-top: 12px;
  flex-wrap: wrap;
  gap: 8px;
}
.apps-full-select {
  width: 100%;
}

:deep(.apps-dialog .el-select) {
  width: 100%;
}

@media (max-width: 768px) {
  .apps-toolbar {
    flex-wrap: wrap;
  }
  .apps-search-board,
  .apps-search-list {
    max-width: 100%;
    width: 100%;
  }
  .page-actions {
    flex-wrap: wrap;
  }
}
</style>
