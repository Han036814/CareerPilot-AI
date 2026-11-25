<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { analyticsOverviewApi, analyticsTrendsApi, type AnalyticsOverview, type TrendsAnalytics } from '@/api/analytics'
import { listResumesApi, type ResumeListItem } from '@/api/resume'
import { listApplicationsApi, STATUS_LABELS, type ApplicationItem } from '@/api/application'
import { listJobsApi, type JobItem } from '@/api/job'
import { listInterviewsApi, type InterviewItem } from '@/api/interview'
import { membershipOverviewApi } from '@/api/membership'
import { listPathsApi } from '@/api/learning'
import ScoreRing from '@/components/ui/ScoreRing.vue'
import Sparkline from '@/components/ui/Sparkline.vue'

const auth = useAuthStore()
const router = useRouter()
const loading = ref(false)
const overview = ref<AnalyticsOverview | null>(null)
const trends = ref<TrendsAnalytics | null>(null)
const resumes = ref<ResumeListItem[]>([])
const apps = ref<ApplicationItem[]>([])
const jobs = ref<JobItem[]>([])
const interviews = ref<InterviewItem[]>([])
const quotaLeft = ref(0)
const planName = ref('免费版')
const learningDone = ref(0)
const learningTotal = ref(0)
const todos = ref([
  { text: '完善个人资料与求职意向', meta: '个人中心', done: false, path: '/profile' },
  { text: '上传或新建一份主投简历', meta: '简历中心', done: false, path: '/resumes' },
  { text: '添加目标岗位并做一次匹配', meta: '岗位匹配', done: false, path: '/match' },
  { text: '完成一场模拟面试练习', meta: '模拟面试', done: false, path: '/interview' },
])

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

const funnel = computed(() => {
  const o = overview.value
  const total = Math.max(o?.application_count || 0, 1)
  const interviewing = o?.interview_count || 0
  const offered = o?.offered_count || 0
  const applied = o?.application_count || 0
  const rows = [
    { label: '已投递', v: applied, pct: applied ? 100 : 0, path: '/applications' },
    {
      label: '有回复',
      v: Math.max(interviewing + offered, Math.round(applied * 0.4)),
      pct: applied ? Math.round(((interviewing + offered) / total) * 100) || 40 : 0,
      path: '/applications',
    },
    { label: '面试', v: interviewing, pct: applied ? Math.round((interviewing / total) * 100) : 0, path: '/interview' },
    { label: 'Offer', v: offered, pct: applied ? Math.round((offered / total) * 100) : 0, path: '/applications' },
  ]
  return rows
})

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

function openInterview(iv: InterviewItem) {
  if (iv.status === 'submitted' || iv.status === 'completed' || iv.status === 'evaluated') {
    go(`/interview/${iv.id}/report`)
  } else {
    go(`/interview/${iv.id}`)
  }
}

