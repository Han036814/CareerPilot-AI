<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts'
import { learningOverviewApi, learningTrendsApi, type LearningOverview, type LearningTrends } from '@/api/learning'

const router = useRouter()
const loading = ref(false)
const overview = ref<LearningOverview | null>(null)
const trends = ref<LearningTrends | null>(null)
const weekRef = ref<HTMLElement | null>(null)
const doneRef = ref<HTMLElement | null>(null)
const charts: echarts.ECharts[] = []

async function load() {
  loading.value = true
  try {
    const [o, t] = await Promise.all([learningOverviewApi(), learningTrendsApi()])
    overview.value = o.data.data
    trends.value = t.data.data
    await nextTick()
    render()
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
      graphic: s.length ? undefined : { type: 'text', left: 'center', top: 'middle', style: { text: '暂无数据', fill: '#999' } },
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
      graphic: s.length ? undefined : { type: 'text', left: 'center', top: 'middle', style: { text: '暂无数据', fill: '#999' } },
    })
    charts.push(c)
  }
}

onMounted(load)
onUnmounted(() => { while (charts.length) charts.pop()?.dispose() })
</script>

<template>
  <div v-loading="loading">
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
      <div class="cp-card stat"><div class="n">{{ overview.learning_tasks }}</div><div class="l">学习中</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.skipped_tasks }}</div><div class="l">已跳过</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.active_paths }}</div><div class="l">进行中路线</div></div>
    </div>

    <div class="chart-grid">
      <div class="cp-card section-card"><div ref="weekRef" class="chart" /></div>
      <div class="cp-card section-card"><div ref="doneRef" class="chart" /></div>
    </div>

    <div class="cp-card section-card" style="margin-top: 14px" v-if="trends">
      <h3>路线进度</h3>
      <el-empty v-if="!trends.path_progress.length" description="暂无路线" />
      <el-table v-else :data="trends.path_progress" size="small">
        <el-table-column prop="name" label="路线" />
        <el-table-column prop="completed" label="已完成" width="90" />
        <el-table-column prop="total" label="总任务" width="90" />
        <el-table-column prop="progress" label="进度%" width="90" />
      </el-table>
    </div>
  </div>
</template>

<style scoped>
.stat-grid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; margin-bottom: 14px; }
.stat { padding: 14px; text-align: center; }
.stat .n { font-size: 22px; font-weight: 700; color: var(--blue); }
.stat .l { font-size: 12px; color: var(--muted); }
.chart-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.chart { height: 280px; }
@media (max-width: 900px) {
  .stat-grid, .chart-grid { grid-template-columns: 1fr; }
}
</style>
