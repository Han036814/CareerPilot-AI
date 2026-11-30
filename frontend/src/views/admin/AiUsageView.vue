<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  adminAiCostsApi,
  adminAiLimitsApi,
  adminAiLimitsPatchApi,
  adminAiUsageApi,
  type AiUsageItem,
} from '@/api/admin'

const items = ref<AiUsageItem[]>([])
const total = ref(0)
const loading = ref(false)
const kpis = ref<Record<string, number>>({})
const costs = ref<{ name: string; calls: number; cost: number }[]>([])
const featureOptions = ref<string[]>([])
const limits = reactive({
  free_rpm: 20,
  pro_rpm: 60,
  max_rpm: 120,
  free_concurrency: 1,
  pro_concurrency: 3,
  max_concurrency: 5,
})
const filters = reactive({ feature: '', status: '', page: 1, page_size: 20 })

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / filters.page_size)))
const totalCost = computed(() => {
  const fromKpi = Number(kpis.value.cost)
  if (!Number.isNaN(fromKpi) && fromKpi > 0) return fromKpi
  return costs.value.reduce((s, c) => s + (c.cost || 0), 0)
})

async function loadMeta() {
  try {
    const { data: usage } = await adminAiUsageApi({ page: 1, page_size: 50 })
    const feats = new Set<string>()
    for (const it of usage.data.items || []) {
      if (it.feature) feats.add(it.feature)
    }
    featureOptions.value = Array.from(feats)
    kpis.value = usage.data.kpis || {}
  } catch {
    ElMessage.error('加载调用明细失败')
  }
  try {
    const { data: costRes } = await adminAiCostsApi()
    costs.value = costRes.data.by_model || []
  } catch {
    ElMessage.error('加载成本数据失败')
  }
  try {
    const { data: lim } = await adminAiLimitsApi()
    Object.assign(limits, lim.data)
  } catch {
    ElMessage.error('加载限流配置失败')
  }
}

