<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { adminLogsApi, type AuditLogItem } from '@/api/admin'

const tab = ref<'login' | 'operation' | 'error'>('login')
const items = ref<AuditLogItem[]>([])
const risk = ref<Record<string, number>>({})
const loading = ref(false)
const loadFailed = ref(false)

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    const { data } = await adminLogsApi({ category: tab.value, page: 1, page_size: 30 })
    items.value = data.data.items
    risk.value = data.data.risk_stats || {}
  } catch {
    items.value = []
    loadFailed.value = true
    ElMessage.error('加载日志失败')
  } finally {
    loading.value = false
  }
}

function switchTab(t: 'login' | 'operation' | 'error') {
  tab.value = t
  load()
}

onMounted(load)
</script>

<template>
  <div class="logs-page">
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">AUDIT</span></div>
        <h1>系统日志</h1>
        <p class="sub">登录记录 / 用户操作 / 系统异常。</p>
      </div>
    </div>

    <div class="grid g-3 kpi-row">
      <div class="kpi admin-stat"><div class="kpi-label">登录失败/拦截</div><div class="kpi-value">{{ risk.login_fail || 0 }}</div></div>
      <div class="kpi admin-stat"><div class="kpi-label">未处理异常</div><div class="kpi-value">{{ risk.errors_open || 0 }}</div></div>
      <div class="kpi admin-stat"><div class="kpi-label">今日操作</div><div class="kpi-value">{{ risk.ops_today || 0 }}</div></div>
    </div>

    <div class="login-mode-tabs tabs-bar">
      <button type="button" class="mode-tab" :class="{ active: tab === 'login' }" @click="switchTab('login')">登录</button>
      <button type="button" class="mode-tab" :class="{ active: tab === 'operation' }" @click="switchTab('operation')">操作</button>
      <button type="button" class="mode-tab" :class="{ active: tab === 'error' }" @click="switchTab('error')">异常</button>
    </div>

    <div v-if="loading" class="tiny faint load-hint">正在加载日志…</div>
    <div v-if="loadFailed && !loading" class="tiny faint load-hint">加载失败，请切换分类重试</div>

    <div class="card">
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr><th>时间</th><th>主体</th><th>动作</th><th>对象</th><th>IP</th><th>状态</th></tr>
          </thead>
          <tbody>
            <tr v-if="!loading && !items.length">
              <td colspan="6" class="tiny faint">该分类暂无记录</td>
            </tr>
            <template v-else-if="!loading">
              <tr v-for="r in items" :key="r.id">
                <td class="tiny">{{ r.created_at?.slice(0, 19).replace('T', ' ') }}</td>
                <td>{{ r.actor }}</td>
                <td>{{ r.action }}</td>
                <td class="tiny">{{ r.target || '—' }}</td>
                <td class="mono tiny">{{ r.ip || '—' }}</td>
                <td><span class="badge">{{ r.status }}</span></td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<style scoped>
.logs-page {
  min-width: 0;
}
.kpi-row {
  margin-bottom: 14px;
}
.tabs-bar {
  max-width: 420px;
  margin-bottom: 12px;
}
.load-hint {
  margin-bottom: 10px;
}
.login-mode-tabs {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 6px;
  padding: 4px;
  background: #eef2f9;
  border-radius: 12px;
}
.mode-tab {
  height: 36px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: var(--muted);
  font-weight: 600;
  cursor: pointer;
}
.mode-tab.active {
  background: #fff;
  color: var(--ink);
  box-shadow: var(--shadow-xs);
}
</style>
