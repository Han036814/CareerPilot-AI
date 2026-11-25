<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import ScoreRing from '@/components/ui/ScoreRing.vue'
import {
  membershipOverviewApi,
  membershipSubscribeApi,
  type MembershipOverview,
  type MembershipPlan,
} from '@/api/membership'

const loading = ref(false)
const switching = ref(false)
const data = ref<MembershipOverview | null>(null)
const cycle = ref<'month' | 'year'>('month')
const usagePanel = ref<HTMLElement | null>(null)

const usageLabels: Record<string, string> = {
  resumes: '简历',
  jobs: '岗位',
  matches: '匹配报告',
  applications: '投递',
  interviews: '模拟面试',
  skills: '技能',
  learning_paths: '学习路线',
  study_minutes: '学习分钟',
}

const usageEntries = computed(() => {
  if (!data.value) return []
  return Object.entries(data.value.usage)
    .filter(([k]) => usageLabels[k])
    .map(([k, v]) => ({
      key: k,
      label: usageLabels[k] || k,
      value: v,
    }))
})

const aiQuota = computed(() => {
  const u = data.value?.usage || {}
  const used = Number(u.ai_used ?? u.used ?? 0)
  const total = Number(u.ai_total ?? u.total ?? 60) || 60
  return {
    used,
    total,
    left: Math.max(0, total - used),
    pct: Math.min(100, Math.round((used / total) * 100)),
  }
})

const displayPlans = computed(() => data.value?.plans || [])

function planIcon(code: string) {
  if (code === 'free') return 'free'
  return 'pro'
}

function displayPrice(p: MembershipPlan) {
  if (cycle.value === 'year') {
    if (p.price_year > 0) return String(p.price_year)
    if (p.price_month > 0) return String(p.price_month * 10)
    return '0'
  }
  return String(p.price_month ?? 0)
}

function displayPeriod() {
  return cycle.value === 'year' ? '年' : '月'
}

function resumeLimitText(limit: number) {
  return limit < 0 ? '无限简历' : `${limit} 份简历上限`
}

async function load() {
  loading.value = true
  try {
    const { data: resp } = await membershipOverviewApi()
    data.value = resp.data
    if (resp.data.cycle === 'year' || resp.data.cycle === 'month') {
      cycle.value = resp.data.cycle
    }
  } finally {
    loading.value = false
  }
}

async function onChoose(p: MembershipPlan) {
  if (p.current && (data.value?.cycle || 'month') === cycle.value) {
    await onManage()
    return
  }
  const price = displayPrice(p)
  const period = displayPeriod()
  const tip =
    p.code === 'free'
      ? `确认降级到「${p.name}」？演示环境立即生效，无真实扣费。`
      : `确认开通「${p.name}」？按${period} ¥${price}（演示开通，无真实扣费）。`

  try {
    await ElMessageBox.confirm(tip, p.current ? '切换计费周期' : '开通套餐', {
      confirmButtonText: p.code === 'free' ? '确认降级' : '确认开通',
      cancelButtonText: '取消',
      type: 'info',
    })
  } catch {
    return
  }

  switching.value = true
  try {
    const { data: resp } = await membershipSubscribeApi(p.code, cycle.value)
    data.value = resp.data
    ElMessage.success(resp.message || `已切换为 ${p.name}`)
    window.dispatchEvent(new CustomEvent('membership-updated'))
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '开通失败')
  } finally {
    switching.value = false
  }
}

async function onManage() {
  if (!data.value) return
  const others = displayPlans.value.filter((p) => !p.current)
  const lines = [
    `当前套餐：${data.value.plan_name}`,
    `状态：${data.value.status} · 计费：${data.value.cycle === 'year' ? '年付' : '月付'}`,
    data.value.expires_at ? `到期：${data.value.expires_at.slice(0, 10)}` : '有效期：长期',
    '',
    others.length ? `可切换：${others.map((p) => p.name).join(' / ')}` : '暂无其他可切换套餐',
  ].join('\n')

  try {
    await ElMessageBox.confirm(lines, '管理订阅', {
      confirmButtonText: others[0] ? `开通 ${others[0].name}` : '知道了',
      cancelButtonText: '关闭',
      distinguishCancelAndClose: true,
      type: 'info',
    })
    if (others[0]) await onChoose(others[0])
  } catch (action) {
    if (action === 'cancel') return
  }
}

