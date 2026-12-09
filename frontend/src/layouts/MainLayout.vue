<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { useMembershipStore } from '@/stores/membership'
import { useTaskBadgeStore } from '@/stores/taskBadge'
import { analyticsOverviewApi } from '@/api/analytics'
import { listApplicationsApi } from '@/api/application'
import { listInterviewsApi } from '@/api/interview'
import { listJobsApi, type JobItem } from '@/api/job'
import { listResumesApi, type ResumeListItem } from '@/api/resume'
import { apiOk } from '@/utils/health'

const auth = useAuthStore()
const membership = useMembershipStore()
const taskBadge = useTaskBadgeStore()
const route = useRoute()
const router = useRouter()

const TASK_BADGE_NAV_KEYS = new Set([
  'analysis',
  'optimize',
  'match',
  'interview',
  'skills',
  'learning',
  'advisor',
])

/** Keep-alive 白名单：仅缓存「结果型」页面，列表页每次进入拉最新数据 */
const cachedViewNames = [
  'AnalysisView',
  'OptimizeView',
  'MatchView',
  'MatchReportView',
  'InterviewSessionView',
  'AdvisorView',
  'SkillsView',
  'LearningPathDetailView',
]

const mobileOpen = ref(false)
const cmdkOpen = ref(false)
const cmdkQuery = ref('')
const notifyOpen = ref(false)
const userMenuOpen = ref(false)
const notifyLoading = ref(false)
const notifyAllFailed = ref(false)

type CmdkItem = { key: string; label: string; path: string; group: '页面' | '简历' | '岗位'; hint?: string }
type NotifyItem = { key: string; title: string; sub: string; path: string }

const cmdkResumes = ref<ResumeListItem[]>([])
const cmdkJobs = ref<JobItem[]>([])
const cmdkIndexLoading = ref(false)
const cmdkResumeFailed = ref(false)
const cmdkJobFailed = ref(false)
const cmdkActive = ref(0)

const notifyItems = ref<NotifyItem[]>([])

const ICONS: Record<string, string> = {
  grid: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.5"/></svg>',
  file: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M7 3.5h7l4 4V20a1.5 1.5 0 0 1-1.5 1.5H7A1.5 1.5 0 0 1 5.5 20V5A1.5 1.5 0 0 1 7 3.5z"/><path d="M14 3.5V8h4.5"/></svg>',
  spark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M12 3l1.6 4.4L18 9l-4.4 1.6L12 15l-1.6-4.4L6 9l4.4-1.6L12 3z"/><path d="M5 16l.8 2.2L8 19l-2.2.8L5 22l-.8-2.2L2 19l2.2-.8L5 16z"/></svg>',
  wand: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 20l9-9"/><path d="M14 4l1 2.5L18 8l-3 1.2L14 12l-1.2-2.8L10 8l2.8-1.2L14 4z"/></svg>',
  mic: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="9" y="3.5" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V20.5"/></svg>',
  briefcase: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3.5" y="7.5" width="17" height="12" rx="2"/><path d="M9 7.5V6a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v1.5M3.5 12.5h17"/></svg>',
  target: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1.5"/></svg>',
  kanban: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3.5" y="4.5" width="5" height="15" rx="1.2"/><rect x="9.5" y="4.5" width="5" height="10" rx="1.2"/><rect x="15.5" y="4.5" width="5" height="12" rx="1.2"/></svg>',
  radar: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M12 3l8 5v8l-8 5-8-5V8l8-5z"/><path d="M12 8v8M8.5 10.5l7 3M8.5 13.5l7-3"/></svg>',
  book: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M5 5.5A2.5 2.5 0 0 1 7.5 3H19v15.5H7.5A2.5 2.5 0 0 0 5 21"/><path d="M5 5.5v15.5"/></svg>',
  chat: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M5 18.5l-1.5 2.5 4-.8A8.5 8.5 0 1 0 5 18.5z"/></svg>',
  chart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 19.5h16M7 16v-5M12 16V7M17 16v-8"/></svg>',
  crown: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M3 8l4 3 5-6 5 6 4-3-2 11H5L3 8z"/><path d="M5 19h14"/></svg>',
  user: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="8" r="3.8"/><path d="M4.5 20.5a7.5 7.5 0 0 1 15 0"/></svg>',
  settings: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9c.3.6.9 1 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg>',
}

function navIcon(name: string) {
  return ICONS[name] || ICONS.grid
}

type NavItem = { key: string; label: string; path: string; icon: string; tag?: string; tagClass?: string }

