<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { evaluateInterviewApi, interviewReportApi, type InterviewReport } from '@/api/interview'

type Deduction = { index?: number; category?: string; reason: string; points: number }

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const report = ref<InterviewReport | null>(null)

const evaluation = computed(() => {
  const raw = report.value?.interview?.evaluation
  return raw && typeof raw === 'object' ? (raw as Record<string, unknown>) : null
})

const items = computed(() => {
  const list = evaluation.value?.items
  return Array.isArray(list) ? (list as Array<Record<string, unknown>>) : []
})

const flatDeductions = computed<Deduction[]>(() => {
  const list = evaluation.value?.deductions
  if (Array.isArray(list) && list.length) {
    return list
      .filter((d): d is Record<string, unknown> => !!d && typeof d === 'object')
      .map((d) => ({
        index: Number(d.index || 0),
        category: String(d.category || ''),
        reason: String(d.reason || ''),
        points: Number(d.points || 0),
      }))
      .filter((d) => d.reason)
  }
  const fromItems: Deduction[] = []
  for (const it of items.value) {
    const deds = it.deductions
    if (!Array.isArray(deds)) continue
    for (const d of deds) {
      if (!d || typeof d !== 'object') continue
      const row = d as Record<string, unknown>
      const reason = String(row.reason || '')
      if (!reason) continue
      fromItems.push({
        index: Number(it.index || 0),
        category: String(it.category || ''),
        reason,
        points: Number(row.points || 0),
      })
    }
  }
  return fromItems
})

function itemDeductions(it: Record<string, unknown>): Deduction[] {
  const deds = it.deductions
  if (!Array.isArray(deds)) return []
  return deds
    .filter((d): d is Record<string, unknown> => !!d && typeof d === 'object')
    .map((d) => ({
      reason: String(d.reason || ''),
      points: Number(d.points || 0),
    }))
    .filter((d) => d.reason)
}

async function load() {
  loading.value = true
  try {
    const { data } = await interviewReportApi(Number(route.params.id))
    report.value = data.data
  } finally {
    loading.value = false
  }
}

async function tryEvaluate() {
  try {
    await evaluateInterviewApi(Number(route.params.id))
    ElMessage.success('评价已更新（含扣分原因）')
    await load()
  } catch (err: unknown) {
    const msg =
      (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
      '评价失败'
    ElMessage.error(typeof msg === 'string' ? msg : '评价失败')
  }
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>面试报告</h1>
        <p v-if="report">{{ report.interview.title }} · {{ report.interview.job_title }}</p>
      </div>
      <div style="display: flex; gap: 8px">
        <el-button @click="router.push(`/interview/${route.params.id}`)">返回答题</el-button>
        <el-button type="primary" class="cp-btn-primary" @click="tryEvaluate">重新评价</el-button>
      </div>
    </div>

    <el-alert
      v-if="report"
      :title="report.evaluation_message || '当前为规则评价结果'"
      type="info"
      :closable="false"
      show-icon
      style="margin-bottom: 14px"
    />

    <div v-if="report" class="grid-2" style="margin-bottom: 14px">
      <div class="cp-card section-card">
        <h3>概览</h3>
        <p>已完成 {{ report.completed_questions }} · 未完成 {{ report.unanswered_questions }}</p>
        <p>评价状态：{{ report.evaluation_status }}</p>
        <template v-if="evaluation">
          <p style="font-size: 28px; font-weight: 700; margin: 10px 0 4px">
            {{ evaluation.overall_score }}
            <span style="font-size: 14px; font-weight: 500; opacity: 0.7">
              / 100 · {{ evaluation.level }}
            </span>
          </p>
          <p class="faint">{{ evaluation.summary }}</p>
          <p class="faint" style="margin-top: 6px">
            {{ evaluation.provider }} · {{ evaluation.model }} · {{ evaluation.source }}
          </p>
        </template>
        <h4 style="margin-top: 14px">建议</h4>
        <ul class="muted">
          <li v-for="(s, i) in report.suggestions" :key="i">{{ s }}</li>
        </ul>
      </div>

      <div class="cp-card section-card">
        <h3>扣分原因汇总</h3>
        <div v-if="flatDeductions.length">
          <div v-for="(d, i) in flatDeductions" :key="i" class="ded-row">
            <span class="ded-pts">-{{ d.points }}</span>
            <div>
              <b v-if="d.index">Q{{ d.index }}</b>
              <span v-if="d.category" class="faint"> · {{ d.category }}</span>
              <p>{{ d.reason }}</p>
            </div>
          </div>
        </div>
        <p v-else class="faint">暂无扣分项，或尚未生成评价。可点击「重新评价」。</p>
      </div>
    </div>

    <div v-if="report" class="cp-card section-card" style="margin-bottom: 14px">
      <h3>分题评分</h3>
      <div v-if="items.length">
        <div v-for="it in items" :key="String(it.index)" class="item-block">
          <b>Q{{ it.index }} · {{ it.category }} · {{ it.score }} 分</b>
          <p class="faint">{{ it.comment }}</p>
          <ul v-if="itemDeductions(it).length" class="ded-list">
            <li v-for="(d, di) in itemDeductions(it)" :key="di">
              <span class="ded-pts inline">-{{ d.points }}</span>
              {{ d.reason }}
            </li>
          </ul>
        </div>
      </div>
      <p v-else class="faint">暂无分题评分，可点击「重新评价」。</p>
    </div>

    <div v-if="report" class="cp-card section-card">
      <h3>题目与回答</h3>
      <div v-for="q in report.interview.questions" :key="q.id" style="margin-bottom: 14px">
        <b>Q{{ q.sort_order }} · {{ q.question_type }}</b>
        <p>{{ q.content }}</p>
        <pre class="ans">{{ q.answer_text || '（未作答）' }}</pre>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ans {
  white-space: pre-wrap;
  background: var(--bg);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 10px;
  font-size: 12.5px;
}
.ded-row {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
}
.ded-row:last-child { border-bottom: none; }
.ded-pts {
  flex-shrink: 0;
  min-width: 42px;
  text-align: center;
  font-weight: 700;
  color: #b91c1c;
  background: rgba(185, 28, 28, 0.08);
  border-radius: 6px;
  padding: 2px 6px;
  font-size: 12.5px;
}
.ded-pts.inline {
  display: inline-block;
  margin-right: 6px;
}
.item-block { margin-bottom: 14px; }
.ded-list {
  margin: 6px 0 0;
  padding-left: 18px;
  font-size: 13px;
}
</style>