onMounted(async () => {
  loading.value = true
  try {
    const [ov, tr, rs, ap, jb, iv, mem, lp] = await Promise.allSettled([
      analyticsOverviewApi(),
      analyticsTrendsApi(),
      listResumesApi(),
      listApplicationsApi({ page: 1, page_size: 5 }),
      listJobsApi({ page: 1, page_size: 5 }),
      listInterviewsApi({ page: 1, page_size: 5 }),
      membershipOverviewApi(),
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
    if (mem.status === 'fulfilled') {
      const usage = mem.value.data.data.usage || {}
      const used = Number(usage.ai_used ?? usage.used ?? 0)
      const total = Number(usage.ai_total ?? usage.total ?? 60) || 60
      quotaLeft.value = Math.max(0, total - used)
      planName.value = mem.value.data.data.plan_name || '免费版'
    }
    if (lp.status === 'fulfilled') {
      const raw = lp.value.data.data as { items?: { total_tasks?: number; completed_tasks?: number }[] } | { total_tasks?: number; completed_tasks?: number }[]
      const paths = Array.isArray(raw) ? raw : raw.items || []
      learningTotal.value = paths.reduce((s, p) => s + (p.total_tasks || 0), 0)
      learningDone.value = paths.reduce((s, p) => s + (p.completed_tasks || 0), 0)
    }
    todos.value = [
      { text: '完善个人资料与求职意向', meta: '个人中心', done: !!auth.user?.profile?.target_position, path: '/profile' },
      { text: '上传或新建一份主投简历', meta: '简历中心', done: (overview.value?.resume_count || 0) > 0, path: '/resumes' },
      { text: '添加目标岗位并做一次匹配', meta: '岗位匹配', done: (overview.value?.match_count || 0) > 0, path: '/match' },
      { text: '完成一场模拟面试练习', meta: '模拟面试', done: (overview.value?.interview_count || 0) > 0, path: '/interview' },
    ]
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div v-loading="loading">
    <div class="welcome">
      <div class="grow">
        <span class="eyebrow">{{ dateLine }}</span>
        <h1>{{ greeting }}，{{ auth.displayName }}。<em>{{ interviewHint }}</em></h1>
        <p>
          当前求职意向「{{ target }}」。简历 {{ overview?.resume_count ?? 0 }} 份，匹配
          {{ overview?.match_count ?? 0 }} 次，投递 {{ overview?.application_count ?? 0 }} 条。建议按「简历 → 匹配 → 面试 → 投递」推进。
        </p>
        <div class="welcome-meta">
          <button class="chip is-link" type="button" @click="go('/profile')">目标：{{ target }}</button>
          <button class="chip is-link" type="button" @click="go('/match')">匹配均分 {{ overview?.average_match_score ?? '—' }}</button>
          <button class="chip is-link" type="button" @click="go('/membership')">{{ planName }}</button>
        </div>
      </div>
      <div class="welcome-side">
        <button class="welcome-ring" type="button" title="完善个人资料" style="border: 0; background: transparent; padding: 0; cursor: pointer" @click="go('/profile')">
          <ScoreRing :value="readiness" label="PROFILE" />
        </button>
        <button class="stat-mini is-link" type="button" style="border: 0; background: transparent; text-align: left" @click="go('/profile')">
          <b>{{ readiness }}%</b><span>求职准备度</span>
        </button>
        <div class="divider-v" />
        <button class="stat-mini is-link" type="button" style="border: 0; background: transparent; text-align: left" @click="go('/membership')">
          <b>{{ quotaLeft }}</b><span>剩余 AI 额度</span>
        </button>
      </div>
    </div>

    <div class="grid g-4 mt-16">
      <div class="kpi is-link" role="link" tabindex="0" @click="go('/resumes')" @keydown.enter="go('/resumes')">
        <div class="kpi-label"><span>简历总数</span><span class="tiny faint">查看 →</span></div>
        <div class="kpi-value">{{ overview?.resume_count ?? 0 }}<small>份</small></div>
        <div class="kpi-foot">点击进入简历中心</div>
        <Sparkline :data="[1, 1, 2, 2, 2, overview?.resume_count || 2, overview?.resume_count || 2]" />
      </div>
      <div class="kpi is-link" role="link" tabindex="0" @click="go('/applications')" @keydown.enter="go('/applications')">
        <div class="kpi-label"><span>累计投递岗位</span><span class="tiny faint">查看 →</span></div>
        <div class="kpi-value">{{ overview?.application_count ?? 0 }}<small>个</small></div>
        <div class="kpi-foot">Offer {{ overview?.offered_count ?? 0 }} · 拒信 {{ overview?.rejected_count ?? 0 }}</div>
        <Sparkline :data="(trends?.application_trend || []).map((x) => x.value)" color="#2456F6" />
      </div>
      <div class="kpi is-link" role="link" tabindex="0" @click="go('/interview')" @keydown.enter="go('/interview')">
        <div class="kpi-label"><span>获得面试</span><span class="tiny faint">查看 →</span></div>
        <div class="kpi-value">{{ overview?.interview_count ?? 0 }}<small>次</small></div>
        <div class="kpi-foot">点击进入模拟面试</div>
        <Sparkline :data="(trends?.interview_trend || []).map((x) => x.value)" color="#6C5CE7" />
      </div>
      <div class="kpi is-link" role="link" tabindex="0" @click="go('/applications')" @keydown.enter="go('/applications')">
        <div class="kpi-label"><span>收到 Offer</span><span class="tiny faint">查看 →</span></div>
        <div class="kpi-value">{{ overview?.offered_count ?? 0 }}<small>个</small></div>
        <div class="kpi-foot">岗位 {{ overview?.job_count ?? 0 }} · 匹配 {{ overview?.match_count ?? 0 }}</div>
        <Sparkline :data="[0, 0, 0, 1, overview?.offered_count || 0]" color="#0E9F6E" />
      </div>
    </div>

    <div class="dash-grid">
      <div class="dash-main">
        <div class="card">
          <div class="card-head">
            <div>
              <h3>最近使用的简历</h3>
              <div class="tiny faint">继续编辑或查看分析报告</div>
            </div>
            <button class="btn btn-sm btn-ghost" type="button" @click="go('/resumes')">全部简历 →</button>
          </div>
          <div class="card-body">
            <div v-if="!resumes.length" class="empty is-link" @click="go('/resumes')">还没有简历，点击去上传或新建</div>
            <div
              v-for="r in resumes.slice(0, 3)"
              :key="r.id"
              class="resume-mini"
              @click="go(`/resumes/${r.id}/edit`)"
            >
              <div class="resume-thumb"><i /><i /><i /><i /><i /></div>
              <div class="grow" style="min-width: 0">
                <div class="row" style="gap: 6px">
                  <b style="font-size: 12.5px">{{ r.title || r.basic_name || '未命名简历' }}</b>
                </div>
                <div class="tiny faint" style="margin-top: 3px">
                  更新于 {{ (r.updated_at || '').slice(0, 10) }} · v{{ r.current_version }}
                </div>
                <div class="row gap-8" style="margin-top: 7px">
                  <span class="badge" :class="parseBadge(r.parse_status).cls" style="height: 19px; font-size: 10px">
                    {{ parseBadge(r.parse_status).text }}
                  </span>
                  <div class="bar bar-sm" style="flex: 1"><i :style="{ width: r.parse_status === 'failed' ? '30%' : '78%' }" /></div>
                </div>
              </div>
              <span class="faint">›</span>
            </div>
          </div>
        </div>

        <div class="grid g-2">
          <div class="card">
            <div class="card-head">
              <h3>最近投递的岗位</h3>
              <button class="btn btn-sm btn-ghost" type="button" @click="go('/applications')">看板 →</button>
            </div>
            <div class="card-body" style="padding-top: 6px">
              <div v-if="!apps.length" class="empty is-link" @click="go('/applications')">暂无投递记录，点击去投递管理</div>
              <div
                v-for="a in apps.slice(0, 3)"
                :key="a.id"
                class="list-row is-link"
                @click="go(`/applications/${a.id}`)"
              >
                <div class="list-icon blue">{{ (a.company_name || '?').slice(0, 1) }}</div>
                <div class="grow">
                  <div class="row-title">{{ a.job_title }}</div>
                  <div class="row-sub">{{ a.company_name }} · {{ a.salary_text || '薪资面议' }}</div>
                </div>
                <div class="right">
                  <span class="badge" :class="statusBadge(String(a.status))">{{ STATUS_LABELS[a.status] || a.status }}</span>
                  <div class="tiny faint" style="margin-top: 4px">{{ (a.apply_date || a.created_at || '').slice(0, 10) }}</div>
                </div>
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-head">
              <h3>求职进度</h3>
              <button class="btn btn-sm btn-ghost" type="button" @click="go('/analytics')">数据 →</button>
            </div>
            <div class="card-body">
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
              <div class="row-between tiny faint" style="margin-top: 12px; padding-top: 10px; border-top: 1px dashed var(--line-2)">
                <button class="link tiny" type="button" style="border: 0; background: transparent; padding: 0" @click="go('/interview')">
                  面试 {{ overview?.interview_count ?? 0 }}
                </button>
                <button class="link tiny" type="button" style="border: 0; background: transparent; padding: 0" @click="go('/applications')">
                  Offer {{ overview?.offered_count ?? 0 }}
                </button>
              </div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <div>
              <h3>推荐岗位</h3>
              <div class="tiny faint">来自你的岗位库 · 真实数据</div>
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

        <div class="card">
          <div class="card-head">
            <div>
              <h3>最近面试记录</h3>
              <div class="tiny faint">模拟面试表现</div>
            </div>
            <button class="btn btn-sm btn-soft" type="button" @click="go('/interview')">开始练习</button>
          </div>
          <div class="table-wrap">
            <table class="data-table" style="min-width: 520px">
              <thead>
                <tr>
                  <th>标题 / 岗位</th>
                  <th>类型</th>
                  <th>日期</th>
                  <th>状态</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                <tr v-if="!interviews.length">
                  <td colspan="5">
                    <div class="empty is-link" @click="go('/interview')">暂无面试记录，点击开始练习</div>
                  </td>
                </tr>
                <tr
                  v-for="iv in interviews.slice(0, 5)"
                  :key="iv.id"
                  class="is-link"
                  style="cursor: pointer"
                  @click="openInterview(iv)"
                >
                  <td>
                    <div class="row-title-cell">
                      <b>{{ iv.title || iv.job_title || '模拟面试' }}</b>
                      <span>{{ iv.company_name || '—' }}</span>
                    </div>
                  </td>
                  <td><span class="badge badge-blue">{{ iv.interview_type }}</span></td>
                  <td class="mono">{{ (iv.created_at || '').slice(0, 10) }}</td>
                  <td><span class="badge badge-green">{{ iv.status }}</span></td>
                  <td class="right">
                    <button class="btn btn-sm btn-ghost" type="button" @click.stop="openInterview(iv)">
                      {{ iv.status === 'submitted' || iv.status === 'completed' || iv.status === 'evaluated' ? '查看报告' : '继续面试' }}
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="dash-side">
        <div class="advisor-card">
          <h3>AI 求职顾问</h3>
          <p>我知道你的简历、匹配报告和投递进度。可以直接问我下一步该做什么。</p>
          <div class="advisor-prompts">
            <button type="button" @click="go('/advisor', { q: '根据我现在的简历，最应该先改哪一段？' })">
              根据简历，先改哪一段？
            </button>
            <button type="button" @click="go('/advisor', { q: '我适合投哪类岗位？' })">
              我适合投哪类岗位？
            </button>
            <button type="button" @click="go('/advisor', { q: '两周面试准备计划' })">
              两周面试准备计划
            </button>
          </div>
          <button class="btn btn-primary btn-block btn-sm" type="button" @click="go('/advisor')">打开对话</button>
        </div>

        <div class="card">
          <div class="card-head">
            <h3>本周求职建议</h3>
            <span class="eyebrow">GUIDE</span>
          </div>
          <div class="card-body" style="display: flex; flex-direction: column; gap: 8px">
            <div class="guide-item" role="link" tabindex="0" @click="go('/resumes')" @keydown.enter="go('/resumes')">
              <div class="row gap-6" style="margin-bottom: 4px">
                <span class="badge badge-red">优先</span>
                <b style="font-size: 12.5px">补齐简历硬指标</b>
              </div>
              <p class="tiny muted" style="line-height: 1.6">把项目里的规模、延迟、转化率等可量化结果写进工作经历。</p>
            </div>
            <div class="guide-item" role="link" tabindex="0" @click="go('/match')" @keydown.enter="go('/match')">
              <div class="row gap-6" style="margin-bottom: 4px">
                <span class="badge badge-amber">本周</span>
                <b style="font-size: 12.5px">集中投递高匹配岗位</b>
              </div>
              <p class="tiny muted" style="line-height: 1.6">先跑一轮岗位匹配，优先跟进 80 分以上的机会。</p>
            </div>
            <div class="guide-item" role="link" tabindex="0" @click="go('/interview')" @keydown.enter="go('/interview')">
              <div class="row gap-6" style="margin-bottom: 4px">
                <span class="badge badge-blue">准备</span>
                <b style="font-size: 12.5px">做一场针对性模拟面试</b>
              </div>
              <p class="tiny muted" style="line-height: 1.6">选定目标岗位后，用规则面试巩固项目复盘与行为题。</p>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3>待处理事项</h3>
            <span class="badge badge-amber">{{ todos.filter((t) => !t.done).length }} 项</span>
          </div>
          <div class="card-body" style="padding-top: 8px">
            <div class="checklist">
              <label v-for="(t, i) in todos" :key="i" class="check">
                <input v-model="t.done" type="checkbox" @click.stop />
                <span class="txt" @click.prevent="go(t.path)">
                  {{ t.text }}
                  <span class="meta link">{{ t.meta }} →</span>
                </span>
              </label>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3>学习任务</h3>
            <span class="badge badge-blue is-link" style="cursor: pointer" @click="go('/learning')">{{ learningDone }} / {{ learningTotal || '—' }}</span>
          </div>
          <div class="card-body">
            <div class="row-between tiny" style="margin-bottom: 6px; cursor: pointer" @click="go('/learning')">
              <span class="muted">路线进度</span>
              <b class="mono">{{ learningTotal ? Math.round((learningDone / learningTotal) * 100) : 0 }}%</b>
            </div>
            <div class="bar" style="cursor: pointer" @click="go('/learning')">
              <i :style="{ width: `${learningTotal ? Math.round((learningDone / learningTotal) * 100) : 0}%` }" />
            </div>
            <button class="btn btn-outline btn-sm btn-block mt-16" type="button" @click="go('/learning')">打开学习路线</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
