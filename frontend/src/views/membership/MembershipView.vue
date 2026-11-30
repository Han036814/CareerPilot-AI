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
const loadFailed = ref(false)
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

const currentPlan = computed(() => displayPlans.value.find((p) => p.current) || null)

const yearBadgeText = computed(() => {
  const pro = displayPlans.value.find((p) => p.code === 'pro') || displayPlans.value.find((p) => p.highlighted)
  if (!pro) return '演示开通'
  if (pro.price_month > 0 && pro.price_year > 0 && pro.price_year < pro.price_month * 12) {
    return `年付省 ¥${pro.price_month * 12 - pro.price_year}`
  }
  if (pro.price_month > 0 && pro.price_year > 0) return '月付 / 年付同价'
  return '演示开通'
})

function planIcon(code: string) {
  if (code === 'free') return '免费'
  if (code === 'pro') return '专业'
  return code
}

function displayPrice(p: MembershipPlan) {
  if (cycle.value === 'year') {
    if (p.price_year > 0) return String(p.price_year)
    return '—'
  }
  return String(p.price_month ?? 0)
}

function hasYearPrice(p: MembershipPlan) {
  return p.price_year > 0
}

function displayPeriod() {
  return cycle.value === 'year' ? '年' : '月'
}

function resumeLimitText(limit: number) {
  return limit < 0 ? '无限简历' : `${limit} 份简历上限`
}

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    const { data: resp } = await membershipOverviewApi()
    data.value = resp.data
    if (resp.data.cycle === 'year' || resp.data.cycle === 'month') {
      cycle.value = resp.data.cycle
    }
  } catch (err: unknown) {
    data.value = null
    loadFailed.value = true
    ElMessage.error(errDetail(err, '会员信息加载失败'))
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
      : cycle.value === 'year' && !hasYearPrice(p)
        ? `确认开通「${p.name}」？（暂无年付价，演示开通，无真实扣费）`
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
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '开通失败'))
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
  <div class="membership-page">
    <div v-if="loading && !loadFailed" class="tiny faint loading-row">加载中…</div>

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

    <div v-if="!loading && loadFailed && !data" class="empty membership-empty">
      <h4>加载失败，请重试</h4>
      <button class="btn btn-primary btn-sm" type="button" @click="load">重试</button>
    </div>

    <div v-if="data" class="banner banner-info banner-row">
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
        <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
      </svg>
      <div>{{ data.disclaimer }}</div>
    </div>

    <template v-if="data">
      <div class="welcome welcome-block">
        <div class="grow">
          <span class="eyebrow eyebrow-dim">CURRENT PLAN</span>
          <h1 class="welcome-title"><em>{{ data.plan_name }}</em> · {{ data.status }}</h1>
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
            <ScoreRing
              :value="Math.round((aiQuota.left / aiQuota.total) * 100)"
              :display="aiQuota.left"
              label="剩余次数"
              :caption="`剩余 ${aiQuota.left} 次`"
            />
          </div>
          <div class="col gap-8">
            <button class="btn btn-sm btn-ghost-white" type="button" :disabled="switching" @click="onManage">
              管理订阅
            </button>
            <button class="btn btn-sm btn-outline-white" type="button" @click="scrollToUsage">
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
        <span class="badge badge-green">{{ yearBadgeText }} · 演示开通</span>
      </div>

      <div class="plan-grid">
        <div
          v-for="p in displayPlans"
          :key="p.code"
          class="plan"
          :class="{ 'is-featured': p.highlighted || p.code.includes('pro'), 'is-current': p.current }"
        >
          <span v-if="p.highlighted || p.code.includes('pro')" class="plan-flag">最受欢迎</span>
          <div class="plan-name">
            <span class="badge" :class="p.code === 'pro' ? 'badge-violet' : ''">
              {{ planIcon(p.code) }}
            </span>
            {{ p.name }}
            <span v-if="p.current" class="badge badge-blue current-badge">当前套餐</span>
          </div>
          <p class="plan-desc">
            {{
              cycle === 'year'
                ? hasYearPrice(p)
                  ? `年付 ¥${p.price_year}`
                  : '暂无年付价'
                : p.period_label || p.price_label
            }}
          </p>
          <div class="plan-price">
            <span class="price-currency">¥</span>
            <b>{{ displayPrice(p) }}</b>
            <small v-if="cycle !== 'year' || hasYearPrice(p)">/ {{ displayPeriod() }}</small>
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

      <div ref="usagePanel" class="grid g-2 mt-24 usage-grid">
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
              <div v-for="u in usageEntries" :key="u.key" class="quota">
                <b>{{ u.value }}</b>
                <span>{{ u.label }}</span>
              </div>
            </div>
            <div class="mt-16">
              <div class="row-between tiny quota-head">
                <span class="muted">AI 调用额度</span>
                <b class="mono">{{ aiQuota.used }} / {{ aiQuota.total }} · {{ aiQuota.pct }}%</b>
              </div>
              <div class="bar" :class="aiQuota.pct > 80 ? 'bar-amber' : ''">
                <i v-bind:style='{ width: aiQuota.pct + "%" }' />
              </div>
              <div class="tiny faint mt-8">升级套餐可立即提高额度上限；演示环境不产生真实扣费。</div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3>
              {{
                currentPlan
                  ? `当前套餐包含的权益（${currentPlan.name}）`
                  : '当前套餐包含的权益'
              }}
            </h3>
            <span v-if="currentPlan" class="badge badge-violet">
              {{ currentPlan.code === 'pro' ? 'VIP' : currentPlan.code === 'free' ? '免费' : currentPlan.name }}
            </span>
          </div>
          <div class="card-body benefit-body">
            <template v-if="currentPlan?.features?.length">
              <div v-for="(t, i) in currentPlan.features" :key="i" class="row gap-10">
                <span class="list-icon blue benefit-icon">✓</span>
                <span class="benefit-text">{{ t }}</span>
              </div>
            </template>
            <div v-else class="faint">暂无权益说明</div>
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

<style scoped>
.membership-page {
  min-width: 0;
}
.loading-row {
  margin-bottom: 12px;
}
.banner-row {
  margin-bottom: 14px;
}
.welcome-block {
  margin-bottom: 18px;
}
.eyebrow-dim {
  color: rgba(255, 255, 255, 0.55);
}
.welcome-title {
  margin-top: 8px;
}
.btn-ghost-white {
  background: #fff;
  color: var(--blue-ink);
  border: 0;
}
.btn-outline-white {
  background: rgba(255, 255, 255, 0.12);
  color: #fff;
  border: 1px solid rgba(255, 255, 255, 0.22);
}
.current-badge {
  margin-left: auto;
}
.price-currency {
  font-size: 15px;
  align-self: flex-start;
  margin-top: 6px;
}
.usage-grid {
  align-items: start;
}
.quota-head {
  margin-bottom: 6px;
}
.benefit-body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.benefit-icon {
  width: 30px;
  height: 30px;
}
.benefit-text {
  font-size: 12.5px;
}
.membership-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 36px 16px;
}

@media (max-width: 768px) {
  .usage-grid {
    display: flex;
    flex-direction: column;
  }
  .welcome-side {
    flex-wrap: wrap;
  }
}
</style>