async function scrollToUsage() {
  await nextTick()
  usagePanel.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

onMounted(load)
</script>

<template>
  <div>
    <div v-if="loading" class="tiny faint" style="margin-bottom: 12px">加载中…</div>

    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">MEMBERSHIP</span></div>
        <h1>会员中心</h1>
        <p class="sub">按求职强度选择套餐。可演示开通 / 切换套餐，立即更新额度与权益，不产生真实扣费。</p>
      </div>
      <div class="page-actions">
        <span class="demo-note">演示开通 · 无真实支付</span>
      </div>
    </div>

    <div v-if="data" class="banner banner-info" style="margin-bottom: 14px">
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
        <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
      </svg>
      <div>{{ data.disclaimer }}</div>
    </div>

    <template v-if="data">
      <div class="welcome" style="margin-bottom: 18px">
        <div class="grow">
          <span class="eyebrow" style="color: rgba(255, 255, 255, 0.55)">CURRENT PLAN</span>
          <h1 style="margin-top: 8px"><em>{{ data.plan_name }}</em> · {{ data.status }}</h1>
          <p>
            AI 额度 {{ aiQuota.used }} / {{ aiQuota.total }}（剩余 {{ aiQuota.left }} 次）
            <template v-if="data.expires_at"> · 到期 {{ data.expires_at.slice(0, 10) }}</template>
            <template v-else> · 长期有效</template>
          </p>
          <div class="welcome-meta">
            <span class="chip">简历 {{ data.usage.resumes ?? 0 }}</span>
            <span class="chip">匹配 {{ data.usage.matches ?? 0 }}</span>
            <span class="chip">面试 {{ data.usage.interviews ?? 0 }}</span>
            <span class="chip">投递 {{ data.usage.applications ?? 0 }}</span>
          </div>
        </div>
        <div class="welcome-side">
          <div class="welcome-ring">
            <ScoreRing :value="Math.round((aiQuota.left / aiQuota.total) * 100)" label="剩余" />
          </div>
          <div class="col gap-8">
            <button class="btn btn-sm" style="background: #fff; color: var(--blue-ink); border: 0" type="button" :disabled="switching" @click="onManage">
              管理订阅
            </button>
            <button
              class="btn btn-sm"
              style="background: rgba(255, 255, 255, 0.12); color: #fff; border: 1px solid rgba(255, 255, 255, 0.22)"
              type="button"
              @click="scrollToUsage"
            >
              用量明细
            </button>
          </div>
        </div>
      </div>

      <div class="plan-toggle">
        <div class="segmented">
          <button type="button" :class="{ 'is-active': cycle === 'month' }" @click="cycle = 'month'">按月付费</button>
          <button type="button" :class="{ 'is-active': cycle === 'year' }" @click="cycle = 'year'">按年付费</button>
        </div>
        <span class="badge badge-green">年付更优惠 · 演示开通</span>
      </div>

      <div class="plan-grid">
        <div
          v-for="p in displayPlans"
          :key="p.code"
          class="plan"
          :class="{ 'is-featured': p.highlighted || p.code.includes('pro'), 'is-current': p.current }"
        >
          <span v-if="p.highlighted || p.code.includes('pro')" class="plan-flag">Most Popular</span>
          <div class="plan-name">
            <span class="badge" :class="planIcon(p.code) === 'pro' ? 'badge-violet' : ''">
              {{ planIcon(p.code) }}
            </span>
            {{ p.name }}
            <span v-if="p.current" class="badge badge-blue" style="margin-left: auto">当前套餐</span>
          </div>
          <p class="plan-desc">{{ cycle === 'year' && p.price_year ? `年付 ¥${p.price_year}` : p.period_label || p.price_label }}</p>
          <div class="plan-price">
            <span style="font-size: 15px; align-self: flex-start; margin-top: 6px">¥</span>
            <b>{{ displayPrice(p) }}</b>
            <small>/ {{ displayPeriod() }}</small>
          </div>
          <div class="tiny faint">{{ p.quota }} 次额度 · {{ resumeLimitText(p.resume_limit) }}</div>
          <ul class="plan-feats">
            <li v-for="(f, i) in p.features" :key="i">
              <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7">
                <circle cx="12" cy="12" r="9" /><path d="M8 12l3 3 5-6" />
              </svg>
              {{ f }}
            </li>
          </ul>
          <button
            class="btn btn-block"
            :class="p.current ? 'btn-outline' : p.highlighted || p.code.includes('pro') ? 'btn-primary' : 'btn-outline'"
            type="button"
            :disabled="switching"
            @click="onChoose(p)"
          >
            {{
              p.current
                ? data.cycle === cycle
                  ? '管理当前套餐'
                  : `切换为按${displayPeriod()}付费`
                : p.code === 'free'
                  ? '切换到免费版'
                  : '开通此套餐'
            }}
          </button>
        </div>
      </div>

      <div ref="usagePanel" class="grid g-2 mt-24" style="align-items: start">
        <div class="card">
          <div class="card-head">
            <div>
              <h3>本账号真实用量</h3>
              <div class="tiny faint">业务计数来自 MySQL · AI 额度按套餐配额</div>
            </div>
            <span class="badge badge-blue">AI {{ aiQuota.used }}/{{ aiQuota.total }}</span>
          </div>
          <div class="card-body">
            <div class="quota-grid">
              <div v-for="u in usageEntries.slice(0, 6)" :key="u.key" class="quota">
                <b>{{ u.value }}</b>
                <span>{{ u.label }}</span>
                <div class="bar bar-sm"><i :style="{ width: Math.min(100, Number(u.value) * 8) + '%' }" /></div>
              </div>
            </div>
            <div class="mt-16">
              <div class="row-between tiny" style="margin-bottom: 6px">
                <span class="muted">AI 调用额度</span>
                <b class="mono">{{ aiQuota.used }} / {{ aiQuota.total }} · {{ aiQuota.pct }}%</b>
              </div>
              <div class="bar" :class="aiQuota.pct > 80 ? 'bar-amber' : ''">
                <i :style="{ width: aiQuota.pct + '%' }" />
              </div>
              <div class="tiny faint mt-8">升级套餐可立即提高额度上限；演示环境不产生真实扣费。</div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3>会员权益说明</h3>
            <span class="badge badge-violet">VIP</span>
          </div>
          <div class="card-body" style="display: flex; flex-direction: column; gap: 12px">
            <div
              v-for="(t, i) in ['全部 AI 能力（规则 / 可配置 LLM）', '简历版本管理与对比', '岗位匹配与差距报告', '模拟面试 + 报告', '求职数据高级分析']"
              :key="i"
              class="row gap-10"
            >
              <span class="list-icon blue" style="width: 30px; height: 30px">✓</span>
              <span style="font-size: 12.5px">{{ t }}</span>
            </div>
            <div class="banner banner-ok mt-4">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                <circle cx="12" cy="12" r="9" /><path d="M8 12l3 3 5-6" />
              </svg>
              <div>点击「开通此套餐」即可演示切换；侧栏额度与当前方案会同步更新。</div>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
