<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  createJobApi,
  deleteJobApi,
  emptyJobPayload,
  extractJdApi,
  favoriteJobApi,
  listJobsApi,
  unfavoriteJobApi,
  updateJobApi,
  type JobItem,
  type JobPayload,
} from '@/api/job'

const router = useRouter()
const loading = ref(false)
const items = ref<JobItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(10)

const HOT = ['AI 应用开发', '大模型', 'Python 后端', '全栈', '远程']
const CITIES = ['上海', '杭州', '北京', '深圳', '成都']

const filters = reactive({
  q: '',
  location: '',
  education: '',
  years_min: undefined as number | undefined,
  favorite_only: false,
  salary: '' as '' | 'lt20' | '20-30' | '30-40' | 'gt40',
  exp: '',
})

const dialogVisible = ref(false)
const dialogMode = ref<'form' | 'paste'>('form')
const saving = ref(false)
const editingId = ref<number | null>(null)
const form = ref<JobPayload>(emptyJobPayload())
const skillsText = ref('')
const niceSkillsText = ref('')
const extracting = ref(false)

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

function isCancel(err: unknown) {
  const a = String((err as { action?: string })?.action || '')
  const m = String((err as Error)?.message || err || '')
  return a === 'cancel' || a === 'close' || m === 'cancel' || m === 'close'
}

/** Parse a mid-point salary (K) from numeric fields or salary_text. null = unknown. */
function salaryMid(j: JobItem): number | null {
  if (j.salary_min != null && j.salary_max != null) return (j.salary_min + j.salary_max) / 2
  if (j.salary_min != null) return j.salary_min
  if (j.salary_max != null) return j.salary_max

  const text = (j.salary_text || '').trim()
  if (!text) return null

  const range = text.match(/(\d+(?:\.\d+)?)\s*[-~—至]\s*(\d+(?:\.\d+)?)/)
  if (range) {
    const a = Number(range[1])
    const b = Number(range[2])
    if (!Number.isNaN(a) && !Number.isNaN(b)) return (a + b) / 2
  }
  const single = text.match(/(\d+(?:\.\d+)?)\s*[Kk千]/)
  if (single) {
    const v = Number(single[1])
    if (!Number.isNaN(v)) return v
  }
  return null
}

function matchSalaryFilter(mid: number | null, salary: typeof filters.salary) {
  if (!salary) return true
  if (mid == null) return false
  if (salary === 'lt20') return mid < 20
  if (salary === '20-30') return mid >= 20 && mid < 30
  if (salary === '30-40') return mid >= 30 && mid < 40
  if (salary === 'gt40') return mid >= 40
  return true
}

const displayItems = computed(() => {
  let list = items.value
  if (filters.salary) {
    list = list.filter((j) => matchSalaryFilter(salaryMid(j), filters.salary))
  }
  if (filters.exp) {
    const q = filters.exp.replace(/\s/g, '')
    list = list.filter(
      (j) =>
        (j.years_text || '').replace(/\s/g, '').includes(q) ||
        String(j.years_min || '').includes(q[0]),
    )
  }
  return list
})

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)))

const pageWindow = computed(() => {
  const tp = totalPages.value
  const cur = page.value
  const start = Math.max(1, Math.min(cur - 2, tp - 4))
  const end = Math.min(tp, start + 4)
  const pages: number[] = []
  for (let p = Math.max(1, start); p <= end; p += 1) pages.push(p)
  return {
    pages,
    showStartEllipsis: pages[0] > 1,
    showEndEllipsis: (pages[pages.length - 1] || 0) < tp,
  }
})

async function load() {
  loading.value = true
  try {
    const { data } = await listJobsApi({
      q: filters.q || undefined,
      location: filters.location || undefined,
      education: filters.education || undefined,
      years_min: filters.years_min,
      favorite_only: filters.favorite_only || undefined,
      page: page.value,
      page_size: pageSize.value,
    })
    items.value = data.data.items
    total.value = data.data.total
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '岗位列表加载失败'))
  } finally {
    loading.value = false
  }
}