async function load() {
  loading.value = true
  try {
    const { data: usage } = await adminAiUsageApi({
      feature: filters.feature || undefined,
      status: filters.status || undefined,
      page: filters.page,
      page_size: filters.page_size,
    })
    items.value = usage.data.items
    total.value = usage.data.total
    if (usage.data.kpis) kpis.value = usage.data.kpis
  } catch {
    ElMessage.error('加载 AI 用量失败')
  } finally {
    loading.value = false
  }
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

function costShare(c: { cost: number }) {
  if (!totalCost.value) return null
  return ((c.cost / totalCost.value) * 100).toFixed(0)
}

async function saveLimits() {
  const keys = [
    'free_rpm',
    'pro_rpm',
    'max_rpm',
    'free_concurrency',
    'pro_concurrency',
    'max_concurrency',
  ] as const
  const payload: Record<string, number> = {}
  for (const k of keys) {
    const n = Number(limits[k])
    if (!Number.isInteger(n) || n < 1) {
      ElMessage.warning('限流值必须为 ≥1 的整数')
      return
    }
    payload[k] = n
  }
  try {
    await adminAiLimitsPatchApi(payload)
    ElMessage.success('限流配置已保存')
  } catch {
    ElMessage.error('保存失败')
  }
}

onMounted(async () => {
  await loadMeta()
  await load()
})
</script>

<template>
  <div class="ai-page">
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">AI COST</span></div>
        <h1>AI 使用管理</h1>
        <p class="sub">调用明细、成本与限流配置。</p>
      </div>
    </div>

    <div class="grid g-4 two-up kpi-row">
      <div class="kpi admin-stat"><div class="kpi-label">调用总量</div><div class="kpi-value">{{ kpis.total || 0 }}</div></div>
      <div class="kpi admin-stat"><div class="kpi-label">成功</div><div class="kpi-value">{{ kpis.success || 0 }}</div></div>
      <div class="kpi admin-stat"><div class="kpi-label">失败/超时</div><div class="kpi-value">{{ kpis.failed || 0 }}</div></div>
      <div class="kpi admin-stat"><div class="kpi-label">成本</div><div class="kpi-value">¥{{ (kpis.cost || 0).toFixed(2) }}</div></div>
    </div>

    <div class="card filter-card">
      <div class="card-body row gap-10 wrap">
        <select v-model="filters.feature" class="input filter-feature" @change="onFilterChange">
          <option value="">全部能力</option>
          <option v-for="f in featureOptions" :key="f" :value="f">{{ f }}</option>
        </select>
        <select v-model="filters.status" class="input filter-status" @change="onFilterChange">
          <option value="">全部状态</option>
          <option>成功</option>
          <option>失败</option>
          <option>超时</option>
        </select>
        <select v-model.number="filters.page_size" class="input filter-size" @change="onFilterChange">
          <option :value="20">每页 20</option>
          <option :value="50">每页 50</option>
        </select>
        <button class="btn btn-primary" type="button" :disabled="loading" @click="load">刷新</button>
      </div>
    </div>

    <div class="grid g-2-1 main-grid">
      <div class="card">
        <div class="card-head"><h3>调用明细</h3></div>
        <div v-if="loading" class="tiny faint load-hint">正在加载调用明细…</div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr><th>ID</th><th>用户</th><th>能力</th><th>模型</th><th>Token</th><th>耗时</th><th>成本</th><th>状态</th></tr>
            </thead>
            <tbody>
              <tr v-if="loading">
                <td colspan="8" class="tiny faint">加载中…</td>
              </tr>
              <tr v-else-if="!items.length">
                <td colspan="8" class="tiny faint">暂无调用记录</td>
              </tr>
              <template v-else>
                <tr v-for="r in items" :key="r.id">
                  <td class="mono tiny">{{ r.request_id || r.id }}</td>
                  <td>{{ r.user_label }}</td>
                  <td>{{ r.feature }}</td>
                  <td class="mono tiny">{{ r.model }}</td>
                  <td class="num">{{ r.tokens.toLocaleString() }}</td>
                  <td class="num">{{ (r.latency_ms / 1000).toFixed(2) }}s</td>
                  <td class="num">¥{{ r.cost.toFixed(2) }}</td>
                  <td>
                    <span
                      class="badge"
                      :class="r.status === '成功' ? 'badge-green' : r.status === '超时' ? 'badge-amber' : 'badge-red'"
                    >
                      {{ r.status }}
                    </span>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
        <div class="card-foot list-foot">
          <span class="tiny faint">共 {{ total }} 条 · 第 {{ filters.page }} / {{ totalPages }} 页</span>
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

      <div>
        <div class="card side-card">
          <div class="card-head"><h3>成本按模型</h3></div>
          <div class="card-body">
            <div v-for="c in costs" :key="c.name" class="cost-row">
              <span class="mono tiny">{{ c.name }} · {{ c.calls }} 次 · ¥{{ c.cost.toFixed(2) }}</span>
              <b v-if="costShare(c) != null" class="tiny">{{ costShare(c) }}%</b>
            </div>
            <div v-if="!costs.length" class="tiny faint">暂无成本数据</div>
          </div>
        </div>
        <div class="card">
          <div class="card-head"><h3>限流与额度</h3></div>
          <div class="card-body limits-grid">
            <label class="tiny">免费 RPM <input v-model.number="limits.free_rpm" class="input" type="number" min="1" /></label>
            <label class="tiny">专业 RPM <input v-model.number="limits.pro_rpm" class="input" type="number" min="1" /></label>
            <label class="tiny">尊享 RPM <input v-model.number="limits.max_rpm" class="input" type="number" min="1" /></label>
            <label class="tiny">免费并发 <input v-model.number="limits.free_concurrency" class="input" type="number" min="1" /></label>
            <label class="tiny">专业并发 <input v-model.number="limits.pro_concurrency" class="input" type="number" min="1" /></label>
            <label class="tiny">尊享并发 <input v-model.number="limits.max_concurrency" class="input" type="number" min="1" /></label>
            <button class="btn btn-primary btn-sm" type="button" @click="saveLimits">保存配置</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ai-page {
  min-width: 0;
}
.kpi-row {
  margin-bottom: 14px;
}
.filter-card {
  margin-bottom: 14px;
}
.filter-feature {
  max-width: 160px;
}
.filter-status {
  max-width: 140px;
}
.filter-size {
  max-width: 120px;
}
.main-grid {
  align-items: start;
}
.load-hint {
  padding: 0 16px 8px;
}
.list-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.side-card {
  margin-bottom: 14px;
}
.cost-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}
.limits-grid {
  display: grid;
  gap: 8px;
}

@media (max-width: 768px) {
  .main-grid {
    display: flex;
    flex-direction: column;
  }
  .filter-feature,
  .filter-status,
  .filter-size {
    max-width: none;
    width: 100%;
  }
}
</style>