const navGroups: { group: string; items: NavItem[] }[] = [
  {
    group: '概览',
    items: [{ key: 'dashboard', label: '工作台', path: '/dashboard', icon: 'grid' }],
  },
  {
    group: '求职准备',
    items: [
      { key: 'resumes', label: '简历中心', path: '/resumes', icon: 'file' },
      { key: 'analysis', label: 'AI 简历分析', path: '/analysis', icon: 'spark' },
      { key: 'optimize', label: 'AI 简历优化', path: '/optimize', icon: 'wand', tag: 'AI', tagClass: 'tag-soft' },
      { key: 'interview', label: 'AI 模拟面试', path: '/interview', icon: 'mic' },
      { key: 'intro-practice', label: '自我介绍训练', path: '/intro-practice', icon: 'mic' },
      { key: 'advisor', label: 'AI 求职顾问', path: '/advisor', icon: 'chat', tag: 'Beta', tagClass: 'tag-amber' },
    ],
  },
  {
    group: '找工作',
    items: [
      { key: 'jobs', label: '岗位中心', path: '/jobs', icon: 'briefcase' },
      { key: 'match', label: '岗位匹配', path: '/match', icon: 'target' },
      { key: 'applications', label: '投递管理', path: '/applications', icon: 'kanban' },
    ],
  },
  {
    group: '成长与数据',
    items: [
      { key: 'skills', label: '技能发展', path: '/skills', icon: 'radar' },
      { key: 'learning', label: '学习路线', path: '/learning', icon: 'book' },
      { key: 'analytics', label: '求职数据', path: '/analytics', icon: 'chart' },
    ],
  },
  {
    group: '账户',
    items: [
      { key: 'membership', label: '会员中心', path: '/membership', icon: 'crown' },
      { key: 'settings', label: '设置', path: '/settings', icon: 'settings' },
    ],
  },
]

const visibleNavGroups = computed(() => navGroups)

const flatNav = computed(() => visibleNavGroups.value.flatMap((g) => g.items))

