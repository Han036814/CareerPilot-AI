<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useMembershipStore } from '@/stores/membership'
import { analyticsOverviewApi, analyticsTrendsApi, type AnalyticsOverview, type TrendsAnalytics } from '@/api/analytics'
import { listResumesApi, type ResumeListItem } from '@/api/resume'
import { listApplicationsApi, STATUS_LABELS, type ApplicationItem } from '@/api/application'
import { listJobsApi, type JobItem } from '@/api/job'
import { listInterviewsApi, type InterviewItem } from '@/api/interview'
import { listPathsApi } from '@/api/learning'
import ScoreRing from '@/components/ui/ScoreRing.vue'
import Sparkline from '@/components/ui/Sparkline.vue'

const auth = useAuthStore()
const membership = useMembershipStore()
const router = useRouter()
const loading = ref(false)
const overview = ref<AnalyticsOverview | null>(null)
const trends = ref<TrendsAnalytics | null>(null)
const resumes = ref<ResumeListItem[]>([])
const apps = ref<ApplicationItem[]>([])
const jobs = ref<JobItem[]>([])
const interviews = ref<InterviewItem[]>([])
const quotaLeft = computed(() => membership.quotaLeft)
const planName = computed(() => membership.planName)
const learningDone = ref(0)
const learningTotal = ref(0)

const greeting = computed(() => {
  const h = new Date().getHours()
  if (h < 12) return '早上好'
  if (h < 18) return '下午好'
  return '晚上好'
})

const dateLine = computed(() => {
  const d = new Date()
  const week = ['日', '一', '二', '三', '四', '五', '六'][d.getDay()]
  const city = auth.user?.profile?.city || auth.user?.profile?.target_city || ''
  return `${d.getFullYear()} 年 ${d.getMonth() + 1} 月 ${d.getDate()} 日 · 周${week}${city ? ` · ${city}` : ''}`
})

const target = computed(() => auth.user?.profile?.target_position || '尚未设置求职意向')
const readiness = computed(() => {
  let score = 20
  if (auth.user?.profile?.target_position) score += 15
  if (auth.user?.profile?.city || auth.user?.profile?.target_city) score += 10
  if ((overview.value?.resume_count || 0) > 0) score += 20
  if ((overview.value?.match_count || 0) > 0) score += 15
  if ((overview.value?.application_count || 0) > 0) score += 10
  if ((overview.value?.interview_count || 0) > 0) score += 10
  return Math.min(100, score)
})

const interviewHint = computed(() => {
  const n = overview.value?.interview_count || 0
  if (n <= 0) return '今天适合开启第一场模拟面试。'
  return `你已完成 ${n} 场模拟面试，可以继续巩固薄弱点。`
})

const FUNNEL_PATHS = ['/applications', '/applications', '/interview', '/applications'] as const

const funnelEmpty = computed(() => {
  const raw = trends.value?.funnel
  if (!raw?.length) return true
  return (raw[0]?.value || 0) <= 0
})

const funnel = computed(() => {
  const raw = trends.value?.funnel || []
  if (!raw.length) return []
  const base = raw[0]?.value || 0
  if (base <= 0) return []
  return raw.map((item, i) => ({
    label: item.name,
    v: item.value,
    pct: Math.round((item.value / base) * 100),
    path: FUNNEL_PATHS[i] || '/applications',
  }))
})

const todos = computed(() => {
  const items = [
    {
      text: '完善个人资料与求职意向',
      meta: '设置 · 个人资料',
      done: !!auth.user?.profile?.target_position,
      path: '/settings?section=profile',
    },
    {
      text: '上传或新建一份主投简历',
      meta: '简历中心',
      done: (overview.value?.resume_count || 0) > 0,
      path: '/resumes',
    },
    {
      text: '添加目标岗位并做一次匹配',
      meta: '岗位匹配',
      done: (overview.value?.match_count || 0) > 0,
      path: '/match',
    },
    {
      text: '完成一场模拟面试练习',
      meta: '模拟面试',
      done: (overview.value?.interview_count || 0) > 0,
      path: '/interview',
    },
  ]
  return [...items].sort((a, b) => Number(a.done) - Number(b.done))
})

const todoPending = computed(() => todos.value.filter((t) => !t.done).length)

const applicationSpark = computed(() => usableSpark((trends.value?.application_trend || []).map((x) => x.value)))
const interviewSpark = computed(() => usableSpark((trends.value?.interview_trend || []).map((x) => x.value)))

function usableSpark(data: number[]) {
  if (data.length < 2) return null
  if (data.every((v) => v === 0)) return null
  return data
}

const statusBadge = (status: string) => {
  if (status === 'interviewing') return 'badge-violet'
  if (status === 'offered') return 'badge-green'
  if (status === 'rejected') return 'badge-red'
  return 'badge-blue'
}

