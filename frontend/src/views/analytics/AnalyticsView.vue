<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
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

const loading = ref(false)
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
      series: [{
        type: 'pie',
        radius: ['35%', '65%'],
        data: dist.map((x) => ({ name: x.name, value: x.value })),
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
  } finally {
    loading.value = false
  }
}

function onResize() {
  charts.forEach((c) => c.resize())
}

watch(dateRange, load)
onMounted(() => {
  load()
  window.addEventListener('resize', onResize)
})
onUnmounted(() => {
  window.removeEventListener('resize', onResize)
  disposeCharts()
})
</script>

<template>
  <div v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>求职数据分析中心</h1>
        <p>全部指标来自当前用户真实数据库记录，无静态伪装数据。</p>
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

    <div class="stat-grid" v-if="overview">
      <div class="cp-card stat"><div class="n">{{ overview.resume_count }}</div><div class="l">简历总数</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.job_count }}</div><div class="l">岗位总数</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.match_count }}</div><div class="l">匹配次数</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.average_match_score ?? 0 }}</div><div class="l">平均匹配分</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.application_count }}</div><div class="l">投递总数</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.interview_count }}</div><div class="l">面试数量</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.offered_count }}</div><div class="l">Offer 数量</div></div>
      <div class="cp-card stat"><div class="n">{{ overview.rejected_count }}</div><div class="l">拒绝数量</div></div>
    </div>

    <div class="cp-card section-card" style="margin-bottom: 14px" v-if="apps">
      <h3>投递分析口径</h3>
      <p class="muted">
        Offer 转化率 = 已录用 ÷ 已进入投递流程记录数（排除待投递/已撤回），单位 %。
        当前 Offer 转化率：{{ apps.offer_conversion_rate ?? 0 }}%
        · 面试转化率：{{ apps.interview_conversion_rate ?? 0 }}%
      </p>
      <p class="faint" v-if="apps.denominator_notes">
        {{ Object.values(apps.denominator_notes).join(' · ') }}
      </p>
    </div>

    <div class="chart-grid">
      <div class="cp-card section-card"><div ref="trendRef" class="chart" /></div>
      <div class="cp-card section-card"><div ref="statusRef" class="chart" /></div>
      <div class="cp-card section-card"><div ref="matchRef" class="chart" /></div>
      <div class="cp-card section-card"><div ref="funnelRef" class="chart" /></div>
      <div class="cp-card section-card chart-wide"><div ref="interviewTrendRef" class="chart" /></div>
    </div>

    <div class="grid-2" style="margin-top: 14px">
      <div class="cp-card section-card" v-if="matching">
        <h3>匹配分析</h3>
        <p>
          历史匹配 {{ matching.match_count }} · 平均分 {{ matching.average_score ?? 0 }} · 高匹配
          {{ matching.high_match_count }}
        </p>
        <p class="faint">基于真实匹配历史（rule-match-v1）；无数据时显示 0。</p>
      </div>
      <div class="cp-card section-card" v-if="interviews">
        <h3>面试分析</h3>
        <p>
          模拟面试 {{ interviews.interview_count }} · 已提交 {{ interviews.submitted_count }} · 已答题目
          {{ interviews.answer_count }} · 已评价 {{ interviews.evaluated_count }}
        </p>
        <p class="faint">已评价包含规则评价（rule_evaluated）与后续大模型评价。</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
  margin-bottom: 14px;
}
.stat { padding: 16px; text-align: center; }
.stat .n { font-size: 24px; font-weight: 700; color: var(--blue); }
.stat .l { font-size: 12.5px; color: var(--muted); margin-top: 4px; }
.chart-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
}
.chart-wide { grid-column: 1 / -1; }
.chart { height: 280px; width: 100%; }
@media (max-width: 900px) {
  .stat-grid { grid-template-columns: 1fr 1fr; }
  .chart-grid { grid-template-columns: 1fr; }
}
</style>
