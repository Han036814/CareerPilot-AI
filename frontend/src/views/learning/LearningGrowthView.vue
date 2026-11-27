<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { learningOverviewApi, learningTrendsApi, type LearningOverview, type LearningTrends } from '@/api/learning'

const NOTE_LABELS: Record<string, string> = {
  completed_tasks: '已完成任务',
  total_minutes: '累计分钟',
  learning_tasks: '进行中任务',
}

const router = useRouter()
const loading = ref(false)
const overview = ref<LearningOverview | null>(null)
const trends = ref<LearningTrends | null>(null)
const weekRef = ref<HTMLElement | null>(null)
const doneRef = ref<HTMLElement | null>(null)
const charts: echarts.ECharts[] = []

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

function noteLabel(key: string) {
  return NOTE_LABELS[key] || key
}

function progressText(total: number, progress: number) {
  if (!total) return '—'
  return `${Number(progress).toFixed(0)}%`
}

function onResize() {
  charts.forEach((c) => c.resize())
}

async function load() {
  loading.value = true
  try {
    const [o, t] = await Promise.all([learningOverviewApi(), learningTrendsApi()])
    overview.value = o.data.data
    trends.value = t.data.data
    await nextTick()
    render()
  } catch (err: unknown) {
    overview.value = null
    trends.value = null
    while (charts.length) charts.pop()?.dispose()
    ElMessage.error(errDetail(err, '学习数据加载失败'))
  } finally {
    loading.value = false
  }
}

function render() {
  while (charts.length) charts.pop()?.dispose()
  if (!trends.value) return
  if (weekRef.value) {
    const c = echarts.init(weekRef.value)
    const s = trends.value.weekly_minutes
    c.setOption({
      title: { text: '每周学习时长', textStyle: { fontSize: 14 } },
      tooltip: {},
      xAxis: { type: 'category', data: s.map((x) => x.week) },
      yAxis: { type: 'value', minInterval: 1 },
      series: [{ type: 'bar', data: s.map((x) => x.value) }],
      graphic: s.length
        ? undefined
        : { type: 'text', left: 'center', top: 'middle', style: { text: '暂无数据', fill: '#999' } },
    })
    charts.push(c)
  }
  if (doneRef.value) {
    const c = echarts.init(doneRef.value)
    const s = trends.value.task_completion_trend
    c.setOption({
      title: { text: '任务完成趋势', textStyle: { fontSize: 14 } },
      tooltip: { trigger: 'axis' },
      xAxis: { type: 'category', data: s.map((x) => x.date) },
      yAxis: { type: 'value', minInterval: 1 },
      series: [{ type: 'line', data: s.map((x) => x.value), smooth: true }],
      graphic: s.length
        ? undefined
        : { type: 'text', left: 'center', top: 'middle', style: { text: '暂无数据', fill: '#999' } },
    })
    charts.push(c)
  }
}

onMounted(() => {
  window.addEventListener('resize', onResize)
  void load()
})

onUnmounted(() => {
  window.removeEventListener('resize', onResize)
  while (charts.length) charts.pop()?.dispose()
})
</script>

<template>
  <div v-loading="loading" class="growth-page">
    <div class="page-hero">
      <div>
        <h1>学习成长中心</h1>
        <p>全部指标来自真实学习记录；跳过任务不计入完成数。</p>
      </div>
      <el-button @click="router.push('/learning')">返回路线</el-button>
    </div>

    <div class="stat-grid" v-if="overview">
      <div class="cp-card stat"><div class="n">{{ overview.total_minutes }}</div><div class="l">累计分钟</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.completed_tasks }}</div><div class="l">已完成任务</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.learning_tasks }}</div><div class="l">进行中任务</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.pending_tasks }}</div><div class="l">待开始</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.skipped_tasks }}</div><div class="l">已跳过</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.active_paths }}</div><div class="l">进行中路线</div></div>
    </div>

    <ul v-if="overview?.metric_notes" class="metric-notes muted">
      <li v-for="(v, k) in overview.metric_notes" :key="k">
        <b>{{ noteLabel(String(k)) }}：</b>{{ v }}
      </li>
    </ul>

    <div class="chart-grid">
      <div class="cp-card section-card"><div ref="weekRef" class="chart" /></div>
      <div class="cp-card section-card"><div ref="doneRef" class="chart" /></div>
    </div>

    <div class="cp-card section-card route-block" v-if="trends">
      <h3>
        路线进度
        <span v-if="overview" class="tiny faint route-side">已完成路线 {{ overview.completed_paths }}</span>
      </h3>
      <el-empty v-if="!trends.path_progress.length" description="暂无路线" />
      <el-table v-else :data="trends.path_progress" size="small">
        <el-table-column prop="name" label="路线" min-width="140" />
        <el-table-column prop="completed" label="已完成" width="90" />
        <el-table-column prop="total" label="总任务" width="90" />
        <el-table-column label="进度" width="90">
          <template #default="{ row }">
            {{ progressText((row as { total: number }).total, (row as { progress: number }).progress) }}
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<style scoped>
.growth-page {
  min-width: 0;
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 10px;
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
.metric-notes {
  margin: 0 0 14px;
  padding-left: 18px;
  font-size: 12px;
  line-height: 1.7;
}
.chart-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
}
.chart {
  height: 280px;
  min-width: 0;
}
.route-block {
  margin-top: 14px;
}
.route-side {
  margin-left: 8px;
  font-weight: 400;
}

@media (max-width: 900px) {
  .stat-grid {
    grid-template-columns: 1fr 1fr;
  }
  .chart-grid {
    grid-template-columns: 1fr;
  }
}
</style>