const parseBadge = (status: string) => {
  if (status === 'parsed' || status === 'ready' || status === 'analyzed') return { cls: 'badge-green', text: '已解析' }
  if (status === 'parsing' || status === 'pending') return { cls: 'badge-blue', text: '解析中' }
  if (status === 'failed') return { cls: 'badge-red', text: '解析失败' }
  return { cls: 'badge', text: status || '草稿' }
}

function go(path: string, query?: Record<string, string | number>) {
  router.push(query ? { path, query } : path)
}

onMounted(async () => {
  loading.value = true
  try {
    const [ov, tr, rs, ap, jb, iv, lp] = await Promise.allSettled([
      analyticsOverviewApi(),
      analyticsTrendsApi(),
      listResumesApi(),
      listApplicationsApi({ page: 1, page_size: 5 }),
      listJobsApi({ page: 1, page_size: 5 }),
      listInterviewsApi({ page: 1, page_size: 5 }),
      listPathsApi(),
    ])
    if (ov.status === 'fulfilled') overview.value = ov.value.data.data
    if (tr.status === 'fulfilled') trends.value = tr.value.data.data
    if (rs.status === 'fulfilled') {
      const raw = rs.value.data.data as ResumeListItem[] | { items: ResumeListItem[] }
      resumes.value = Array.isArray(raw) ? raw : raw.items || []
    }
    if (ap.status === 'fulfilled') apps.value = ap.value.data.data.items || []
    if (jb.status === 'fulfilled') jobs.value = jb.value.data.data.items || []
    if (iv.status === 'fulfilled') interviews.value = iv.value.data.data.items || []
    if (lp.status === 'fulfilled') {
      const raw = lp.value.data.data as { items?: { total_tasks?: number; completed_tasks?: number }[] } | { total_tasks?: number; completed_tasks?: number }[]
      const paths = Array.isArray(raw) ? raw : raw.items || []
      learningTotal.value = paths.reduce((s, p) => s + (p.total_tasks || 0), 0)
      learningDone.value = paths.reduce((s, p) => s + (p.completed_tasks || 0), 0)
    }
    await membership.ensure()
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="dashboard-page" v-loading="loading">
    <div class="welcome welcome-compact">
      <div class="grow">
        <span class="eyebrow">{{ dateLine }}</span>
        <h1>{{ greeting }}，{{ auth.displayName }}。<em>{{ interviewHint }}</em></h1>
        <div class="welcome-meta">
          <button class="chip is-link" type="button" @click="go('/settings?section=profile')">目标：{{ target }}</button>
          <button class="chip is-link" type="button" @click="go('/match')">匹配均分 {{ overview?.average_match_score ?? '—' }}</button>
          <button class="chip is-link" type="button" @click="go('/membership')">{{ planName }}</button>
        </div>
      </div>
      <div class="welcome-side">
        <button class="welcome-ring" type="button" title="完善个人资料" style="border: 0; background: transparent; padding: 0; cursor: pointer" @click="go('/settings?section=profile')">
          <ScoreRing :value="readiness" label="PROFILE" />
        </button>
        <button class="stat-mini is-link" type="button" style="border: 0; background: transparent; text-align: left" @click="go('/settings?section=profile')">
          <b>{{ readiness }}%</b><span>求职准备度</span>
        </button>
        <div class="divider-v" />
        <button class="stat-mini is-link" type="button" style="border: 0; background: transparent; text-align: left" @click="go('/membership')">
          <b>{{ quotaLeft }}</b><span>剩余 AI 额度</span>
        </button>
      </div>
    </div>

    <div class="grid g-4 dash-kpi mt-16">
      <div class="kpi is-link" role="link" tabindex="0" @click="go('/resumes')" @keydown.enter="go('/resumes')">
        <div class="kpi-label"><span>累计简历</span><span class="tiny faint">查看 →</span></div>
        <div class="kpi-value">{{ overview?.resume_count ?? 0 }}<small>份</small></div>
        <div class="kpi-foot">全量统计</div>
      </div>
      <div class="kpi is-link" role="link" tabindex="0" @click="go('/applications')" @keydown.enter="go('/applications')">
        <div class="kpi-label"><span>累计投递</span><span class="tiny faint">查看 →</span></div>
        <div class="kpi-value">{{ overview?.application_count ?? 0 }}<small>个</small></div>
        <div class="kpi-foot">Offer {{ overview?.offered_count ?? 0 }} · 拒信 {{ overview?.rejected_count ?? 0 }}</div>
        <Sparkline v-if="applicationSpark" :data="applicationSpark" color="#2456F6" />
      </div>
      <div class="kpi is-link" role="link" tabindex="0" @click="go('/interview')" @keydown.enter="go('/interview')">
        <div class="kpi-label"><span>累计面试</span><span class="tiny faint">查看 →</span></div>
        <div class="kpi-value">{{ overview?.interview_count ?? 0 }}<small>次</small></div>
        <div class="kpi-foot">全量统计</div>
        <Sparkline v-if="interviewSpark" :data="interviewSpark" color="#6C5CE7" />
      </div>
      <div class="kpi is-link" role="link" tabindex="0" @click="go('/applications')" @keydown.enter="go('/applications')">
        <div class="kpi-label"><span>累计 Offer</span><span class="tiny faint">查看 →</span></div>
        <div class="kpi-value">{{ overview?.offered_count ?? 0 }}<small>个</small></div>
        <div class="kpi-foot">岗位 {{ overview?.job_count ?? 0 }} · 匹配 {{ overview?.match_count ?? 0 }}</div>
      </div>
    </div>

    <div class="dash-grid">
      <div class="dash-main">
        <div class="card">
          <div class="card-head">
            <div>
              <h3>今日待办</h3>
              <div class="tiny faint">未完成项置顶 · 点击整行前往处理</div>
            </div>
            <span class="badge badge-amber">{{ todoPending }} 项待办</span>
          </div>
          <div class="card-body" style="padding-top: 8px">
            <div v-if="todoPending === 0" style="padding: 4px 8px 8px; font-size: 12.5px; line-height: 1.45">
              <div>本周起步任务全部完成</div>
              <div class="tiny faint is-link" role="link" tabindex="0" @click="go('/settings?section=profile')" @keydown.enter="go('/settings?section=profile')">需要调整求职目标就去设置 · 个人资料</div>
            </div>
            <div v-else class="checklist todo-readonly">
              <div
                v-for="t in todos"
                :key="t.path"
                class="todo-row is-link"
                :class="{ 'is-done': t.done }"
                role="link"
                tabindex="0"
                @click="go(t.path)"
                @keydown.enter="go(t.path)"
              >
                <span class="todo-mark" :class="{ on: t.done }" aria-hidden="true" />
                <span class="txt">
                  {{ t.text }}
                  <span class="meta link">{{ t.meta }} →</span>
                </span>
              </div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <div>
              <h3>近 30 天求职漏斗</h3>
              <div class="tiny faint">来自 trends.funnel · 近 30 天口径</div>
            </div>
            <button class="btn btn-sm btn-ghost" type="button" @click="go('/analytics')">数据 →</button>
          </div>
          <div class="card-body">
            <div v-if="funnelEmpty" class="empty is-link" @click="go('/applications')">暂无投递数据</div>
            <template v-else>
              <div
                v-for="f in funnel"
                :key="f.label"
                class="funnel-row is-link"
                role="link"
                tabindex="0"
                style="cursor: pointer"
                @click="go(f.path)"
                @keydown.enter="go(f.path)"
              >
                <span class="fl">{{ f.label }}</span>
                <div class="bar" style="height: 20px"><i :style="{ width: `${f.pct}%` }" /></div>
                <span class="fv">{{ f.v }}</span>
              </div>
            </template>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <div>
              <h3>最近动态</h3>
              <div class="tiny faint">最近投递与简历更新</div>
            </div>
            <button class="btn btn-sm btn-ghost" type="button" @click="go('/applications')">全部 →</button>
          </div>
          <div class="card-body" style="padding-top: 6px">
            <div v-if="!apps.length && !resumes.length" class="empty is-link" @click="go('/resumes')">暂无动态，先上传简历或添加投递</div>
            <template v-else>
              <div
                v-for="a in apps.slice(0, 3)"
                :key="`app-${a.id}`"
                class="list-row is-link"
                @click="go(`/applications/${a.id}`)"
              >
                <div class="list-icon blue">{{ (a.company_name || '?').slice(0, 1) }}</div>
                <div class="grow">
                  <div class="row-title">{{ a.job_title }}</div>
                  <div class="row-sub">投递 · {{ a.company_name }} · {{ a.salary_text || '薪资面议' }}</div>
                </div>
                <div class="right">
                  <span class="badge" :class="statusBadge(String(a.status))">{{ STATUS_LABELS[a.status] || a.status }}</span>
                  <div class="tiny faint" style="margin-top: 4px">{{ (a.apply_date || a.created_at || '').slice(0, 10) }}</div>
                </div>
              </div>
              <div
                v-for="r in resumes.slice(0, 2)"
                :key="`resume-${r.id}`"
                class="list-row is-link"
                @click="go(`/resumes/${r.id}/edit`)"
              >
                <div class="list-icon">简</div>
                <div class="grow">
                  <div class="row-title">{{ r.title || r.basic_name || '未命名简历' }}</div>
                  <div class="row-sub">简历 · 更新于 {{ (r.updated_at || '').slice(0, 10) }} · v{{ r.current_version }}</div>
                </div>
                <div class="right">
                  <span class="badge" :class="parseBadge(r.parse_status).cls">{{ parseBadge(r.parse_status).text }}</span>
                </div>
              </div>
            </template>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <div>
              <h3>我的岗位库</h3>
              <div class="tiny faint">来自你保存的岗位 · 真实数据</div>
            </div>
            <button class="btn btn-sm btn-outline" type="button" @click="go('/jobs')">去岗位中心</button>
          </div>
          <div class="card-body" style="padding-top: 8px">
            <div v-if="!jobs.length" class="empty is-link" @click="go('/jobs')">还没有岗位，点击去添加或粘贴 JD</div>
            <div v-for="j in jobs.slice(0, 3)" :key="j.id" class="list-row is-link" @click="go(`/jobs/${j.id}`)">
              <div class="job-logo">{{ (j.company_name || '?').slice(0, 1) }}</div>
              <div class="grow">
                <div class="row gap-6 wrap">
                  <span class="row-title">{{ j.title }}</span>
                  <span v-if="j.is_favorite" class="badge badge-amber" style="height: 18px; font-size: 9.5px">已收藏</span>
                </div>
                <div class="row-sub">{{ j.company_name }} · {{ j.salary_text || '面议' }} · {{ j.location || '远程/待定' }}</div>
              </div>
              <button class="btn btn-sm btn-soft" type="button" @click.stop="go('/match', { jobId: j.id })">匹配</button>
            </div>
          </div>
        </div>
      </div>

      <div class="dash-side">
        <div class="advisor-card">
          <h3>AI 求职顾问</h3>
          <p>我知道你的简历、匹配报告和投递进度。可以直接问我下一步该做什么。</p>
          <div class="advisor-prompts">
            <button type="button" @click="go('/advisor', { q: '帮我把项目经历里的规模、延迟、转化率等可量化结果写清楚，补齐简历硬指标。' })">
              补齐简历硬指标
            </button>
            <button type="button" @click="go('/advisor', { q: '帮我跑一轮岗位匹配，优先筛选 80 分以上的机会并给出投递顺序。' })">
              集中投递高匹配岗位
            </button>
            <button type="button" @click="go('/advisor', { q: '针对我的目标岗位，设计一场模拟面试，巩固项目复盘与行为题。' })">
              做一场针对性模拟面试
            </button>
          </div>
          <button class="btn btn-primary btn-block btn-sm" type="button" @click="go('/advisor')">打开对话</button>
        </div>

        <div class="card">
          <div class="card-head">
            <h3>学习任务</h3>
            <span class="badge badge-blue is-link" style="cursor: pointer" @click="go('/learning')">
              {{ learningDone }} / {{ learningTotal || '—' }}
            </span>
          </div>
          <div class="card-body">
            <div v-if="!learningTotal" class="empty is-link" @click="go('/learning')">暂无学习路线，点击去创建</div>
            <template v-else>
              <div class="row-between tiny" style="margin-bottom: 6px; cursor: pointer" @click="go('/learning')">
                <span class="muted">路线进度</span>
                <b class="mono">{{ Math.round((learningDone / learningTotal) * 100) }}%</b>
              </div>
              <div class="bar" style="cursor: pointer" @click="go('/learning')">
                <i :style="{ width: `${Math.round((learningDone / learningTotal) * 100)}%` }" />
              </div>
              <button class="btn btn-outline btn-sm btn-block mt-16" type="button" @click="go('/learning')">打开学习路线</button>
            </template>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.welcome-compact h1 {
  margin-bottom: 10px;
}
.todo-readonly {
  gap: 4px;
}
.todo-row {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 10px 8px;
  border-radius: 8px;
  cursor: pointer;
  transition: background 0.15s;
}
.todo-row:hover {
  background: var(--surface-2);
}
.todo-row.is-done .txt {
  color: var(--faint);
  text-decoration: line-through;
  text-decoration-color: #c9d4e6;
}
.todo-mark {
  width: 16px;
  height: 16px;
  margin-top: 2px;
  border-radius: 50%;
  border: 1.5px solid #c5d0e2;
  flex: none;
  background: #fff;
}
.todo-mark.on {
  border-color: var(--blue);
  background: var(--blue);
  box-shadow: inset 0 0 0 3px #fff;
}
.todo-row .txt {
  font-size: 12.5px;
  line-height: 1.45;
}
.todo-row .meta {
  display: flex;
  gap: 6px;
  align-items: center;
  margin-top: 2px;
  font-size: 10.5px;
  color: var(--faint);
}
</style>
