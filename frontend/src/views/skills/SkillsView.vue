<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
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

const router = useRouter()
const loading = ref(false)
const overview = ref<SkillOverview | null>(null)
const skills = ref<SkillItem[]>([])
const resumes = ref<ResumeListItem[]>([])
const syncResumeId = ref<number | undefined>()
const dialog = ref(false)
const form = ref({ skill_name: '', category: 'other', status: 'to_learn', note: '' })
const chartRef = ref<HTMLElement | null>(null)
let chart: echarts.ECharts | null = null

async function load() {
  loading.value = true
  try {
    const [o, s, r] = await Promise.all([skillsOverviewApi(), listSkillsApi(), listResumesApi()])
    overview.value = o.data.data
    skills.value = s.data.data
    resumes.value = r.data.data
    syncResumeId.value = resumes.value[0]?.id
    await nextTick()
    renderChart()
  } finally {
    loading.value = false
  }
}

function renderChart() {
  if (!chartRef.value || !overview.value) return
  chart?.dispose()
  chart = echarts.init(chartRef.value)
  const dist = overview.value.category_distribution || []
  chart.setOption({
    title: { text: '技能分类分布', left: 0, textStyle: { fontSize: 14 } },
    tooltip: { trigger: 'item' },
    series: [{ type: 'pie', radius: ['35%', '65%'], data: dist.map((x) => ({ name: x.name, value: x.value })) }],
    graphic: dist.length
      ? undefined
      : { type: 'text', left: 'center', top: 'middle', style: { text: '暂无数据', fill: '#999' } },
  })
}

async function sync() {
  if (!syncResumeId.value) {
    ElMessage.warning('请先选择简历')
    return
  }
  const { data } = await syncSkillsFromResumeApi(syncResumeId.value)
  ElMessage.success(data.data.message || `新增 ${data.data.created}，更新 ${data.data.updated}`)
  await load()
}

async function create() {
  if (!form.value.skill_name.trim()) return
  await createSkillApi(form.value)
  ElMessage.success('已添加')
  dialog.value = false
  await load()
}

async function confirm(row: SkillItem) {
  await ElMessageBox.confirm(
    `确认将「${row.skill_name}」标记为用户已确认掌握？系统不会把它伪装成简历解析结果。`,
    '确认掌握',
  )
  await confirmSkillApi(row.id)
  ElMessage.success('已记录用户确认')
  await load()
}

async function remove(row: SkillItem) {
  await ElMessageBox.confirm(`删除技能「${row.skill_name}」？历史将保留。`, '删除')
  await deleteSkillApi(row.id)
  await load()
}

onMounted(load)
onUnmounted(() => chart?.dispose())
</script>

<template>
  <div v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>职业技能画像</h1>
        <p>简历体现 ≠ 已验证掌握。仅用户主动确认后才记为已确认。</p>
      </div>
      <div style="display: flex; gap: 8px; flex-wrap: wrap">
        <el-select v-model="syncResumeId" placeholder="选择简历" style="width: 180px">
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

    <div class="grid-2" style="margin-bottom: 14px">
      <div class="cp-card section-card"><div ref="chartRef" style="height: 280px" /></div>
      <div class="cp-card section-card">
        <h3>说明</h3>
        <ul class="muted">
          <li v-for="(v, k) in overview?.metric_notes || {}" :key="k">{{ v }}</li>
        </ul>
        <el-button type="primary" link @click="router.push('/learning')">去学习路线</el-button>
      </div>
    </div>

    <div class="cp-card section-card">
      <el-empty v-if="!skills.length" description="暂无技能，可从简历同步或手动添加" />
      <el-table v-else :data="skills" stripe>
        <el-table-column prop="skill_name" label="技能" min-width="120" />
        <el-table-column prop="category_label" label="分类" width="110" />
        <el-table-column prop="status_label" label="状态" width="110" />
        <el-table-column prop="source" label="来源" width="140" />
        <el-table-column prop="note" label="备注" min-width="160" show-overflow-tooltip />
        <el-table-column label="操作" width="180">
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

    <el-dialog v-model="dialog" title="添加技能" width="480px">
      <el-form label-width="80px">
        <el-form-item label="名称"><el-input v-model="form.skill_name" /></el-form-item>
        <el-form-item label="分类">
          <el-select v-model="form.category" style="width: 100%">
            <el-option label="编程语言" value="programming_language" />
            <el-option label="后端开发" value="backend" />
            <el-option label="前端开发" value="frontend" />
            <el-option label="数据库" value="database" />
            <el-option label="开发工具" value="devtools" />
            <el-option label="运维与部署" value="devops" />
            <el-option label="其他" value="other" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="form.status" style="width: 100%">
            <el-option label="待学习" value="to_learn" />
            <el-option label="学习中" value="learning" />
            <el-option label="信息不足" value="insufficient" />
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
.stat-grid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; margin-bottom: 14px; }
.stat { padding: 14px; text-align: center; }
.stat .n { font-size: 22px; font-weight: 700; color: var(--blue); }
.stat .l { font-size: 12px; color: var(--muted); }
@media (max-width: 900px) { .stat-grid { grid-template-columns: 1fr 1fr; } }
</style>
