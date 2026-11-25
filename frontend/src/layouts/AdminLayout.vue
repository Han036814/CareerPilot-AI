<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const mobileOpen = ref(false)

const ICONS: Record<string, string> = {
  grid: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.5"/></svg>',
  users: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="9" cy="8" r="3.2"/><path d="M3.5 19a5.5 5.5 0 0 1 11 0"/><circle cx="17" cy="9" r="2.4"/><path d="M14.2 19a4.2 4.2 0 0 1 6.3-3.6"/></svg>',
  card: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3" y="6" width="18" height="12" rx="2"/><path d="M3 10h18M7 14h3"/></svg>',
  cpu: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="7" y="7" width="10" height="10" rx="1.5"/><path d="M10 3.5v3.5M14 3.5v3.5M10 17v3.5M14 17v3.5M3.5 10h3.5M3.5 14h3.5M17 10h3.5M17 14h3.5"/></svg>',
  activity: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M3 12h4l2.5-6 4 12L16 12h5"/></svg>',
  inbox: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 13l2.2-7.2A2 2 0 0 1 8.1 4.5h7.8a2 2 0 0 1 1.9 1.3L20 13"/><path d="M4 13h4.2a2 2 0 0 1 1.8 1.1l.4.8a2 2 0 0 0 1.8 1.1h1.6a2 2 0 0 0 1.8-1.1l.4-.8A2 2 0 0 1 15.8 13H20v4.5A2 2 0 0 1 18 20H6a2 2 0 0 1-2-2.5V13z"/></svg>',
}

function navIcon(name: string) {
  return ICONS[name] || ICONS.grid
}

const navGroups = [
  {
    group: '运营',
    items: [
      { key: 'admin-overview', label: '数据概览', path: '/admin/overview', icon: 'grid' },
      { key: 'admin-users', label: '用户管理', path: '/admin/users', icon: 'users', tag: '12+' },
      { key: 'admin-plans', label: '会员套餐', path: '/admin/plans', icon: 'card' },
      { key: 'admin-ai', label: 'AI 使用管理', path: '/admin/ai', icon: 'cpu', tag: 'Live' },
    ],
  },
  {
    group: '支持与审计',
    items: [
      { key: 'admin-logs', label: '系统日志', path: '/admin/logs', icon: 'activity' },
      { key: 'admin-feedback', label: '用户反馈', path: '/admin/feedback', icon: 'inbox', tag: '2' },
    ],
  },
]

const crumbTitle = computed(() => String(route.meta.title || '数据概览'))
const crumbGroup = computed(() => String(route.meta.group || '运营总览'))
const activeKey = computed(() => String(route.name || 'admin-overview'))

function go(path: string) {
  mobileOpen.value = false
  router.push(path)
}

async function onLogout() {
  try {
    await ElMessageBox.confirm('退出管理后台？', '退出登录', {
      confirmButtonText: '退出',
      cancelButtonText: '取消',
      type: 'warning',
    })
    await auth.logout()
    router.replace('/admin/login')
  } catch {
    // cancelled
  }
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') mobileOpen.value = false
}

onMounted(() => {
  document.body.classList.add('admin')
  window.addEventListener('keydown', onKeydown)
})
onUnmounted(() => {
  document.body.classList.remove('admin')
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div class="shell admin-shell">
    <aside class="sidebar" :class="{ 'is-open': mobileOpen }" aria-label="管理后台导航">
      <div class="side-brand">
        <span class="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 3l2 5.4L19.5 10 14 12l-2 5.5L10 12 4.5 10 10 8.4 12 3z" />
            <path d="M4 19.5h9" />
          </svg>
        </span>
        <div class="brand-text">
          <b>CareerPilot</b>
          <span>Admin Console</span>
        </div>
      </div>

      <div class="side-scroll">
        <div v-for="g in navGroups" :key="g.group" class="side-group">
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
            <span v-if="item.tag" class="tag" :class="{ 'tag-soft': item.tag !== 'Live' }">{{ item.tag }}</span>
          </a>
        </div>
      </div>

      <div class="side-foot">
        <div class="side-quota">
          <div class="row-between" style="font-weight: 600">
            <span>AI 调用配额</span>
            <span class="mono">62%</span>
          </div>
          <div class="bar"><i style="width: 62%" /></div>
          <div class="faint" style="font-size: 11.5px">本月演示配额</div>
        </div>
        <div class="side-user">
          <span class="avatar">管</span>
          <div class="txt grow">
            <b>{{ auth.displayName || 'admin' }}</b>
            <span>超级管理员</span>
          </div>
        </div>
        <button class="btn btn-sm btn-block mt-8 admin-logout-btn" type="button" @click="onLogout">退出登录</button>
      </div>
    </aside>

    <div class="mobile-scrim" :class="{ 'is-on': mobileOpen }" @click="mobileOpen = false" />

    <div class="main">
      <header class="topbar">
        <button class="icon-btn nav-toggle" type="button" aria-label="打开导航" @click="mobileOpen = true">☰</button>
        <div class="tb-crumb">
          <span v-if="crumbGroup" class="crumb-parent">{{ crumbGroup }}</span>
          <b>{{ crumbTitle }}</b>
        </div>
        <div class="tb-actions">
          <span class="badge badge-demo">演示数据</span>
          <a class="btn btn-sm btn-outline" href="#" @click.prevent="go('/dashboard')">返回用户端</a>
          <div class="tb-user">
            <span class="avatar">管</span>
            <div class="txt">
              <b>{{ auth.displayName || 'admin' }}</b>
              <span>超级管理员</span>
            </div>
          </div>
        </div>
      </header>
      <main class="page">
        <router-view />
      </main>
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
  width: 17px;
  height: 17px;
}
.admin-logout-btn {
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: rgba(255, 255, 255, 0.8);
}
.tb-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
}
</style>
