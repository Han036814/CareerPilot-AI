<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  adminPlansApi,
  adminUserPatchApi,
  adminUsersApi,
  type AdminPlan,
  type AdminUser,
} from '@/api/admin'

const items = ref<AdminUser[]>([])
const total = ref(0)
const loading = ref(false)
const drawer = ref<AdminUser | null>(null)
const plans = ref<AdminPlan[]>([])
const filters = reactive({ q: '', plan: '', status: '', page: 1, page_size: 20 })

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / filters.page_size)))

async function load() {
  loading.value = true
  try {
    const { data } = await adminUsersApi({
      q: filters.q || undefined,
      plan: filters.plan || undefined,
      status: filters.status || undefined,
      page: filters.page,
      page_size: filters.page_size,
    })
    items.value = data.data.items
    total.value = data.data.total
  } catch {
    ElMessage.error('加载用户失败')
  } finally {
    loading.value = false
  }
}

function search() {
  filters.page = 1
  load()
}

function onFilterChange() {
  filters.page = 1
  load()
}

function prevPage() {
  if (filters.page <= 1) return
  filters.page -= 1
  load()
}

function nextPage() {
  if (filters.page >= totalPages.value) return
  filters.page += 1
  load()
}

function openUser(u: AdminUser) {
  drawer.value = u
}

function fmtActive(v?: string | null) {
  if (!v) return '—'
  return v.slice(0, 16)
}

async function toggleActive(u: AdminUser) {
  const next = !u.is_active
  const ok = await ElMessageBox.confirm(
    next ? `恢复用户 ${u.nickname}？` : `禁用用户 ${u.nickname}？`,
    '确认操作',
    { type: 'warning' },
  ).catch(() => false)
  if (!ok) return
  try {
    await adminUserPatchApi(u.id, { is_active: next })
    ElMessage.success(next ? '已恢复' : '已禁用')
    await load()
    if (drawer.value?.id === u.id) {
      drawer.value = items.value.find((x) => x.id === u.id) || null
    }
  } catch {
    ElMessage.error('操作失败')
  }
}

