<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { membershipOverviewApi } from '@/api/membership'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const mobileOpen = ref(false)
const cmdkOpen = ref(false)
const cmdkQuery = ref('')
const notifyOpen = ref(false)
const userMenuOpen = ref(false)
const quotaUsed = ref(0)
const quotaTotal = ref(60)
const planName = ref('免费版')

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
      { key: 'advisor', label: 'AI 求职顾问', path: '/advisor', icon: 'chat', tag: 'Beta', tagClass: 'tag-amber' },
      { key: 'analytics', label: '求职数据', path: '/analytics', icon: 'chart' },
    ],
  },
  {
    group: '账户',
    items: [
      { key: 'membership', label: '会员中心', path: '/membership', icon: 'crown' },
      { key: 'profile', label: '个人中心', path: '/profile', icon: 'user' },
    ],
  },
]

const visibleNavGroups = computed(() =>
  navGroups.map((g) => {
    if (g.group !== '账户') return g
    const items = [...g.items]
    if (auth.isAdmin) {
      items.push({ key: 'admin', label: '管理员后台', path: '/admin/overview', icon: 'crown', tag: 'Admin' })
    }
    return { ...g, items }
  }),
)

const flatNav = computed(() => visibleNavGroups.value.flatMap((g) => g.items))

const filteredNav = computed(() => {
  const q = cmdkQuery.value.trim().toLowerCase()
  if (!q) return flatNav.value
  return flatNav.value.filter((i) => i.label.toLowerCase().includes(q) || i.path.includes(q))
})

const activeKey = computed(() => {
  const name = String(route.name || 'dashboard')
  if (name === 'resume-edit' || name === 'resume-versions') return 'resumes'
  if (name === 'job-detail') return 'jobs'
  if (name === 'match-report' || name === 'match-history') return 'match'
  if (name === 'application-detail') return 'applications'
  if (name === 'interview-session' || name === 'interview-report') return 'interview'
  if (name === 'skills-gap') return 'skills'
  if (name.startsWith('learning')) return 'learning'
  return name
})

const crumbTitle = computed(() => String(route.meta.title || '工作台'))
const crumbGroup = computed(() => String(route.meta.group || ''))
const quotaPct = computed(() => {
  if (!quotaTotal.value) return 0
  return Math.min(100, Math.round((quotaUsed.value / quotaTotal.value) * 100))
})
const quotaLeft = computed(() => Math.max(0, quotaTotal.value - quotaUsed.value))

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

function go(path: string) {
  mobileOpen.value = false
  cmdkOpen.value = false
  notifyOpen.value = false
  userMenuOpen.value = false
  router.push(path)
}

function onKeydown(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault()
    cmdkOpen.value = !cmdkOpen.value
    cmdkQuery.value = ''
  }
  if (e.key === 'Escape') {
    cmdkOpen.value = false
    notifyOpen.value = false
    userMenuOpen.value = false
    mobileOpen.value = false
  }
}

async function refreshMembership() {
  try {
    const { data } = await membershipOverviewApi()
    const usage = data.data.usage || {}
    quotaUsed.value = Number(usage.ai_used ?? usage.used ?? 0)
    quotaTotal.value = Number(usage.ai_total ?? usage.total ?? 60) || 60
    planName.value = data.data.plan_name || '免费版'
  } catch {
    // keep defaults
  }
}

onMounted(async () => {
  window.addEventListener('keydown', onKeydown)
  window.addEventListener('membership-updated', refreshMembership)
  await refreshMembership()
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('membership-updated', refreshMembership)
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
            <span class="nav-label">{{ item.label }}</span>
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
        <div class="tb-search" role="button" tabindex="0" aria-label="搜索" @click="cmdkOpen = true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">
            <circle cx="11" cy="11" r="7" />
            <path d="M20 20l-3.6-3.6" />
          </svg>
          <span>搜索页面、简历、岗位…</span>
          <span class="kbd">⌘K</span>
        </div>
        <div class="tb-actions">
          <span class="badge badge-demo" title="业务数据来自真实后端">真实数据</span>
          <button class="icon-btn tb-btn" aria-label="消息通知" @click="notifyOpen = !notifyOpen">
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
        <router-view />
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
          <input v-model="cmdkQuery" autofocus placeholder="跳转到页面…" @keydown.enter="filteredNav[0] && go(filteredNav[0].path)" />
        </div>
        <div class="cmdk-list">
          <button v-for="item in filteredNav" :key="item.key" class="cmdk-item" type="button" @click="go(item.path)">
            <span>{{ item.label }}</span>
            <span class="faint tiny">{{ item.path }}</span>
          </button>
          <div v-if="!filteredNav.length" class="empty" style="padding: 24px">无匹配页面</div>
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
          <div class="list-row">
            <div class="grow">
              <div class="row-title">欢迎使用 CareerPilot</div>
              <div class="row-sub">从简历中心上传第一份简历开始</div>
            </div>
          </div>
          <div class="list-row is-link" @click="go('/interview')">
            <div class="grow">
              <div class="row-title">试试模拟面试</div>
              <div class="row-sub">规则引擎出题与评价已可用</div>
            </div>
          </div>
          <div class="list-row is-link" @click="go('/match')">
            <div class="grow">
              <div class="row-title">去做岗位匹配</div>
              <div class="row-sub">选择简历与岗位生成匹配报告</div>
            </div>
          </div>
        </div>
      </aside>
    </div>

    <!-- User menu -->
    <div v-if="userMenuOpen" class="menu-scrim" @click="userMenuOpen = false">
      <div class="menu user-menu" @click.stop>
        <button type="button" @click="go('/profile')">个人中心</button>
        <button type="button" @click="go('/membership')">会员与额度</button>
        <button v-if="auth.isAdmin" type="button" @click="go('/admin/overview')">管理员后台</button>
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
.cmdk-item:hover {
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
