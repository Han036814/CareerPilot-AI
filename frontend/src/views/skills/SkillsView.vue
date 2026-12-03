<script setup lang="ts">
import { nextTick, onActivated, onBeforeUnmount, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  confirmSkillApi,
  createSkillApi,
  deleteSkillApi,
  listSkillsApi,
  skillsOverviewApi,
  syncSkillsFromResumeApi,
  type SkillItem,
  type SkillOverview,
} from '@/api/skill'
import { listResumesApi, type ResumeListItem } from '@/api/resume'
import { useTaskBadgeStore } from '@/stores/taskBadge'

defineOptions({ name: 'SkillsView' })

const taskBadge = useTaskBadgeStore()

const CATEGORY_OPTIONS = [
  { value: 'programming_language', label: '编程语言' },
  { value: 'backend', label: '后端开发' },
  { value: 'frontend', label: '前端开发' },
  { value: 'database', label: '数据库' },
  { value: 'devtools', label: '开发工具' },
  { value: 'devops', label: '运维与部署' },
  { value: 'testing', label: '测试技术' },
  { value: 'project_mgmt', label: '项目管理' },
  { value: 'soft_skill', label: '软技能' },
  { value: 'other', label: '其他' },
] as const

const STATUS_OPTIONS = [
  { value: 'evidenced', label: '简历已体现' },
  { value: 'learning', label: '学习中' },
  { value: 'to_learn', label: '待学习' },
  { value: 'insufficient', label: '信息不足' },
] as const

const CATEGORY_MAP: Record<string, string> = {
  programming_language: '编程语言',
  backend: '后端开发',
  frontend: '前端开发',
  database: '数据库',
  devtools: '开发工具',
  devops: '运维与部署',
  testing: '测试技术',
  project_mgmt: '项目管理',
  soft_skill: '软技能',
  other: '其他',
  language: '编程语言',
  ai: 'AI / 大模型',
  framework: '框架',
}

const SOURCE_MAP: Record<string, string> = {
  resume_extracted: '简历解析',
  job_match: '岗位匹配',
  user_confirmed: '用户确认',
  user_manual: '手动添加',
  learning_completed: '学习完成',
  demo: '演示数据',
}

const router = useRouter()
const loading = ref(false)
const loadFailed = ref(false)
const isNarrow = ref(false)
const overview = ref<SkillOverview | null>(null)
const skills = ref<SkillItem[]>([])
const resumes = ref<ResumeListItem[]>([])
const syncResumeId = ref<number | undefined>()
const dialog = ref(false)
const form = ref({ skill_name: '', category: 'other', status: 'to_learn', note: '' })
const chartRef = ref<HTMLElement | null>(null)
let chart: echarts.ECharts | null = null
let media: MediaQueryList | null = null

function isPureChinese(text: string) {
  return text.length > 0 && !/[A-Za-z]/.test(text)
}

function categoryLabel(cat?: string | null, label?: string | null) {
  const lab = (label || '').trim()
  if (lab && isPureChinese(lab)) return lab
  const key = (cat || lab || '').trim()
  if (!key) return '—'
  return CATEGORY_MAP[key] || lab || key
}

function sourceLabel(source?: string | null) {
  const src = (source || '').trim()
  if (!src) return '—'
  return SOURCE_MAP[src] || src
}

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

function onMediaChange(e: MediaQueryListEvent | MediaQueryList) {
  isNarrow.value = e.matches
}

function onResize() {
  chart?.resize()
}

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    const [o, s, r] = await Promise.all([skillsOverviewApi(), listSkillsApi(), listResumesApi()])
    overview.value = o.data.data
    skills.value = s.data.data
    resumes.value = r.data.data
    syncResumeId.value = resumes.value[0]?.id
    await nextTick()
    renderChart()
  } catch (err: unknown) {
    overview.value = null
    skills.value = []
    loadFailed.value = true
    ElMessage.error(errDetail(err, '技能数据加载失败'))
  } finally {
    loading.value = false
  }
}

function renderChart() {
  if (!chartRef.value || !overview.value) return
  chart?.dispose()
  chart = echarts.init(chartRef.value)
  const dist = overview.value.category_distribution || []
  const data = dist.map((x) => ({
    name: categoryLabel(x.category, x.name),
    value: x.value,
  }))
  chart.setOption({
    title: { text: '技能分类分布', left: 0, textStyle: { fontSize: 14 } },
    tooltip: { trigger: 'item' },
    legend: { bottom: 0, type: 'scroll' },
    series: [{ type: 'pie', radius: ['35%', '58%'], center: ['50%', '46%'], data }],
    graphic: data.length
      ? undefined
      : { type: 'text', left: 'center', top: 'middle', style: { text: '暂无数据', fill: '#999' } },
  })
}

async function sync() {
  if (!syncResumeId.value) {
    ElMessage.warning('请先选择简历')
    return
  }
  try {
    const { data } = await syncSkillsFromResumeApi(syncResumeId.value)
    ElMessage.success(data.data.message || `新增 ${data.data.created}，更新 ${data.data.updated}`)
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '同步失败'))
  }
}

async function create() {
  if (!form.value.skill_name.trim()) {
    ElMessage.warning('请填写技能名称')
    return
  }
  try {
    await createSkillApi(form.value)
    ElMessage.success('已添加')
    dialog.value = false
    form.value = { skill_name: '', category: 'other', status: 'to_learn', note: '' }
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '添加失败'))
  }
}

