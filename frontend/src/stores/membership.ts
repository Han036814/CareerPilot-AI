import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { membershipOverviewApi } from '@/api/membership'

export const useMembershipStore = defineStore('membership', () => {
  const quotaUsed = ref(0)
  const quotaTotal = ref(60)
  const planName = ref('免费版')
  const loaded = ref(false)
  const loading = ref(false)
  const error = ref<string | null>(null)

  let inflight: Promise<void> | null = null

  const quotaLeft = computed(() => Math.max(0, quotaTotal.value - quotaUsed.value))
  const quotaPct = computed(() => {
    if (!quotaTotal.value) return 0
    return Math.min(100, Math.round((quotaUsed.value / quotaTotal.value) * 100))
  })

  async function request() {
    loading.value = true
    error.value = null
    try {
      const { data } = await membershipOverviewApi()
      const usage = data.data.usage || {}
      quotaUsed.value = Number(usage.ai_used ?? usage.used ?? 0)
      quotaTotal.value = Number(usage.ai_total ?? usage.total ?? 60) || 60
      planName.value = data.data.plan_name || '免费版'
      loaded.value = true
    } catch (e) {
      error.value = e instanceof Error ? e.message : '额度加载失败'
    } finally {
      loading.value = false
    }
  }

  function ensure() {
    if (loaded.value) return Promise.resolve()
    if (inflight) return inflight
    inflight = request().finally(() => {
      inflight = null
    })
    return inflight
  }

  async function refresh() {
    if (inflight) await inflight
    inflight = request().finally(() => {
      inflight = null
    })
    return inflight
  }

  function reset() {
    quotaUsed.value = 0
    quotaTotal.value = 60
    planName.value = '免费版'
    loaded.value = false
    loading.value = false
    error.value = null
    inflight = null
  }

  return {
    quotaUsed,
    quotaTotal,
    planName,
    loaded,
    loading,
    error,
    quotaLeft,
    quotaPct,
    ensure,
    refresh,
    reset,
  }
})
