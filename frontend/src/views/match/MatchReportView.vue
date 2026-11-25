<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getMatchApi, type MatchDetail } from '@/api/matching'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const detail = ref<MatchDetail | null>(null)

const gap = computed(() => detail.value?.report.skill_gap)

const dims = computed(() =>
  (detail.value?.report.dimensions || []).map((d) => ({
    key: d.label,
    value: Math.round((d.score / Math.max(d.max_score, 1)) * 100),
    note: d.summary,
    raw: d,
  })),
)

function jobLogo(name?: string) {
  return (name || '?').trim().charAt(0).toUpperCase()
}

function dimBarColor(v: number) {
  if (v >= 80) return 'var(--blue)'
  if (v >= 60) return 'var(--amber)'
  return 'var(--red)'
}

async function load() {
  loading.value = true
  try {
    const { data } = await getMatchApi(Number(route.params.id))
    detail.value = data.data
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <div v-if="loading" class="tiny faint" style="margin-bottom: 12px">加载中…</div>

    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">MATCH REPORT</span></div>
        <h1>匹配报告</h1>
        <p class="sub" v-if="detail">
          {{ detail.resume_title }} × {{ detail.job_title }}（{{ detail.company_name }}）· 规则算法
          {{ detail.algorithm_version }}
        </p>
        <p class="sub" v-else>查看规则匹配详细结论与技能差距。</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-outline" type="button" @click="router.push('/match/history')">历史</button>
        <button class="btn btn-outline" type="button" @click="router.push('/match')">重新匹配</button>
        <button
          v-if="detail"
          class="btn btn-primary"
          type="button"
          @click="
            router.push({
              path: '/optimize',
              query: { resumeId: detail.resume_id, jobId: detail.job_id, matchId: detail.id },
            })
          "
        >
          按建议优化简历
        </button>
      </div>
    </div>

    <div v-if="detail" class="banner banner-warn" style="margin-bottom: 14px">
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
        <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
      </svg>
      <div>{{ detail.report.disclaimer }}</div>
    </div>

    <div v-if="!detail && !loading" class="card card-pad">
      <div class="empty">匹配记录不存在或无权访问</div>
    </div>

    <template v-if="detail">
      <div class="grid g-3-1" style="align-items: start">
        <div class="col gap-16" style="min-width: 0">
          <div class="card">
            <div class="card-head">
              <div class="row gap-10">
                <div class="job-logo lg">{{ jobLogo(detail.company_name) }}</div>
                <div>
                  <h3>{{ detail.job_title }}</h3>
                  <div class="tiny faint">{{ detail.company_name }} · {{ detail.resume_title }}</div>
                </div>
              </div>
              <span class="badge badge-green">{{ detail.match_level }}</span>
            </div>
            <div class="card-body">
              <div class="row gap-20" style="align-items: center; flex-wrap: wrap">
                <div class="big-score" style="color: var(--blue)">
                  {{ detail.total_score }}<small>/ 100</small>
                </div>
                <div class="grow" style="min-width: 200px">
                  <div class="row gap-8" style="margin-bottom: 4px">
                    <span class="badge badge-blue">{{ detail.match_level }}</span>
                    <span class="badge">{{ detail.algorithm_version }}</span>
                  </div>
                  <div class="match-verdict" style="margin-top: 8px">
                    <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                      <path d="M12 3l2 5 5 .5-4 3.5 1.5 5L12 14.5 7.5 17l1.5-5-4-3.5 5-.5z" />
                    </svg>
                    <div>
                      综合匹配度 {{ detail.total_score }} 分。创建于
                      {{ new Date(detail.created_at).toLocaleString() }}。
                    </div>
                  </div>
                </div>
              </div>

              <div class="radar-wrap mt-24">
                <div>
                  <div class="eyebrow" style="margin-bottom: 10px">维度得分</div>
                  <div v-for="d in dims" :key="d.key" style="margin-bottom: 12px">
                    <div class="dim-head row-between tiny" style="margin-bottom: 4px">
                      <span class="muted">{{ d.key }}</span>
                      <b class="mono">{{ d.value }}</b>
                    </div>
                    <div class="bar bar-sm">
                      <i :style="{ width: d.value + '%', background: dimBarColor(d.value) }" />
                    </div>
                    <div class="tiny faint" style="margin-top: 3px">{{ d.note }}</div>
                  </div>
                </div>
                <div class="dim-list">
                  <div class="eyebrow" style="margin-bottom: 8px">权重快照</div>
                  <div v-for="(w, k) in detail.weights" :key="k" class="dim-row">
                    <div class="dim-head">
                      <span class="muted">{{ k }}</span>
                      <b>{{ (w * 100).toFixed(0) }}%</b>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div class="grid g-2" style="align-items: start">
            <div class="card">
              <div class="card-head">
                <h3>已匹配技能</h3>
                <span class="badge badge-green">{{ detail.report.matched_skills.length }}</span>
              </div>
              <div class="card-body">
                <div class="skill-col">
                  <span v-for="s in detail.report.matched_skills" :key="s" class="chip chip-ok">{{ s }}</span>
                  <span v-if="!detail.report.matched_skills.length" class="faint">无</span>
                </div>
              </div>
            </div>
            <div class="card">
              <div class="card-head">
                <h3>缺失技能</h3>
                <span class="badge badge-amber">{{ detail.report.missing_skills.length }}</span>
              </div>
              <div class="card-body">
                <div class="skill-col">
                  <span v-for="s in detail.report.missing_skills" :key="s" class="chip chip-miss">{{ s }}</span>
                  <span v-if="!detail.report.missing_skills.length" class="faint">无</span>
                </div>
                <div class="tiny faint mt-12">
                  可通过
                  <a class="link" href="javascript:;" @click="router.push({ path: '/skills/gap', query: { jobId: detail.job_id, resumeId: detail.resume_id, matchId: detail.id } })">学习路线 / 技能差距</a>
                  补齐，不建议直接写入简历。
                </div>
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-head">
              <h3>岗位优势与差距</h3>
              <span class="badge">对比结论</span>
            </div>
            <div class="card-body">
              <div class="grid g-2">
                <div>
                  <div class="eyebrow" style="margin-bottom: 8px; color: #0a7a55">你的优势</div>
                  <div
                    v-for="(s, i) in detail.report.advantages"
                    :key="'a' + i"
                    class="row gap-8"
                    style="align-items: flex-start; padding: 6px 0"
                  >
                    <span style="color: var(--green); line-height: 1.4">✓</span>
                    <span class="tiny" style="line-height: 1.65">{{ s }}</span>
                  </div>
                  <div v-if="!detail.report.advantages.length" class="faint tiny">暂无</div>
                </div>
                <div>
                  <div class="eyebrow" style="margin-bottom: 8px; color: #8a5b00">岗位差距</div>
                  <div
                    v-for="(s, i) in detail.report.disadvantages"
                    :key="'d' + i"
                    class="row gap-8"
                    style="align-items: flex-start; padding: 6px 0"
                  >
                    <span style="color: var(--amber); line-height: 1.4">!</span>
                    <span class="tiny" style="line-height: 1.65">{{ s }}</span>
                  </div>
                  <div v-if="!detail.report.disadvantages.length" class="faint tiny">暂无</div>
                </div>
              </div>
            </div>
          </div>

          <div v-if="gap" class="card">
            <div class="card-head">
              <h3>技能差距分析</h3>
              <span class="badge">覆盖率 {{ gap.coverage_rate }}%</span>
            </div>
            <div class="card-body">
              <p class="tiny faint">{{ gap.disclaimer }}</p>
              <p class="tiny" style="margin: 8px 0 12px">
                岗位要求 {{ gap.required_total }} 项 · 已体现 {{ gap.evidenced_count }} · 未体现
                {{ gap.missing_count }}
              </p>
              <div class="row gap-8 wrap">
                <span v-for="s in gap.possessed" :key="s.skill" class="chip chip-ok">{{ s.skill }}</span>
                <span v-for="s in gap.missing_required" :key="'m' + s.skill" class="chip chip-miss">{{ s.skill }}</span>
              </div>
              <div class="mt-16">
                <div class="eyebrow" style="margin-bottom: 6px">学习建议（规则生成）</div>
                <ul style="padding-left: 16px; margin: 0; font-size: 12.5px; line-height: 1.8; color: var(--ink-2)">
                  <li v-for="(s, i) in gap.learning_suggestions" :key="i">{{ s }}</li>
                </ul>
              </div>
            </div>
          </div>
        </div>

        <div class="col gap-16">
          <div class="card">
            <div class="card-head">
              <h3>改进建议</h3>
              <span class="badge badge-blue">{{ detail.report.suggestions.length }} 条</span>
            </div>
            <div class="card-body" style="display: flex; flex-direction: column; gap: 12px">
              <div
                v-for="(s, i) in detail.report.suggestions"
                :key="i"
                class="row gap-9"
                style="align-items: flex-start"
              >
                <span class="badge badge-blue" style="height: 19px; min-width: 22px; justify-content: center">{{ i + 1 }}</span>
                <span class="tiny" style="line-height: 1.65; color: var(--ink-2)">{{ s }}</span>
              </div>
            </div>
            <div class="card-foot" style="display: flex; flex-direction: column; gap: 10px">
              <div class="row-between" style="gap: 6px; flex-wrap: wrap">
                <span class="demo-note">规则算法 · 非真实 AI</span>
              </div>
              <button
                class="btn btn-primary btn-block"
                type="button"
                @click="
                  router.push({
                    path: '/optimize',
                    query: { resumeId: detail.resume_id, jobId: detail.job_id, matchId: detail.id },
                  })
                "
              >
                按建议优化简历
              </button>
              <button
                class="btn btn-outline btn-block"
                type="button"
                @click="
                  router.push({
                    path: '/applications',
                    query: { jobId: detail.job_id, resumeId: detail.resume_id, create: '1' },
                  })
                "
              >
                创建投递
              </button>
              <button
                class="btn btn-outline btn-block"
                type="button"
                @click="
                  router.push({
                    path: '/skills/gap',
                    query: { jobId: detail.job_id, resumeId: detail.resume_id, matchId: detail.id },
                  })
                "
              >
                技能发展
              </button>
            </div>
          </div>

          <div class="card">
            <div class="card-head"><h3>维度明细</h3></div>
            <div class="card-body">
              <div class="def-list">
                <div v-for="d in detail.report.dimensions" :key="d.key" class="def-row">
                  <dt>{{ d.label }}</dt>
                  <dd>
                    <b class="mono">{{ d.score }}/{{ d.max_score }}</b>
                    <span class="tiny faint"> · {{ d.status }}</span>
                  </dd>
                </div>
              </div>
              <button
                class="btn btn-outline btn-block btn-sm mt-16"
                type="button"
                @click="router.push(`/jobs/${detail.job_id}`)"
              >
                查看岗位详情
              </button>
            </div>
          </div>

          <div class="banner banner-info">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
              <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
            </svg>
            <div>匹配分与维度条均为规则引擎输出，不代表真实大模型评估结果。</div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