function applySearch() {
  page.value = 1
  void load()
}

function setHot(h: string) {
  filters.q = filters.q === h ? '' : h
  applySearch()
}

function onExpChange() {
  if (filters.exp.includes('3')) filters.years_min = 3
  else if (filters.exp.includes('5')) filters.years_min = 5
  else filters.years_min = undefined
  applySearch()
}

function resetFilters() {
  filters.q = ''
  filters.location = ''
  filters.education = ''
  filters.years_min = undefined
  filters.favorite_only = false
  filters.salary = ''
  filters.exp = ''
  page.value = 1
  void load()
  ElMessage.success('筛选条件已重置')
}

function openCreate() {
  dialogMode.value = 'form'
  editingId.value = null
  form.value = emptyJobPayload()
  skillsText.value = ''
  niceSkillsText.value = ''
  dialogVisible.value = true
}

function openPaste() {
  dialogMode.value = 'paste'
  editingId.value = null
  form.value = emptyJobPayload()
  skillsText.value = ''
  niceSkillsText.value = ''
  dialogVisible.value = true
}

function openEdit(row: JobItem) {
  dialogMode.value = 'form'
  editingId.value = row.id
  form.value = {
    title: row.title,
    company_name: row.company_name,
    industry: row.industry || '',
    location: row.location || '',
    salary_min: row.salary_min,
    salary_max: row.salary_max,
    salary_negotiable: row.salary_negotiable,
    salary_text: row.salary_text || '',
    education_requirement: row.education_requirement || '',
    years_min: row.years_min,
    years_max: row.years_max,
    years_text: row.years_text || '',
    job_type: row.job_type,
    description: row.description || '',
    responsibilities: row.responsibilities || '',
    requirements: row.requirements || '',
    required_skills: [...row.required_skills],
    nice_to_have_skills: [...row.nice_to_have_skills],
    source: row.source || '',
    raw_jd_text: row.raw_jd_text || '',
    status: row.status,
  }
  skillsText.value = row.required_skills.join('、')
  niceSkillsText.value = row.nice_to_have_skills.join('、')
  dialogVisible.value = true
}

function parseSkills(text: string): string[] {
  return text
    .split(/[,，、;；\n]+/)
    .map((s) => s.trim())
    .filter(Boolean)
}

async function onExtract() {
  if (!form.value.raw_jd_text?.trim()) {
    ElMessage.warning('请先粘贴原始 JD 文本')
    return
  }
  extracting.value = true
  try {
    const { data } = await extractJdApi(form.value.raw_jd_text)
    const r = data.data
    if (r.title) form.value.title = r.title
    if (r.company_name) form.value.company_name = r.company_name
    if (r.location) form.value.location = r.location
    if (r.education_requirement) form.value.education_requirement = r.education_requirement
    if (r.years_text) form.value.years_text = r.years_text
    if (r.required_skills.length) skillsText.value = r.required_skills.join('、')
    if (r.nice_to_have_skills.length) niceSkillsText.value = r.nice_to_have_skills.join('、')
    ElMessage.success('规则提取完成，请人工核对后保存')
    if (r.notes?.length) ElMessage.info(r.notes[0])
    dialogMode.value = 'form'
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '提取失败'))
  } finally {
    extracting.value = false
  }
}

async function onSave() {
  if (!form.value.title.trim() || !form.value.company_name.trim()) {
    ElMessage.warning('岗位名称与公司名称必填')
    return
  }
  form.value.required_skills = parseSkills(skillsText.value)
  form.value.nice_to_have_skills = parseSkills(niceSkillsText.value)
  saving.value = true
  try {
    if (editingId.value) {
      await updateJobApi(editingId.value, form.value)
      ElMessage.success('岗位已更新')
    } else {
      await createJobApi(form.value)
      ElMessage.success('岗位已创建')
    }
    dialogVisible.value = false
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '保存失败'))
  } finally {
    saving.value = false
  }
}

