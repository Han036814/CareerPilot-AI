<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { STATUS_LABELS } from '@/api/application'
import {
  analyticsApplicationsApi,
  analyticsInterviewsApi,
  analyticsMatchingApi,
  analyticsOverviewApi,
  analyticsTrendsApi,
  type AnalyticsOverview,
  type ApplicationsAnalytics,
  type InterviewsAnalytics,
  type MatchingAnalytics,
  type TrendsAnalytics,
} from '@/api/analytics'

const METRIC_LABELS: Record<string, string> = {
  resume_count: '简历总数',
  job_count: '岗位总数',
  match_count: '匹配次数',
  average_match_score: '平均匹配分',
  application_count: '投递总数',
  interview_count: '面试数量',
  offered_count: 'Offer 数量',
  rejected_count: '拒绝数量',
}

const DENOM_LABELS: Record<string, string> = {
  offer_conversion_rate: 'Offer 转化率分母',
  interview_conversion_rate: '面试转化率分母',
}

const loading = ref(false)
const loadFailed = ref(false)
const dateRange = ref<[string, string] | null>(null)
const overview = ref<AnalyticsOverview | null>(null)
const apps = ref<ApplicationsAnalytics | null>(null)
const matching = ref<MatchingAnalytics | null>(null)
const interviews = ref<InterviewsAnalytics | null>(null)
const trends = ref<TrendsAnalytics | null>(null)

const trendRef = ref<HTMLElement | null>(null)
const statusRef = ref<HTMLElement | null>(null)
const matchRef = ref<HTMLElement | null>(null)
const funnelRef = ref<HTMLElement | null>(null)
const interviewTrendRef = ref<HTMLElement | null>(null)

const charts: echarts.ECharts[] = []

const rangeText = computed(() => {
  const start = trends.value?.range_start
  const end = trends.value?.range_end
  if (start && end) return `统计区间 ${start} ~ ${end}`
  return '统计区间：全部时间'
})

const topSkills = computed(() => (matching.value?.top_matched_skills || []).slice(0, 3))

function labelOfStatus(s: string) {
  return STATUS_LABELS[s] || s
}

function fmt1(v: number | null | undefined) {
  if (v == null) return '—'
  const n = Number(v)
  if (Number.isNaN(n)) return '—'
  return n.toFixed(1)
}

function metricLabel(key: string) {
  return METRIC_LABELS[key] || key
}

function denomLabel(key: string) {
  return DENOM_LABELS[key] || key
}

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

function params() {
  if (!dateRange.value) return {}
  return { date_from: dateRange.value[0], date_to: dateRange.value[1] }
}

function disposeCharts() {
  while (charts.length) charts.pop()?.dispose()
}

function emptyGraphic(hasData: boolean) {
  return hasData
    ? undefined
    : { type: 'text' as const, left: 'center' as const, top: 'middle' as const, style: { text: '暂无数据', fill: '#999' } }
}

