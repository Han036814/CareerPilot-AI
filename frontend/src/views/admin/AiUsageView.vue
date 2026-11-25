<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  adminAiCostsApi,
  adminAiLimitsApi,
  adminAiLimitsPatchApi,
  adminAiUsageApi,
  type AiUsageItem,
} from '@/api/admin'

const items = ref<AiUsageItem[]>([])
const kpis = ref<Record<string, number>>({})
const costs = ref<{ name: string; calls: number; cost: number }[]>([])
const limits = reactive({
  free_rpm: 20,
  pro_rpm: 60,
  max_rpm: 120,
  free_concurrency: 1,
  pro_concurrency: 3,
  max_concurrency: 5,
})
const filters = reactive({ feature: '', status: '' })

async function load() {
  try {
    const [{ data: usage }, { data: costRes }, { data: lim }] = await Promise.all([
      adminAiUsageApi({
        feature: filters.feature || undefined,
        status: filters.status || undefined,
        page: 1,
        page_size: 30,
      }),
      adminAiCostsApi(),
      adminAiLimitsApi(),
    ])
    items.value = usage.data.items
    kpis.value = usage.data.kpis || {}
    costs.value = costRes.data.by_model || []
    Object.assign(limits, lim.data)
  } catch {
    ElMessage.error('加载 AI 用量失败')
  }
}

async function saveLimits() {
  await adminAiLimitsPatchApi({ ...limits })
  ElMessage.success('限流配置已保存')
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">AI COST</span></div>
        <h1>AI 使用管理</h1>
        <p class="sub">调用明细、成本与限流配置。</p>
      </div>
    </div>

    <div class="grid g-4 two-up" style="margin-bottom: 14px">
      <div class="kpi admin-stat"><div class="kpi-label">调用总量</div><div class="kpi-value">{{ kpis.total || 0 }}</div></div>
      <div class="kpi admin-stat"><div class="kpi-label">成功</div><div class="kpi-value">{{ kpis.success || 0 }}</div></div>
      <div class="kpi admin-stat"><div class="kpi-label">失败/超时</div><div class="kpi-value">{{ kpis.failed || 0 }}</div></div>
      <div class="kpi admin-stat"><div class="kpi-label">成本</div><div class="kpi-value">¥{{ (kpis.cost || 0).toFixed(2) }}</div></div>
    </div>

    <div class="card" style="margin-bottom: 14px">
      <div class="card-body row gap-10 wrap">
        <select v-model="filters.feature" class="input" style="max-width: 160px" @change="load">
          <option value="">全部能力</option>
          <option>简历优化</option>
          <option>模拟面试</option>
          <option>简历分析</option>
          <option>岗位匹配</option>
          <option>AI 顾问</option>
        </select>
        <select v-model="filters.status" class="input" style="max-width: 140px" @change="load">
          <option value="">全部状态</option>
          <option>成功</option>
          <option>失败</option>
          <option>超时</option>
        </select>
        <button class="btn btn-primary" type="button" @click="load">刷新</button>
      </div>
    </div>

    <div class="grid g-2-1" style="align-items: start">
      <div class="card">
        <div class="card-head"><h3>调用明细</h3></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr><th>ID</th><th>用户</th><th>能力</th><th>模型</th><th>Token</th><th>耗时</th><th>成本</th><th>状态</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in items" :key="r.id">
                <td class="mono tiny">{{ r.request_id || r.id }}</td>
                <td>{{ r.user_label }}</td>
                <td>{{ r.feature }}</td>
                <td class="mono tiny">{{ r.model }}</td>
                <td class="num">{{ r.tokens.toLocaleString() }}</td>
                <td class="num">{{ (r.latency_ms / 1000).toFixed(2) }}s</td>
                <td class="num">¥{{ r.cost.toFixed(2) }}</td>
                <td>
                  <span class="badge" :class="r.status === '成功' ? 'badge-green' : r.status === '超时' ? 'badge-amber' : 'badge-red'">
                    {{ r.status }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div>
        <div class="card" style="margin-bottom: 14px">
          <div class="card-head"><h3>成本按模型</h3></div>
          <div class="card-body">
            <div v-for="c in costs" :key="c.name" class="row-between" style="margin-bottom: 8px">
              <span class="mono tiny">{{ c.name }}</span>
              <b>¥{{ c.cost.toFixed(2) }}</b>
            </div>
          </div>
        </div>
        <div class="card">
          <div class="card-head"><h3>限流与额度</h3></div>
          <div class="card-body" style="display: grid; gap: 8px">
            <label class="tiny">免费 RPM <input v-model.number="limits.free_rpm" class="input" type="number" /></label>
            <label class="tiny">专业 RPM <input v-model.number="limits.pro_rpm" class="input" type="number" /></label>
            <label class="tiny">尊享 RPM <input v-model.number="limits.max_rpm" class="input" type="number" /></label>
            <button class="btn btn-primary btn-sm" type="button" @click="saveLimits">保存配置</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