async function onDelete(row: JobItem) {
  try {
    await ElMessageBox.confirm(`确认删除岗位「${row.title}」？`, '删除岗位', { type: 'warning' })
  } catch (err: unknown) {
    if (isCancel(err)) return
    return
  }
  try {
    await deleteJobApi(row.id)
    ElMessage.success('已删除')
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '删除失败'))
  }
}

async function toggleFavorite(row: JobItem, e?: Event) {
  e?.stopPropagation()
  try {
    if (row.is_favorite) {
      await unfavoriteJobApi(row.id)
      ElMessage.success('已取消收藏')
    } else {
      await favoriteJobApi(row.id)
      ElMessage.success('已收藏')
    }
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '收藏操作失败'))
  }
}

function salaryLabel(row: JobItem) {
  if (row.salary_negotiable) return row.salary_text || '面议'
  if (row.salary_min != null && row.salary_max != null) {
    return `${row.salary_min}-${row.salary_max}K`
  }
  if (row.salary_min != null) return `${row.salary_min}K 起`
  if (row.salary_max != null) return `最高 ${row.salary_max}K`
  return row.salary_text || '—'
}

function sourceLabel(row: JobItem) {
  const src = (row.source || '').trim()
  if (src === 'demo') return '演示数据'
  if (src === '手动录入') return '手动录入'
  if (!src) return row.job_type || '手动'
  return src
}

function logoText(row: JobItem) {
  return (row.company_name || '?').slice(0, 1)
}

function goPage(p: number) {
  if (p < 1 || p > totalPages.value) return
  page.value = p
  void load()
}

onMounted(load)
</script>

