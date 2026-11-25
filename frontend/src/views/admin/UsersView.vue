<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adminUserPatchApi, adminUsersApi, type AdminUser } from '@/api/admin'

const items = ref<AdminUser[]>([])
const total = ref(0)
const loading = ref(false)
const drawer = ref<AdminUser | null>(null)
const filters = reactive({ q: '', plan: '', status: '', page: 1 })

async function load() {
  loading.value = true
  try {
    const { data } = await adminUsersApi({
      q: filters.q || undefined,
      plan: filters.plan || undefined,
      status: filters.status || undefined,
      page: filters.page,
      page_size: 20,
    })
    items.value = data.data.items
    total.value = data.data.total
  } catch {
    ElMessage.error('加载用户失败')
  } finally {
    loading.value = false
  }
}

function openUser(u: AdminUser) {
  drawer.value = u
}

async function toggleActive(u: AdminUser) {
  const next = !u.is_active
  const ok = await ElMessageBox.confirm(
    next ? `恢复用户 ${u.nickname}？` : `禁用用户 ${u.nickname}？`,
    '确认操作',
    { type: 'warning' },
  ).catch(() => false)
  if (!ok) return
  await adminUserPatchApi(u.id, { is_active: next })
  ElMessage.success(next ? '已恢复' : '已禁用')
  await load()
  if (drawer.value?.id === u.id) {
    drawer.value = items.value.find((x) => x.id === u.id) || null
  }
}

async function changePlan(u: AdminUser, plan_code: string) {
  await adminUserPatchApi(u.id, { plan_code })
  ElMessage.success('套餐已更新')
  await load()
  drawer.value = items.value.find((x) => x.id === u.id) || null
}

async function resetPassword(u: AdminUser) {
  const { value } = await ElMessageBox.prompt('输入新密码（至少 6 位）', '重置密码', {
    inputValue: 'careerpilot',
    inputPattern: /.{6,}/,
    inputErrorMessage: '至少 6 位',
  })
  await adminUserPatchApi(u.id, { reset_password: value })
  ElMessage.success('密码已重置')
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">USER OPS</span></div>
        <h1>用户管理</h1>
        <p class="sub">搜索、筛选、禁用/恢复、调整套餐与重置密码。</p>
      </div>
    </div>

    <div class="card" style="margin-bottom: 14px">
      <div class="card-body row gap-10 wrap">
        <input v-model="filters.q" class="input" style="max-width: 220px" placeholder="搜索昵称/邮箱" @keyup.enter="load" />
        <select v-model="filters.plan" class="input" style="max-width: 160px" @change="load">
          <option value="">全部套餐</option>
          <option value="free">免费版</option>
          <option value="pro">VIP 专业版</option>
        </select>
        <select v-model="filters.status" class="input" style="max-width: 140px" @change="load">
          <option value="">全部状态</option>
          <option value="正常">正常</option>
          <option value="已禁用">已禁用</option>
          <option value="已过期">已过期</option>
        </select>
        <button class="btn btn-primary" type="button" :disabled="loading" @click="load">查询</button>
      </div>
    </div>

    <div class="card">
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>用户</th><th>套餐</th><th>状态</th><th>简历</th><th>调用</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="u in items" :key="u.id">
              <td>
                <b>{{ u.nickname }}</b>
                <div class="tiny faint">{{ u.email }}</div>
              </td>
              <td>{{ u.plan_name }}</td>
              <td>
                <span class="badge" :class="u.status === '正常' ? 'badge-green' : u.status === '已禁用' ? 'badge-red' : 'badge-amber'">
                  {{ u.status }}
                </span>
              </td>
              <td class="num">{{ u.resume_count }}</td>
              <td class="num">{{ u.call_count }}</td>
              <td>
                <button class="btn btn-sm btn-ghost" type="button" @click="openUser(u)">详情</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="card-foot tiny faint">共 {{ total }} 人</div>
    </div>

    <div v-if="drawer" class="admin-drawer-mask" @click.self="drawer = null">
      <div class="admin-drawer">
        <div class="row-between" style="margin-bottom: 12px">
          <h3>{{ drawer.nickname }}</h3>
          <button class="btn btn-sm btn-ghost" type="button" @click="drawer = null">关闭</button>
        </div>
        <div class="tiny faint" style="margin-bottom: 12px">{{ drawer.email }} · {{ drawer.plan_name }} · {{ drawer.status }}</div>
        <div class="row gap-8 wrap" style="margin-bottom: 12px">
          <button class="btn btn-sm" type="button" @click="toggleActive(drawer)">
            {{ drawer.is_active ? '禁用账号' : '恢复账号' }}
          </button>
          <button class="btn btn-sm btn-outline" type="button" @click="resetPassword(drawer)">重置密码</button>
        </div>
        <label class="tiny">调整套餐</label>
        <select class="input" :value="drawer.plan_code" @change="changePlan(drawer, ($event.target as HTMLSelectElement).value)">
          <option value="free">免费版</option>
          <option value="pro">VIP 专业版</option>
        </select>
      </div>
    </div>
  </div>
</template>

<style scoped>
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
</style>
