<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { adminOverviewApi, type AdminOverview } from '@/api/admin'

const data = ref<AdminOverview | null>(null)
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    const { data: res } = await adminOverviewApi()
    data.value = res.data
  } catch {
    ElMessage.error('加载概览失败')
  } finally {
    loading.value = false
  }
}

function exportReport() {
  if (!data.value) {
    ElMessage.warning('暂无数据可导出')
    return
  }
  const d = data.value
  const lines = [
    '指标,数值',
    `注册用户,${d.kpis.users ?? 0}`,
    `活跃用户,${d.kpis.active ?? 0}`,
    `VIP 付费,${d.kpis.vip ?? 0}`,
    `AI 调用,${d.kpis.calls ?? 0}`,
    `健康状态,${d.health?.message || ''}`,
    '',
    '套餐,用户数',
    ...(d.plan_mix || []).map((p) => `${p.name},${p.value}`),
  ]
  const blob = new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `careerpilot-overview-${new Date().toISOString().slice(0, 10)}.csv`
  a.click()
  URL.revokeObjectURL(url)
  ElMessage.success('报表已导出')
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow">
          <span class="eyebrow">PLATFORM OVERVIEW</span>
          <span class="admin-env"><i class="dot" />Production</span>
        </div>
        <h1>数据概览</h1>
        <p class="sub">平台注册、活跃、付费与 AI 调用的核心指标。</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-outline" type="button" @click="exportReport">导出报表</button>
        <button class="btn btn-primary" type="button" :disabled="loading" @click="load">刷新数据</button>
      </div>
    </div>

    <div v-if="data" class="admin-hero" style="margin-bottom: 16px">
      <div class="grow">
        <div class="ah-title">平台运行正常</div>
        <div class="ah-sub">{{ data.health.message }}</div>
      </div>
      <div class="row gap-8 wrap">
        <span class="health-chip"><i class="dot" style="background: var(--green)" />API {{ data.health.api }}</span>
        <span class="health-chip"><i class="dot" style="background: var(--green)" />模型 {{ data.health.model }}</span>
        <span class="badge badge-demo">演示数据</span>
      </div>
    </div>

    <div v-if="data" class="grid g-4 two-up">
      <div class="kpi admin-stat">
        <div class="kpi-label"><span>注册用户</span></div>
        <div class="kpi-value">{{ data.kpis.users?.toLocaleString() }}</div>
      </div>
      <div class="kpi admin-stat">
        <div class="kpi-label"><span>活跃用户</span></div>
        <div class="kpi-value">{{ data.kpis.active?.toLocaleString() }}</div>
      </div>
      <div class="kpi admin-stat">
        <div class="kpi-label"><span>VIP 付费</span></div>
        <div class="kpi-value">{{ data.kpis.vip?.toLocaleString() }}</div>
      </div>
      <div class="kpi admin-stat">
        <div class="kpi-label"><span>AI 调用</span></div>
        <div class="kpi-value">{{ data.kpis.calls?.toLocaleString() }}</div>
      </div>
    </div>

    <div v-if="data" class="grid g-2 mt-16" style="align-items: start">
      <div class="card">
        <div class="card-head"><h3>套餐结构</h3></div>
        <div class="card-body">
          <div v-for="p in data.plan_mix" :key="p.name" class="row-between" style="margin-bottom: 10px">
            <span>{{ p.name }}</span>
            <b class="mono">{{ p.value.toLocaleString() }}</b>
          </div>
        </div>
      </div>
      <div class="card">
        <div class="card-head"><h3>模型调用分布</h3></div>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr><th>模型</th><th>调用</th><th>耗时</th><th>成本</th><th>占比</th></tr>
            </thead>
            <tbody>
              <tr v-for="m in data.models" :key="m.name">
                <td class="mono">{{ m.name }}</td>
                <td class="num">{{ m.calls.toLocaleString() }}</td>
                <td class="num">{{ (m.avgMs / 1000).toFixed(2) }}s</td>
                <td class="num">¥{{ m.cost.toLocaleString() }}</td>
                <td class="num">{{ m.share }}%</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <div v-if="data" class="card mt-16">
      <div class="card-head"><h3>实时动态</h3></div>
      <div class="card-body">
        <div v-for="(a, i) in data.activity" :key="i" class="list-row">
          <div class="grow">
            <b style="font-size: 12.5px">{{ a.actor }} · {{ a.action }}</b>
            <div class="tiny muted">{{ a.target }}</div>
          </div>
          <span class="badge">{{ a.status }}</span>
        </div>
        <div v-if="!data.activity.length" class="tiny faint">暂无动态</div>
      </div>
    </div>
  </div>
</template>