async function confirm(row: SkillItem) {
  try {
    await ElMessageBox.confirm(
      `确认将「${row.skill_name}」标记为用户已确认掌握？系统不会把它伪装成简历解析结果。`,
      '确认掌握',
    )
  } catch {
    return
  }
  try {
    await confirmSkillApi(row.id)
    ElMessage.success('已记录用户确认')
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '确认失败'))
  }
}

async function remove(row: SkillItem) {
  try {
    await ElMessageBox.confirm(`删除技能「${row.skill_name}」？历史将保留。`, '删除')
  } catch {
    return
  }
  try {
    await deleteSkillApi(row.id)
    ElMessage.success('已删除')
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '删除失败'))
  }
}

onActivated(() => {
  taskBadge.clear('skills')
})

onMounted(() => {
  taskBadge.clear('skills')
  media = window.matchMedia('(max-width: 900px)')
  onMediaChange(media)
  media.addEventListener('change', onMediaChange)
  window.addEventListener('resize', onResize)
  void load()
})

onBeforeUnmount(() => {
  media?.removeEventListener('change', onMediaChange)
  media = null
  window.removeEventListener('resize', onResize)
})

onUnmounted(() => chart?.dispose())
</script>

<template>
  <div v-loading="loading" class="skills-page">
    <div class="page-hero">
      <div>
        <h1>职业技能画像</h1>
        <p>简历体现 ≠ 已验证掌握。仅用户主动确认后才记为已确认。</p>
      </div>
      <div class="hero-actions">
        <el-select v-model="syncResumeId" placeholder="选择简历" class="sync-select">
          <el-option v-for="r in resumes" :key="r.id" :label="r.title" :value="r.id" />
        </el-select>
        <el-button @click="sync">从简历同步</el-button>
        <el-button @click="router.push('/skills/gap')">技能差距</el-button>
        <el-button type="primary" class="cp-btn-primary" @click="dialog = true">添加技能</el-button>
      </div>
    </div>

    <div class="stat-grid" v-if="overview">
      <div class="cp-card stat"><div class="n">{{ overview.total }}</div><div class="l">技能总数</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.evidenced_count }}</div><div class="l">简历已体现</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.confirmed_count }}</div><div class="l">用户已确认</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.learning_count }}</div><div class="l">学习中</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.to_learn_count }}</div><div class="l">待学习</div></div>
    </div>

    <div class="grid-2 skills-grid">
      <div class="cp-card section-card"><div ref="chartRef" class="chart-box" /></div>
      <div class="cp-card section-card">
        <h3>说明</h3>
        <ul class="muted">
          <li v-for="(v, k) in overview?.metric_notes || {}" :key="k">{{ v }}</li>
        </ul>
        <el-button type="primary" link @click="router.push('/learning')">去学习路线</el-button>
      </div>
    </div>

    <div class="cp-card section-card">
      <div v-if="!loading && loadFailed" class="empty skills-empty">
        <h4>加载失败，请重试</h4>
        <button class="btn btn-primary btn-sm" type="button" @click="load">重试</button>
      </div>
      <el-empty v-else-if="!loading && !skills.length" description="暂无技能，可从简历同步或手动添加" />
      <el-table v-else-if="skills.length" :data="skills" stripe>
        <el-table-column prop="skill_name" label="技能" min-width="120" />
        <el-table-column label="分类" width="110">
          <template #default="{ row }">
            {{ categoryLabel((row as SkillItem).category, (row as SkillItem).category_label) }}
          </template>
        </el-table-column>
        <el-table-column prop="status_label" label="状态" width="110" />
        <el-table-column label="来源" width="140">
          <template #default="{ row }">{{ sourceLabel((row as SkillItem).source) }}</template>
        </el-table-column>
        <el-table-column v-if="!isNarrow" prop="note" label="备注" min-width="160" show-overflow-tooltip />
        <el-table-column label="操作" :width="isNarrow ? 120 : 180" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="(row as SkillItem).status !== 'confirmed'"
              link
              type="primary"
              @click="confirm(row as SkillItem)"
            >确认掌握</el-button>
            <el-button link type="danger" @click="remove(row as SkillItem)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <el-dialog v-model="dialog" title="添加技能" :width="'min(480px, 94vw)'">
      <el-form label-width="80px">
        <el-form-item label="名称"><el-input v-model="form.skill_name" /></el-form-item>
        <el-form-item label="分类">
          <el-select v-model="form.category" class="full-select">
            <el-option
              v-for="opt in CATEGORY_OPTIONS"
              :key="opt.value"
              :label="opt.label"
              :value="opt.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="form.status" class="full-select">
            <el-option
              v-for="opt in STATUS_OPTIONS"
              :key="opt.value"
              :label="opt.label"
              :value="opt.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="备注"><el-input v-model="form.note" type="textarea" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" class="cp-btn-primary" @click="create">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.skills-page {
  min-width: 0;
}
.hero-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.sync-select {
  width: 180px;
}
.skills-grid {
  margin-bottom: 14px;
}
.chart-box {
  height: 280px;
  min-width: 0;
}
.skills-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 28px 16px;
}
.full-select {
  width: 100%;
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 12px;
  margin-bottom: 14px;
}
.stat {
  padding: 14px;
  text-align: center;
}
.stat .n {
  font-size: 22px;
  font-weight: 700;
  color: var(--blue);
}
.stat .l {
  font-size: 12px;
  color: var(--muted);
}

@media (max-width: 900px) {
  .stat-grid {
    grid-template-columns: 1fr 1fr;
  }
  .sync-select {
    width: 100%;
    max-width: 280px;
  }
}

@media (max-width: 768px) {
  .grid-2 {
    display: flex;
    flex-direction: column;
  }
}
</style>