function renderCharts() {
  disposeCharts()
  if (!apps.value || !matching.value || !trends.value || !interviews.value) return

  if (trendRef.value) {
    const c = echarts.init(trendRef.value)
    const series = trends.value.application_trend || []
    c.setOption({
      title: { text: '求职投递趋势', left: 0, textStyle: { fontSize: 14 } },
      tooltip: { trigger: 'axis' },
      xAxis: { type: 'category', data: series.map((x) => x.date) },
      yAxis: { type: 'value', minInterval: 1 },
      series: [{ type: 'line', data: series.map((x) => x.value), smooth: true }],
      graphic: emptyGraphic(series.length > 0),
    })
    charts.push(c)
  }

  if (statusRef.value) {
    const c = echarts.init(statusRef.value)
    const dist = trends.value.status_pie?.length ? trends.value.status_pie : apps.value.status_distribution
    c.setOption({
      title: { text: '投递状态分布', left: 0, textStyle: { fontSize: 14 } },
      tooltip: { trigger: 'item' },
      legend: { bottom: 0, type: 'scroll' },
      series: [{
        type: 'pie',
        radius: ['35%', '58%'],
        center: ['50%', '46%'],
        data: dist.map((x) => ({ name: labelOfStatus(x.name), value: x.value })),
      }],
      graphic: emptyGraphic(dist.length > 0),
    })
    charts.push(c)
  }

  if (matchRef.value) {
    const c = echarts.init(matchRef.value)
    const dist = trends.value.match_level_pie?.length
      ? trends.value.match_level_pie
      : matching.value.level_distribution
    c.setOption({
      title: { text: '岗位匹配等级分布', left: 0, textStyle: { fontSize: 14 } },
      tooltip: {},
      xAxis: { type: 'category', data: dist.map((x) => x.name) },
      yAxis: { type: 'value', minInterval: 1 },
      series: [{ type: 'bar', data: dist.map((x) => x.value) }],
      graphic: emptyGraphic(dist.length > 0),
    })
    charts.push(c)
  }

  if (funnelRef.value) {
    const c = echarts.init(funnelRef.value)
    const funnel = trends.value.funnel || []
    c.setOption({
      title: { text: '求职转化漏斗', left: 0, textStyle: { fontSize: 14 } },
      tooltip: { trigger: 'item' },
      series: [{
        type: 'funnel',
        left: '10%',
        width: '80%',
        data: funnel.map((x) => ({ name: x.name, value: x.value })),
      }],
      graphic: emptyGraphic(funnel.length > 0),
    })
    charts.push(c)
  }

  if (interviewTrendRef.value) {
    const c = echarts.init(interviewTrendRef.value)
    const series = trends.value.interview_trend || []
    c.setOption({
      title: { text: '模拟面试次数趋势', left: 0, textStyle: { fontSize: 14 } },
      tooltip: { trigger: 'axis' },
      xAxis: { type: 'category', data: series.map((x) => x.date) },
      yAxis: { type: 'value', minInterval: 1 },
      series: [{ type: 'line', data: series.map((x) => x.value), areaStyle: {} }],
      graphic: emptyGraphic(series.length > 0),
    })
    charts.push(c)
  }
}

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    const p = params()
    const [o, a, m, i, t] = await Promise.all([
      analyticsOverviewApi(),
      analyticsApplicationsApi(p),
      analyticsMatchingApi(p),
      analyticsInterviewsApi(p),
      analyticsTrendsApi(p),
    ])
    overview.value = o.data.data
    apps.value = a.data.data
    matching.value = m.data.data
    interviews.value = i.data.data
    trends.value = t.data.data
    await nextTick()
    renderCharts()
  } catch (err: unknown) {
    overview.value = null
    apps.value = null
    matching.value = null
    interviews.value = null
    trends.value = null
    disposeCharts()
    loadFailed.value = true
    ElMessage.error(errDetail(err, '数据分析加载失败'))
  } finally {
    loading.value = false
  }
}

function onResize() {
  charts.forEach((c) => c.resize())
}

watch(dateRange, () => {
  void load()
})
onMounted(() => {
  void load()
  window.addEventListener('resize', onResize)
})
onUnmounted(() => {
  window.removeEventListener('resize', onResize)
  disposeCharts()
})
</script>