<template>
  <div class="jobs-page">
    <div v-if="loading" class="tiny faint jobs-loading">加载中…</div>

    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">JOB DISCOVERY</span></div>
        <h1>岗位中心</h1>
        <p class="sub">
          按城市、经验与学历筛选岗位，收藏后可进入匹配分析。支持手动录入与粘贴 JD 规则提取（结果需人工核对）。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn btn-outline" type="button" @click="openCreate">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" width="16" height="16">
            <path d="M12 5v14M5 12h14" />
          </svg>
          添加自定义岗位
        </button>
        <button class="btn btn-primary" type="button" @click="openPaste">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" width="16" height="16">
            <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" /><path d="M14 3v5h5" />
          </svg>
          粘贴招聘 JD
        </button>
      </div>
    </div>

    <div class="filter-card">
      <div class="filter-row">
        <div class="filter-search input-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round">
            <circle cx="11" cy="11" r="7" /><path d="M20 20l-3.6-3.6" />
          </svg>
          <input
            v-model="filters.q"
            class="input"
            placeholder="搜索岗位名称、公司或技能关键词"
            @keyup.enter="applySearch"
          />
        </div>
        <button class="btn btn-outline btn-sm" type="button" @click="router.push('/match')">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" width="14" height="14">
            <circle cx="12" cy="12" r="8" /><circle cx="12" cy="12" r="3" /><path d="M12 2v2M12 20v2M2 12h2M20 12h2" />
          </svg>
          去匹配分析
        </button>
        <span class="badge">{{ total }} 个岗位</span>
      </div>

      <div class="filter-row">
        <div class="row gap-6 wrap filter-hot">
          <button
            v-for="h in HOT"
            :key="h"
            class="chip-toggle"
            :class="{ 'is-on': filters.q === h }"
            type="button"
            @click="setHot(h)"
          >
            {{ h }}
          </button>
        </div>
        <button
          class="chip-toggle"
          :class="{ 'is-on': filters.favorite_only }"
          type="button"
          @click="filters.favorite_only = !filters.favorite_only; applySearch()"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" width="14" height="14">
            <path d="M12 3.5l2.7 5.6 6.1.8-4.5 4.2 1.1 6-5.4-2.9-5.4 2.9 1.1-6L3.2 9.9l6.1-.8L12 3.5z" />
          </svg>
          只看收藏
        </button>
      </div>

      <div class="filter-row">
        <select v-model="filters.location" class="select" @change="applySearch">
          <option value="">全部城市</option>
          <option v-for="c in CITIES" :key="c" :value="c">{{ c }}</option>
        </select>
        <div class="filter-salary">
          <select v-model="filters.salary" class="select">
            <option value="">薪资不限</option>
            <option value="lt20">20K 以下</option>
            <option value="20-30">20-30K</option>
            <option value="30-40">30-40K</option>
            <option value="gt40">40K 以上</option>
          </select>
          <span class="tiny faint">按薪资文本估算，仅筛选当前页</span>
        </div>
        <select v-model="filters.exp" class="select" @change="onExpChange">
          <option value="">经验不限</option>
          <option value="3-5年">3-5 年</option>
          <option value="5-8年">5-8 年</option>
        </select>
        <select v-model="filters.education" class="select" @change="applySearch">
          <option value="">学历不限</option>
          <option value="大专">大专</option>
          <option value="本科">本科</option>
          <option value="硕士">硕士</option>
          <option value="博士">博士</option>
        </select>
        <span class="grow" />
        <span class="tiny faint">
          共 <b class="mono jobs-count">{{ displayItems.length }}</b> 个本页岗位 · 总计 {{ total }}
        </span>
        <button class="btn btn-sm btn-ghost" type="button" @click="resetFilters">重置</button>
      </div>
    </div>

    <div v-if="!loading && !displayItems.length" class="empty">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="7" width="18" height="13" rx="2" /><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
      </svg>
      <template v-if="total === 0">
        <h4>还没有岗位</h4>
        <p>粘贴一份招聘 JD，或手动添加岗位后再做匹配分析。</p>
        <button class="btn btn-primary btn-sm" type="button" @click="openPaste">粘贴招聘 JD</button>
      </template>
      <template v-else>
        <h4>当前筛选在本页没有匹配岗位</h4>
        <p>试试放宽薪资或其它筛选条件。</p>
        <button class="btn btn-outline btn-sm" type="button" @click="resetFilters">重置筛选</button>
      </template>
    </div>

    <div v-else-if="displayItems.length" class="job-list">
      <div
        v-for="j in displayItems"
        :key="j.id"
        class="job-card"
        @click="router.push(`/jobs/${j.id}`)"
      >
        <div class="job-logo">{{ logoText(j) }}</div>
        <div class="job-main">
          <div class="job-title-row">
            <h3>{{ j.title }}</h3>
            <span class="job-salary">{{ salaryLabel(j) }}</span>
            <span v-if="j.is_favorite" class="badge badge-amber job-fav-badge">已收藏</span>
          </div>
          <div class="job-meta">
            <span class="strong job-company">{{ j.company_name }}</span>
            <i class="sep" />
            <span>{{ j.location || '地点待定' }}</span>
            <i class="sep" />
            <span>{{ j.years_text || (j.years_min != null ? `${j.years_min}+年` : '经验不限') }}</span>
            <i class="sep" />
            <span>{{ j.education_requirement || '学历不限' }}</span>
            <i class="sep" />
            <span>{{ (j.updated_at || '').slice(0, 10) }}</span>
          </div>
          <p class="job-desc clamp-2">
            {{ j.description || j.responsibilities || j.requirements || '暂无岗位描述' }}
          </p>
          <div class="row gap-6 wrap job-skills">
            <span v-for="t in j.required_skills.slice(0, 5)" :key="t" class="chip">{{ t }}</span>
            <span v-if="j.required_skills.length > 5" class="tiny faint">+{{ j.required_skills.length - 5 }}</span>
          </div>
        </div>
        <div class="job-side" @click.stop>
          <button
            class="fav-btn"
            :class="{ 'is-on': j.is_favorite }"
            type="button"
            aria-label="收藏"
            @click="toggleFavorite(j, $event)"
          >
            <svg
              viewBox="0 0 24 24"
              :fill="j.is_favorite ? 'currentColor' : 'none'"
              stroke="currentColor"
              stroke-width="1.7"
              stroke-linejoin="round"
            >
              <path d="M12 3.5l2.7 5.6 6.1.8-4.5 4.2 1.1 6-5.4-2.9-5.4 2.9 1.1-6L3.2 9.9l6.1-.8L12 3.5z" />
            </svg>
          </button>
          <button
            class="btn btn-sm btn-soft"
            type="button"
            @click="router.push({ path: '/match', query: { jobId: String(j.id) } })"
          >
            匹配
          </button>
          <span class="tiny faint">{{ sourceLabel(j) }}</span>
          <div class="row gap-4 job-side-actions">
            <button class="btn btn-sm btn-ghost" type="button" @click="openEdit(j)">编辑</button>
            <button class="btn btn-sm btn-ghost job-del" type="button" @click="onDelete(j)">删除</button>
          </div>
        </div>
      </div>
    </div>

    <div v-if="total > 0" class="row-between mt-20">
      <span class="tiny faint">第 {{ page }} / {{ totalPages }} 页 · 共 {{ total }} 个岗位</span>
      <div class="pager-btns">
        <button type="button" :disabled="page <= 1" @click="goPage(page - 1)">‹</button>
        <span v-if="pageWindow.showStartEllipsis" class="pager-ellipsis">…</span>
        <button
          v-for="p in pageWindow.pages"
          :key="p"
          type="button"
          :class="{ 'is-active': page === p }"
          @click="goPage(p)"
        >
          {{ p }}
        </button>
        <span v-if="pageWindow.showEndEllipsis" class="pager-ellipsis">…</span>
        <button type="button" :disabled="page >= totalPages" @click="goPage(page + 1)">›</button>
      </div>
    </div>

    <div class="card card-pad mt-16 tip-card">
      <div class="row gap-16 wrap">
        <div class="list-icon blue tip-icon">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 3l1.8 4.8L19 9.5l-4 3.2L16.2 18 12 15.2 7.8 18l1.2-5.3-4-3.2 5.2-1.7L12 3z" />
          </svg>
        </div>
        <div class="grow tip-body">
          <b class="tip-title">不只看匹配分，也要看岗位是否真实</b>
          <p class="tiny muted tip-text">
            建议优先查看 JD 中的职责边界与团队阶段；匹配分反映技能与经验的规则重合度，需结合人工判断。
          </p>
        </div>
        <button class="btn btn-outline btn-sm" type="button" @click="router.push('/advisor')">问问 AI 顾问</button>
      </div>
    </div>

    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? '编辑岗位' : dialogMode === 'paste' ? '粘贴招聘 JD' : '添加自定义岗位'"
      :width="'min(780px, 94vw)'"
      destroy-on-close
      class="jobs-dialog"
    >
      <div class="banner banner-info dialog-banner">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" width="16" height="16">
          <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16h.01" />
        </svg>
        <div>
          {{
            dialogMode === 'paste'
              ? '粘贴 JD 后可做规则提取：不确定字段会留空，保存前请人工修正。'
              : '用于记录在其他渠道看到的岗位，方便后续匹配与投递跟踪。'
          }}
        </div>
      </div>
      <el-form label-width="100px">
        <el-form-item label="原始 JD">
          <el-input v-model="form.raw_jd_text" type="textarea" :rows="4" placeholder="可粘贴完整 JD 文本" />
          <button
            class="btn btn-outline btn-sm dialog-extract"
            type="button"
            :class="{ 'btn-loading': extracting }"
            :disabled="extracting"
            @click="onExtract"
          >
            规则提取字段
          </button>
        </el-form-item>
        <el-form-item label="岗位名称" required>
          <el-input v-model="form.title" />
        </el-form-item>
        <el-form-item label="公司名称" required>
          <el-input v-model="form.company_name" />
        </el-form-item>
        <el-row :gutter="12">
          <el-col :span="8">
            <el-form-item label="行业"><el-input v-model="form.industry" /></el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="地点"><el-input v-model="form.location" /></el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="类型">
              <el-select v-model="form.job_type" class="dialog-field">
                <el-option label="全职" value="全职" />
                <el-option label="兼职" value="兼职" />
                <el-option label="实习" value="实习" />
                <el-option label="合同工" value="合同工" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>
        <el-row :gutter="12">
          <el-col :span="8">
            <el-form-item label="薪资下限">
              <el-input-number v-model="form.salary_min" :min="0" controls-position="right" class="dialog-field" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="薪资上限">
              <el-input-number v-model="form.salary_max" :min="0" controls-position="right" class="dialog-field" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="面议">
              <el-switch v-model="form.salary_negotiable" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="薪资说明"><el-input v-model="form.salary_text" placeholder="如 20-35K·16薪 或 面议" /></el-form-item>
        <el-row :gutter="12">
          <el-col :span="8">
            <el-form-item label="学历">
              <el-input v-model="form.education_requirement" placeholder="本科" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="年限下限">
              <el-input-number v-model="form.years_min" :min="0" :max="50" controls-position="right" class="dialog-field" />
            </el-form-item>
          </el-col>
          <el-col :span="8">
            <el-form-item label="年限文本">
              <el-input v-model="form.years_text" placeholder="3-5年" />
            </el-form-item>
          </el-col>
        </el-row>
        <el-form-item label="必需技能">
          <el-input v-model="skillsText" placeholder="用顿号或逗号分隔，如 Python、FastAPI、MySQL" />
        </el-form-item>
        <el-form-item label="加分技能">
          <el-input v-model="niceSkillsText" placeholder="用顿号或逗号分隔" />
        </el-form-item>
        <el-form-item label="岗位描述">
          <el-input v-model="form.description" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="岗位职责">
          <el-input v-model="form.responsibilities" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="任职要求">
          <el-input v-model="form.requirements" type="textarea" :rows="2" />
        </el-form-item>
        <el-form-item label="来源"><el-input v-model="form.source" /></el-form-item>
      </el-form>
      <template #footer>
        <button class="btn btn-outline" type="button" @click="dialogVisible = false">取消</button>
        <button class="btn btn-primary" type="button" :class="{ 'btn-loading': saving }" :disabled="saving" @click="onSave">
          保存
        </button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.jobs-page {
  min-width: 0;
}
.jobs-loading {
  margin-bottom: 12px;
}
.filter-hot {
  flex: 1;
}
.filter-salary {
  display: flex;
  flex-direction: column;
  gap: 4px;
  align-items: flex-start;
}
.jobs-count {
  color: var(--ink);
}
.job-fav-badge {
  height: 19px;
  font-size: 10px;
}
.job-company {
  color: var(--ink-2);
}
.job-skills {
  margin-top: 9px;
}
.job-side-actions {
  margin-top: 4px;
}
.job-del {
  color: var(--red);
}
.pager-ellipsis {
  min-width: 27px;
  height: 27px;
  display: grid;
  place-items: center;
  font-size: 11.5px;
  color: var(--faint);
}
.tip-card {
  background: linear-gradient(120deg, #f8faff, #eff4ff);
  border-color: #e1e9fb;
}
.tip-icon {
  width: 40px;
  height: 40px;
}
.tip-body {
  min-width: 220px;
}
.tip-title {
  font-size: 13px;
}
.tip-text {
  margin-top: 3px;
  line-height: 1.6;
}
.dialog-banner {
  margin-bottom: 12px;
}
.dialog-extract {
  margin-top: 8px;
}
.dialog-field {
  width: 100%;
}

@media (max-width: 768px) {
  .filter-salary {
    width: 100%;
  }
  .tip-body {
    min-width: 0;
  }
}
</style>