async function changePlan(u: AdminUser, plan_code: string) {
  if (plan_code === u.plan_code) return
  const name = plans.value.find((p) => p.code === plan_code)?.name || plan_code
  try {
    await ElMessageBox.confirm(`将 ${u.nickname} 的套餐改为「${name}」？`, '调整套餐', {
      confirmButtonText: '确认',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  try {
    await adminUserPatchApi(u.id, { plan_code })
    ElMessage.success('套餐已更新')
    await load()
    drawer.value = items.value.find((x) => x.id === u.id) || null
  } catch {
    ElMessage.error('套餐更新失败')
  }
}

async function resetPassword(u: AdminUser) {
  try {
    const { value } = await ElMessageBox.prompt('输入新密码（至少 6 位）', '重置密码', {
      inputValue: '',
      inputPattern: /.{6,}/,
      inputErrorMessage: '至少 6 位（后端要求）',
    })
    await adminUserPatchApi(u.id, { reset_password: value })
    ElMessage.success('密码已重置')
  } catch (err) {
    if (err === 'cancel' || err === 'close') return
    ElMessage.error('密码重置失败')
  }
}

onMounted(async () => {
  const [plansRes] = await Promise.allSettled([adminPlansApi(), load()])
  if (plansRes.status === 'fulfilled') {
    plans.value = plansRes.value.data.data || []
  }
})
</script>

<template>
  <div class="users-page">
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">USER OPS</span></div>
        <h1>用户管理</h1>
        <p class="sub">搜索、筛选、禁用/恢复、调整套餐与重置密码。</p>
      </div>
    </div>

    <div class="card filter-card">
      <div class="card-body row gap-10 wrap">
        <input
          v-model="filters.q"
          class="input filter-q"
          placeholder="搜索昵称/邮箱"
          @keyup.enter="search"
        />
        <select v-model="filters.plan" class="input filter-plan" @change="onFilterChange">
          <option value="">全部套餐</option>
          <option v-for="p in plans" :key="p.code" :value="p.code">{{ p.name }}</option>
        </select>
        <select v-model="filters.status" class="input filter-status" @change="onFilterChange">
          <option value="">全部状态</option>
          <option value="正常">正常</option>
          <option value="已禁用">已禁用</option>
          <option value="已过期">已过期</option>
        </select>
        <select v-model.number="filters.page_size" class="input filter-size" @change="onFilterChange">
          <option :value="20">每页 20</option>
          <option :value="50">每页 50</option>
        </select>
        <button class="btn btn-primary" type="button" :disabled="loading" @click="search">查询</button>
      </div>
    </div>

    <div v-if="loading" class="tiny faint load-hint">正在加载用户…（约 5 秒）</div>

    <div class="card">
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>用户</th>
              <th>套餐</th>
              <th>状态</th>
              <th>简历</th>
              <th>调用</th>
              <th class="col-active">最近活跃</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="7" class="tiny faint">加载中…</td>
            </tr>
            <tr v-else-if="!items.length">
              <td colspan="7" class="tiny faint">没有符合条件的用户</td>
            </tr>
            <template v-else>
              <tr v-for="u in items" :key="u.id">
                <td>
                  <b>{{ u.nickname }}</b>
                  <div class="tiny faint">{{ u.email }}</div>
                </td>
                <td>{{ u.plan_name }}</td>
                <td>
                  <span
                    class="badge"
                    :class="u.status === '正常' ? 'badge-green' : u.status === '已禁用' ? 'badge-red' : 'badge-amber'"
                  >
                    {{ u.status }}
                  </span>
                </td>
                <td class="num">{{ u.resume_count }}</td>
                <td class="num">{{ u.call_count }}</td>
                <td class="col-active tiny">{{ fmtActive(u.last_active_at) }}</td>
                <td>
                  <button class="btn btn-sm btn-ghost" type="button" @click="openUser(u)">详情</button>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
      <div class="card-foot users-foot">
        <span class="tiny faint">共 {{ total }} 人 · 第 {{ filters.page }} / {{ totalPages }} 页</span>
        <div class="row gap-8">
          <button class="btn btn-sm btn-outline" type="button" :disabled="loading || filters.page <= 1" @click="prevPage">
            上一页
          </button>
          <button
            class="btn btn-sm btn-outline"
            type="button"
            :disabled="loading || filters.page >= totalPages"
            @click="nextPage"
          >
            下一页
          </button>
        </div>
      </div>
    </div>

    <div v-if="drawer" class="admin-drawer-mask" @click.self="drawer = null">
      <div class="admin-drawer">
        <div class="row-between drawer-head">
          <h3>{{ drawer.nickname }}</h3>
          <button class="btn btn-sm btn-ghost" type="button" @click="drawer = null">关闭</button>
        </div>
        <div class="tiny faint drawer-meta">{{ drawer.email }} · {{ drawer.plan_name }} · {{ drawer.status }}</div>
        <div class="row gap-8 wrap drawer-actions">
          <button class="btn btn-sm" type="button" @click="toggleActive(drawer)">
            {{ drawer.is_active ? '禁用账号' : '恢复账号' }}
          </button>
          <button class="btn btn-sm btn-outline" type="button" @click="resetPassword(drawer)">重置密码</button>
        </div>
        <label class="tiny">调整套餐</label>
        <select
          class="input"
          :value="drawer.plan_code"
          @change="changePlan(drawer, ($event.target as HTMLSelectElement).value)"
        >
          <option v-for="p in plans" :key="p.code" :value="p.code">{{ p.name }}</option>
        </select>
      </div>
    </div>
  </div>
</template>

<style scoped>
.users-page {
  min-width: 0;
}
.filter-card {
  margin-bottom: 14px;
}
.filter-q {
  max-width: 220px;
}
.filter-plan {
  max-width: 160px;
}
.filter-status {
  max-width: 140px;
}
.filter-size {
  max-width: 120px;
}
.load-hint {
  margin-bottom: 10px;
}
.users-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.drawer-head {
  margin-bottom: 12px;
}
.drawer-meta {
  margin-bottom: 12px;
}
.drawer-actions {
  margin-bottom: 12px;
}
.admin-drawer-mask {
  position: fixed;
  inset: 0;
  background: rgba(10, 23, 48, 0.28);
  z-index: 40;
  display: flex;
  justify-content: flex-end;
}
.admin-drawer {
  width: min(420px, 100%);
  background: #fff;
  padding: 20px;
  box-shadow: -8px 0 30px rgba(10, 23, 48, 0.12);
}

@media (max-width: 768px) {
  .col-active {
    display: none;
  }
  .filter-q,
  .filter-plan,
  .filter-status,
  .filter-size {
    max-width: none;
    width: 100%;
  }
}
</style>