function fmtCmdkDate(iso?: string) {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 10)
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${m}-${day}`
}

const filteredNav = computed(() => {
  const q = cmdkQuery.value.trim().toLowerCase()
  const items = !q
    ? flatNav.value
    : flatNav.value.filter((i) => i.label.toLowerCase().includes(q) || i.path.toLowerCase().includes(q))
  return items.map((i) => ({
    key: i.key,
    label: i.label,
    path: i.path,
    group: '页面' as const,
    hint: i.path,
  }))
})

const filteredResumes = computed(() => {
  const q = cmdkQuery.value.trim().toLowerCase()
  if (!q) return [] as CmdkItem[]
  return cmdkResumes.value
    .filter((r) => {
      const title = (r.title || '').toLowerCase()
      const name = (r.basic_name || '').toLowerCase()
      return title.includes(q) || name.includes(q)
    })
    .map((r) => ({
      key: `resume-${r.id}`,
      label: r.title || r.basic_name || '未命名简历',
      path: `/resumes/${r.id}/edit`,
      group: '简历' as const,
      hint: fmtCmdkDate(r.updated_at),
    }))
})

const filteredJobs = computed(() => {
  const q = cmdkQuery.value.trim().toLowerCase()
  if (!q) return [] as CmdkItem[]
  return cmdkJobs.value
    .filter((j) => {
      const title = (j.title || '').toLowerCase()
      const company = (j.company_name || '').toLowerCase()
      return title.includes(q) || company.includes(q)
    })
    .map((j) => ({
      key: `job-${j.id}`,
      label: j.title,
      path: `/jobs/${j.id}`,
      group: '岗位' as const,
      hint: j.company_name || '',
    }))
})

const cmdkGroups = computed(() => {
  const q = cmdkQuery.value.trim()
  const groups: { title: string; items: CmdkItem[] }[] = []
  if (filteredNav.value.length) {
    groups.push({ title: `页面 ${filteredNav.value.length}`, items: filteredNav.value })
  }
  if (q && filteredResumes.value.length) {
    groups.push({ title: `简历 ${filteredResumes.value.length}`, items: filteredResumes.value })
  }
  if (q && filteredJobs.value.length) {
    groups.push({ title: `岗位 ${filteredJobs.value.length}`, items: filteredJobs.value })
  }
  return groups
})

const cmdkFlat = computed(() => cmdkGroups.value.flatMap((g) => g.items))

const cmdkFailTip = computed(() => {
  if (cmdkResumeFailed.value && cmdkJobFailed.value) return '简历/岗位暂不可搜'
  if (cmdkResumeFailed.value) return '简历暂不可搜'
  if (cmdkJobFailed.value) return '岗位暂不可搜'
  return ''
})

const activeKey = computed(() => {
  const name = String(route.name || 'dashboard')
  if (name === 'resume-edit' || name === 'resume-versions') return 'resumes'
  if (name === 'job-detail') return 'jobs'
  if (name === 'match-report' || name === 'match-history') return 'match'
  if (name === 'application-detail') return 'applications'
  if (name === 'interview-session' || name === 'interview-report') return 'interview'
  if (
    name === 'intro-practice-new' ||
    name === 'intro-practice-session' ||
    name === 'intro-practice-report'
  ) {
    return 'intro-practice'
  }
  if (name === 'skills-gap') return 'skills'
  if (name.startsWith('learning')) return 'learning'
  return name
})

const crumbTitle = computed(() => String(route.meta.title || '工作台'))
const crumbGroup = computed(() => String(route.meta.group || ''))
const quotaPct = computed(() => membership.quotaPct)
const quotaLeft = computed(() => membership.quotaLeft)
const quotaTotal = computed(() => membership.quotaTotal)
const planName = computed(() => membership.planName)
async function loadCmdkIndex() {
  cmdkIndexLoading.value = true
  cmdkResumeFailed.value = false
  cmdkJobFailed.value = false
  try {
    const [rs, jb] = await Promise.allSettled([
      listResumesApi(),
      listJobsApi({ page: 1, page_size: 20 }),
    ])
    if (rs.status === 'fulfilled') {
      const raw = rs.value.data.data
      const list = Array.isArray(raw) ? raw : []
      cmdkResumes.value = list.slice(0, 10)
    } else {
      cmdkResumes.value = []
      cmdkResumeFailed.value = true
    }
    if (jb.status === 'fulfilled') {
      cmdkJobs.value = jb.value.data.data.items || []
    } else {
      cmdkJobs.value = []
      cmdkJobFailed.value = true
    }
  } finally {
    cmdkIndexLoading.value = false
  }
}

function daysSince(iso?: string | null) {
  if (!iso) return 0
  const t = new Date(iso).getTime()
  if (Number.isNaN(t)) return 0
  return Math.floor((Date.now() - t) / 86_400_000)
}

async function loadNotifications() {
  notifyLoading.value = true
  notifyAllFailed.value = false
  notifyItems.value = []
  try {
    const [ov, iv, ap] = await Promise.allSettled([
      analyticsOverviewApi(),
      listInterviewsApi({ page: 1, page_size: 20 }),
      listApplicationsApi({ page: 1, page_size: 20 }),
    ])

    if (ov.status === 'rejected' && iv.status === 'rejected' && ap.status === 'rejected') {
      notifyAllFailed.value = true
      return
    }

    const items: NotifyItem[] = []

    if (ov.status === 'fulfilled') {
      const overview = ov.value.data.data
      const pendingLabels: string[] = []
      if (!auth.user?.profile?.target_position) pendingLabels.push('资料')
      if ((overview.resume_count || 0) <= 0) pendingLabels.push('简历')
      if ((overview.match_count || 0) <= 0) pendingLabels.push('匹配')
      if ((overview.interview_count || 0) <= 0) pendingLabels.push('面试')
      if (pendingLabels.length) {
        items.push({
          key: 'todo-pending',
          title: `还有 ${pendingLabels.length} 项起步任务没完成`,
          sub: pendingLabels.join(' / '),
          path: '/dashboard',
        })
      }
    }

    if (iv.status === 'fulfilled') {
      const list = (iv.value.data.data.items || []).filter((row) =>
        ['submitted', 'completed', 'evaluated'].includes(String(row.status)),
      )
      if (list.length) {
        const latest = list[0]
        items.push({
          key: 'interview-reports',
          title: `有 ${list.length} 份面试报告可查看`,
          sub: latest.job_title || latest.title || '模拟面试',
          path: '/interview',
        })
      }
    }

    if (ap.status === 'fulfilled') {
      const stale = (ap.value.data.data.items || []).filter((row) => {
        if (!['applied', 'screening', 'written_test'].includes(String(row.status))) return false
        return daysSince(row.apply_date || row.created_at) >= 14
      })
      if (stale.length) {
        const sample = stale[0]
        items.push({
          key: 'apps-stale',
          title: `${stale.length} 条投递超过 14 天没更新`,
          sub: `${sample.company_name} · ${sample.job_title}`,
          path: '/applications',
        })
      }
    }

    notifyItems.value = items.slice(0, 4)
  } finally {
    notifyLoading.value = false
  }
}

async function onLogout() {
  userMenuOpen.value = false
  try {
    await ElMessageBox.confirm('退出后需要重新登录才能查看你的简历与投递记录。', '退出登录', {
      confirmButtonText: '退出登录',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await auth.logout()
    router.replace('/login')
  } catch {
    // cancelled
  }
}

function badgeKeyForPath(path: string): string | null {
  const hit = flatNav.value.find(
    (i) =>
      TASK_BADGE_NAV_KEYS.has(i.key) && (path === i.path || path.startsWith(`${i.path}/`)),
  )
  return hit?.key ?? null
}

function go(path: string) {
  const badgeKey = badgeKeyForPath(path)
  if (badgeKey) taskBadge.clear(badgeKey)
  mobileOpen.value = false
  cmdkOpen.value = false
  notifyOpen.value = false
  userMenuOpen.value = false
  router.push(path)
}

function openCmdk() {
  cmdkOpen.value = true
  cmdkQuery.value = ''
  cmdkActive.value = 0
}

function openNotify() {
  notifyOpen.value = !notifyOpen.value
}

function onCmdkEnter() {
  const item = cmdkFlat.value[cmdkActive.value] || cmdkFlat.value[0]
  if (item) go(item.path)
}

function onCmdkKeydown(e: KeyboardEvent) {
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    if (!cmdkFlat.value.length) return
    cmdkActive.value = (cmdkActive.value + 1) % cmdkFlat.value.length
  } else if (e.key === 'ArrowUp') {
    e.preventDefault()
    if (!cmdkFlat.value.length) return
    cmdkActive.value = (cmdkActive.value - 1 + cmdkFlat.value.length) % cmdkFlat.value.length
  }
}

function onKeydown(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    if (cmdkOpen.value) {
      cmdkOpen.value = false
      cmdkQuery.value = ''
    } else {
      openCmdk()
    }
  }
  if (e.key === 'Escape') {
    cmdkOpen.value = false
    notifyOpen.value = false
    userMenuOpen.value = false
    mobileOpen.value = false
  }
}

watch(cmdkOpen, (open) => {
  if (open) void loadCmdkIndex()
})

watch(cmdkFlat, (list) => {
  if (cmdkActive.value >= list.length) cmdkActive.value = Math.max(0, list.length - 1)
})

watch(cmdkQuery, () => {
  cmdkActive.value = 0
})

watch(notifyOpen, (open) => {
  if (open) void loadNotifications()
})

function onMembershipUpdated() {
  void membership.refresh()
}

onMounted(async () => {
  window.addEventListener('keydown', onKeydown)
  window.addEventListener('membership-updated', onMembershipUpdated)
  await membership.ensure()
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('membership-updated', onMembershipUpdated)
})
</script>

<template>
  <div class="shell">
    <aside class="sidebar" :class="{ 'is-open': mobileOpen }" aria-label="主导航">
      <div class="side-brand">
        <span class="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 3l2 5.4L19.5 10 14 12l-2 5.5L10 12 4.5 10 10 8.4 12 3z" />
            <path d="M4 19.5h9" />
          </svg>
        </span>
        <div class="brand-text">
          <b>CareerPilot AI</b>
          <span>AI Career Copilot</span>
        </div>
      </div>

      <div class="side-scroll">
        <div v-for="g in visibleNavGroups" :key="g.group" class="side-group">
          <span class="eyebrow">{{ g.group }}</span>
          <a
            v-for="item in g.items"
            :key="item.key"
            class="side-link"
            :class="{ 'is-active': activeKey === item.key }"
            href="#"
            @click.prevent="go(item.path)"
          >
            <span class="nav-ico" v-html="navIcon(item.icon)" />
            <span class="nav-label">
              {{ item.label }}
              <i
                v-if="taskBadge.has(item.key)"
                class="nav-task-dot"
                aria-label="有已完成任务"
              />
            </span>
            <span v-if="item.tag" class="tag" :class="item.tagClass">{{ item.tag }}</span>
          </a>
        </div>
      </div>

      <div class="side-foot">
        <div class="side-quota">
          <div class="row-between" style="font-weight: 600">
            <span>AI 智能额度</span>
            <span class="mono">{{ quotaLeft }}/{{ quotaTotal }}</span>
          </div>
          <div class="bar"><i :style="{ width: `${quotaPct}%` }" /></div>
          <div class="faint" style="font-size: 11.5px">{{ planName }} · 剩余 {{ quotaLeft }} 次</div>
        </div>
        <div class="side-user" role="button" tabindex="0" @click="userMenuOpen = !userMenuOpen">
          <span class="avatar">{{ auth.initial }}</span>
          <div class="txt grow">
            <b>{{ auth.displayName }}</b>
            <span>{{ planName }}</span>
          </div>
        </div>
      </div>
    </aside>

    <div class="mobile-scrim" :class="{ 'is-on': mobileOpen }" @click="mobileOpen = false" />

    <div class="main">
      <header class="topbar">
        <button class="icon-btn nav-toggle" aria-label="打开导航" @click="mobileOpen = !mobileOpen">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
            <path d="M3.5 6.5h17M3.5 12h17M3.5 17.5h17" />
          </svg>
        </button>
        <div class="tb-crumb">
          <template v-if="crumbGroup">
            <span class="crumb-parent">{{ crumbGroup }}</span>
            <span class="faint">/</span>
          </template>
          <b>{{ crumbTitle }}</b>
        </div>
        <div class="tb-search" role="button" tabindex="0" aria-label="搜索" @click="openCmdk">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
            <circle cx="11" cy="11" r="7" />
            <path d="M20 20l-3.6-3.6" />
          </svg>
          <span>搜索页面、简历、岗位…</span>
          <span class="kbd">⌘K</span>
        </div>
        <div class="tb-actions">
          <span v-if="apiOk === false" class="badge badge-red" title="后端服务当前不可用">服务异常</span>
          <button class="icon-btn tb-btn" aria-label="消息通知" @click="openNotify">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
              <path d="M18 9a6 6 0 1 0-12 0c0 5-2 6.5-2 6.5h16S18 14 18 9z" />
              <path d="M10.3 19a2 2 0 0 0 3.4 0" />
            </svg>
          </button>
          <button class="icon-btn tb-btn" aria-label="会员中心" @click="go('/membership')">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
              <path d="M3 8l4 3 5-6 5 6 4-3-2 11H5L3 8z" />
              <path d="M5 19h14" />
            </svg>
          </button>
          <div class="tb-user" role="button" tabindex="0" @click="userMenuOpen = !userMenuOpen">
            <span class="avatar" style="width: 28px; height: 28px; font-size: 12px">{{ auth.initial }}</span>
            <div class="txt">
              <b>{{ auth.displayName }}</b>
              <span>{{ planName }}</span>
            </div>
          </div>
        </div>
      </header>

      <main class="page">
        <router-view v-slot="{ Component }">
          <keep-alive :include="cachedViewNames">
            <component :is="Component" />
          </keep-alive>
        </router-view>
      </main>
    </div>

    <!-- Command palette -->
    <div v-if="cmdkOpen" class="cmdk-scrim" @click="cmdkOpen = false">
      <div class="cmdk" @click.stop>
        <div class="cmdk-input">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
            <circle cx="11" cy="11" r="7" />
            <path d="M20 20l-3.6-3.6" />
          </svg>
          <input
            v-model="cmdkQuery"
            autofocus
            placeholder="搜索页面、简历、岗位…"
            @keydown.enter.prevent="onCmdkEnter"
            @keydown="onCmdkKeydown"
          />
        </div>
        <div class="cmdk-list">
          <div v-if="cmdkFailTip" class="tiny faint" style="padding: 6px 12px 2px">{{ cmdkFailTip }}</div>
          <div v-if="cmdkIndexLoading" class="tiny faint" style="padding: 6px 12px 2px">正在加载…</div>
          <template v-for="group in cmdkGroups" :key="group.title">
            <div class="tiny faint" style="padding: 8px 12px 4px">{{ group.title }}</div>
            <button
              v-for="item in group.items"
              :key="item.key"
              class="cmdk-item"
              :class="{ 'is-active': cmdkFlat[cmdkActive]?.key === item.key }"
              type="button"
              @click="go(item.path)"
              @mouseenter="cmdkActive = cmdkFlat.findIndex((x) => x.key === item.key)"
            >
              <span>{{ item.label }}</span>
              <span class="faint tiny">{{ item.hint || item.path }}</span>
            </button>
          </template>
          <div v-if="!cmdkIndexLoading && !cmdkFlat.length" class="empty" style="padding: 24px">没有匹配的结果</div>
        </div>
      </div>
    </div>

    <!-- Notifications drawer -->
    <div v-if="notifyOpen" class="drawer-scrim" @click="notifyOpen = false">
      <aside class="drawer" @click.stop>
        <div class="drawer-head">
          <h3>消息通知</h3>
          <button class="icon-btn" type="button" @click="notifyOpen = false">×</button>
        </div>
        <div class="drawer-body">
          <template v-if="notifyLoading">
            <div v-for="i in 3" :key="`sk-${i}`" class="list-row">
              <div class="grow">
                <div class="row-title" style="height: 14px; width: 68%; background: var(--line-2); border-radius: 4px" />
                <div class="row-sub" style="height: 12px; width: 42%; margin-top: 8px; background: var(--line-2); border-radius: 4px" />
              </div>
            </div>
          </template>
          <div v-else-if="notifyAllFailed" class="empty" style="padding: 28px 12px">
            提醒加载失败
            <button type="button" class="faint" style="display: block; margin: 10px auto 0; border: 0; background: transparent; cursor: pointer; text-decoration: underline" @click="loadNotifications">重试</button>
          </div>
          <div v-else-if="!notifyItems.length" class="empty" style="padding: 28px 12px">暂无新通知</div>
          <template v-else>
            <div
              v-for="n in notifyItems"
              :key="n.key"
              class="list-row is-link"
              @click="go(n.path)"
            >
              <div class="grow">
                <div class="row-title">{{ n.title }}</div>
                <div class="row-sub">{{ n.sub }}</div>
              </div>
            </div>
          </template>
        </div>
      </aside>
    </div>

    <!-- User menu -->
    <div v-if="userMenuOpen" class="menu-scrim" @click="userMenuOpen = false">
      <div class="menu user-menu" @click.stop>
        <button type="button" @click="go('/settings?section=profile')">个人资料</button>
        <button type="button" @click="go('/settings')">设置</button>
        <button type="button" @click="go('/membership')">会员与额度</button>
        <button type="button" class="danger" @click="onLogout">退出登录</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.nav-ico {
  width: 18px;
  height: 18px;
  display: grid;
  place-items: center;
  flex: none;
  color: inherit;
}
.nav-ico :deep(svg) {
  width: 16px;
  height: 16px;
}
.nav-label {
  position: relative;
}
.nav-task-dot {
  position: absolute;
  top: -1px;
  right: -9px;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #ff4d4f;
  pointer-events: none;
}
.cmdk-scrim,
.drawer-scrim,
.menu-scrim {
  position: fixed;
  inset: 0;
  z-index: 80;
  background: rgba(10, 23, 48, 0.28);
}
.cmdk {
  width: min(560px, calc(100% - 32px));
  margin: 12vh auto 0;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 16px;
  box-shadow: var(--shadow-lg);
  overflow: hidden;
}
.cmdk-input {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--line-2);
}
.cmdk-input svg {
  width: 18px;
  height: 18px;
  color: var(--faint);
}
.cmdk-input input {
  flex: 1;
  border: 0;
  outline: none;
  background: transparent;
  font-size: 15px;
}
.cmdk-list {
  max-height: 360px;
  overflow: auto;
  padding: 8px;
}
.cmdk-item {
  width: 100%;
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border: 0;
  background: transparent;
  border-radius: 10px;
  cursor: pointer;
  text-align: left;
}
.cmdk-item:hover,
.cmdk-item.is-active {
  background: var(--blue-wash);
}
.drawer {
  position: absolute;
  right: 0;
  top: 0;
  bottom: 0;
  width: min(380px, 100%);
  background: var(--surface);
  border-left: 1px solid var(--line);
  box-shadow: var(--shadow-lg);
  display: flex;
  flex-direction: column;
}
.drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 18px;
  border-bottom: 1px solid var(--line-2);
}
.drawer-body {
  padding: 8px 10px;
  overflow: auto;
  min-height: 120px;
}
.user-menu {
  position: absolute;
  right: 18px;
  top: 58px;
  width: 200px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 12px;
  box-shadow: var(--shadow-md);
  padding: 6px;
  display: flex;
  flex-direction: column;
}
.user-menu button {
  border: 0;
  background: transparent;
  text-align: left;
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
}
.user-menu button:hover {
  background: #eef2f9;
}
.user-menu .danger {
  color: var(--red);
}
.mobile-scrim.show {
  display: block;
}
</style>