<template>
  <div v-loading="loading" class="analytics-page">
    <div class="page-hero">
      <div>
        <h1>求职数据分析中心</h1>
        <p>全部指标来自当前用户真实数据库记录，无静态伪装数据。{{ rangeText }}</p>
      </div>
      <el-date-picker
        v-model="dateRange"
        type="daterange"
        value-format="YYYY-MM-DD"
        start-placeholder="开始日期"
        end-placeholder="结束日期"
        clearable
      />
    </div>

    <div v-if="!loading && loadFailed" class="empty analytics-empty">
      <h4>加载失败</h4>
      <button class="btn btn-primary btn-sm" type="button" @click="load">重试</button>
    </div>

    <template v-else>
      <div class="stat-grid" v-if="overview">
        <div class="cp-card stat"><div class="n">{{ overview.resume_count }}</div><div class="l">简历总数</div></div>
        <div class="cp-card stat"><div class="n">{{ overview.job_count }}</div><div class="l">岗位总数</div></div>
        <div class="cp-card stat"><div class="n">{{ overview.match_count }}</div><div class="l">匹配次数</div></div>
        <div class="cp-card stat"><div class="n">{{ fmt1(overview.average_match_score) }}</div><div class="l">平均匹配分</div></div>
        <div class="cp-card stat"><div class="n">{{ overview.application_count }}</div><div class="l">投递总数</div></div>
        <div class="cp-card stat"><div class="n">{{ overview.interview_count }}</div><div class="l">面试数量</div></div>
        <div class="cp-card stat"><div class="n">{{ overview.offered_count }}</div><div class="l">Offer 数量</div></div>
        <div class="cp-card stat"><div class="n">{{ overview.rejected_count }}</div><div class="l">拒绝数量</div></div>
      </div>

      <div class="cp-card section-card metric-notes-card" v-if="overview?.metric_notes">
        <h3>口径说明</h3>
        <ul class="muted notes-list">
          <li v-for="(v, k) in overview.metric_notes" :key="k">
            <b>{{ metricLabel(String(k)) }}：</b>{{ v }}
          </li>
        </ul>
      </div>

      <div
        class="cp-card section-card apps-note"
        v-if="apps?.denominator_notes && Object.keys(apps.denominator_notes).length"
      >
        <div class="row-between wrap gap-8">
          <h3>投递分析口径（来自后端）</h3>
          <span class="tiny faint">数值口径由接口 denominator_notes 提供</span>
        </div>
        <p class="muted">
          当前 Offer 转化率
          {{ apps.offer_conversion_rate == null ? '—' : `${fmt1(apps.offer_conversion_rate)}%` }}
          · 面试转化率
          {{ apps.interview_conversion_rate == null ? '—' : `${fmt1(apps.interview_conversion_rate)}%` }}
        </p>
        <ul class="faint notes-list">
          <li v-for="(v, k) in apps.denominator_notes" :key="k">
            <b>{{ denomLabel(String(k)) }}：</b>{{ v }}
          </li>
        </ul>
      </div>

      <div class="chart-grid">
        <div class="cp-card section-card"><div ref="trendRef" class="chart" /></div>
        <div class="cp-card section-card"><div ref="statusRef" class="chart" /></div>
        <div class="cp-card section-card"><div ref="matchRef" class="chart" /></div>
        <div class="cp-card section-card"><div ref="funnelRef" class="chart" /></div>
        <div class="cp-card section-card chart-wide"><div ref="interviewTrendRef" class="chart" /></div>
      </div>

      <div class="grid-2 bottom-grid">
        <div class="cp-card section-card" v-if="matching">
          <h3>匹配分析</h3>
          <p>
            历史匹配 {{ matching.match_count }} · 平均分 {{ fmt1(matching.average_score) }} · 高匹配
            {{ matching.high_match_count }}
          </p>
          <div class="skills-row">
            <span class="tiny faint">高频匹配技能：</span>
            <el-tag
              v-for="s in topSkills"
              :key="s.name"
              size="small"
              class="skill-chip"
            >
              {{ s.name }} · {{ s.value }} 次
            </el-tag>
            <span v-if="!topSkills.length" class="faint">无</span>
          </div>
          <p class="faint">基于真实匹配历史（rule-match-v1）；无数据时显示空态。</p>
        </div>
        <div class="cp-card section-card" v-if="interviews">
          <h3>面试分析</h3>
          <p>
            模拟面试 {{ interviews.interview_count }} · 已提交 {{ interviews.submitted_count }} · 已答题目
            {{ interviews.answer_count }} · 已评价 {{ interviews.evaluated_count }}
          </p>
          <p class="faint">已评价含规则评价与大模型评价。</p>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.analytics-page {
  min-width: 0;
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
  margin-bottom: 14px;
}
.stat {
  padding: 16px;
  text-align: center;
}
.stat .n {
  font-size: 24px;
  font-weight: 700;
  color: var(--blue);
}
.stat .l {
  font-size: 12.5px;
  color: var(--muted);
  margin-top: 4px;
}
.metric-notes-card {
  margin-bottom: 14px;
}
.apps-note {
  margin-bottom: 14px;
}
.notes-list {
  margin: 8px 0 0;
  padding-left: 18px;
  font-size: 12px;
  line-height: 1.7;
}
.chart-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
}
.chart-wide {
  grid-column: 1 / -1;
}
.chart {
  height: 280px;
  width: 100%;
  min-width: 0;
}
.bottom-grid {
  margin-top: 14px;
}
.skills-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin: 8px 0;
}
.skill-chip {
  margin: 0;
}
.analytics-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 36px 16px;
}

@media (max-width: 900px) {
  .stat-grid {
    grid-template-columns: 1fr 1fr;
  }
  .chart-grid {
    grid-template-columns: 1fr;
  }
  .grid-2 {
    display: flex;
    flex-direction: column;
  }
}
</style>
