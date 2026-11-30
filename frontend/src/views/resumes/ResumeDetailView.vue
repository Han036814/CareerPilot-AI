<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  DEFAULT_RESUME_PHOTO,
  getResumeApi,
  type ResumeDetail,
  type ResumeStructuredContent,
} from '@/api/resume'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const loadFailed = ref(false)
const detail = ref<ResumeDetail | null>(null)

const content = computed<ResumeStructuredContent | null>(() => detail.value?.content || null)
const basic = computed(() => content.value?.basic)
const photoUrl = computed(() => basic.value?.photo_url || DEFAULT_RESUME_PHOTO)
const isParsed = computed(() => {
  const s = detail.value?.parse_status
  return s === 'parsed' || s === 'ready' || s === 'analyzed'
})
const isParsing = computed(() => {
  const s = detail.value?.parse_status
  return s === 'parsing' || s === 'pending'
})

function statusBadge(s?: string | null) {
  if (s === 'parsed' || s === 'ready' || s === 'analyzed') return { cls: 'badge-green', text: '已解析' }
  if (s === 'failed') return { cls: 'badge-red', text: '解析失败' }
  if (s === 'parsing' || s === 'pending') return { cls: 'badge-blue', text: '解析中' }
  return { cls: 'badge', text: s || '草稿' }
}

function sourceLabel(s?: string | null) {
  if (s === 'upload') return '上传'
  if (s === 'manual') return '手动创建'
  return s || '—'
}

function formatDate(iso?: string | null) {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 16).replace('T', ' ')
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${m}-${day}`
}

function textOrEmpty(v?: string | null) {
  const s = (v || '').trim()
  return s || '未填写'
}

function rangeText(start?: string | null, end?: string | null) {
  const a = (start || '').trim()
  const b = (end || '').trim()
  if (!a && !b) return '未填写'
  return `${a || '未填写'} ~ ${b || '未填写'}`
}

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    const id = Number(route.params.id)
    if (!Number.isFinite(id) || id <= 0) throw new Error('invalid id')
    const { data } = await getResumeApi(id)
    detail.value = data.data
  } catch {
    detail.value = null
    loadFailed.value = true
    ElMessage.error('加载简历详情失败')
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="resume-detail-page" v-loading="loading">
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">RESUME DETAIL</span></div>
        <div class="row gap-8 wrap detail-title-row">
          <h1>{{ detail?.title || '简历详情' }}</h1>
          <span v-if="detail" class="badge">v{{ detail.current_version || 1 }}</span>
          <span v-if="detail" class="badge" :class="statusBadge(detail.parse_status).cls">
            {{ statusBadge(detail.parse_status).text }}
          </span>
        </div>
        <p v-if="detail" class="sub">
          更新于 {{ formatDate(detail.updated_at) }} · 来源 {{ sourceLabel(detail.source) }}
        </p>
      </div>
      <div class="page-actions">
        <button class="btn btn-outline" type="button" @click="router.push('/resumes')">返回</button>
        <button
          class="btn btn-outline"
          type="button"
          :disabled="!detail"
          @click="router.push(`/resumes/${route.params.id}/edit`)"
        >
          编辑
        </button>
        <button
          class="btn btn-outline"
          type="button"
          :disabled="!detail"
          @click="router.push({ path: '/analysis', query: { resumeId: String(route.params.id) } })"
        >
          分析
        </button>
        <button
          class="btn btn-primary"
          type="button"
          :disabled="!detail"
          @click="router.push(`/resumes/${route.params.id}/versions`)"
        >
          版本
        </button>
      </div>
    </div>

    <div v-if="!loading && loadFailed" class="empty">
      <h4>加载失败</h4>
      <button class="btn btn-primary btn-sm" type="button" @click="load">重试</button>
    </div>

    <template v-else-if="detail">
      <div v-if="isParsing" class="card detail-hint">
        <h3>正在解析</h3>
        <p class="muted">简历仍在解析中，结构化内容暂不可读。请稍后刷新，或先到编辑页查看已有字段。</p>
      </div>

      <div v-else-if="detail.parse_status === 'failed'" class="card detail-hint">
        <h3>解析失败</h3>
        <p class="detail-error">{{ detail.parse_error || '解析失败，未返回具体原因' }}</p>
      </div>

      <div v-else-if="isParsed && content" class="detail-stack">
        <div class="card">
          <div class="card-head"><h3>基本信息</h3></div>
          <div class="card-body basic-grid">
            <img class="basic-photo" :src="photoUrl" alt="证件照" />
            <div class="basic-fields">
              <div class="field-row"><span class="faint">姓名</span><b>{{ textOrEmpty(basic?.name) }}</b></div>
              <div class="field-row"><span class="faint">目标岗位</span><b>{{ textOrEmpty(basic?.target_position) }}</b></div>
              <div class="field-row"><span class="faint">城市</span><b>{{ textOrEmpty(basic?.city) }}</b></div>
              <div class="field-row"><span class="faint">电话</span><b>{{ textOrEmpty(basic?.phone) }}</b></div>
              <div class="field-row"><span class="faint">邮箱</span><b>{{ textOrEmpty(basic?.email) }}</b></div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h3>教育经历</h3></div>
          <div class="card-body">
            <div v-if="!content.education?.length" class="faint">暂无</div>
            <div v-for="(edu, i) in content.education" :key="'edu-' + i" class="entry">
              <div class="entry-title">
                <b>{{ textOrEmpty(edu.school) }}</b>
                <span class="tiny faint">{{ rangeText(edu.start_date, edu.end_date) }}</span>
              </div>
              <div class="tiny muted">{{ textOrEmpty(edu.degree) }} · {{ textOrEmpty(edu.major) }}</div>
              <p class="entry-desc">{{ textOrEmpty(edu.description) }}</p>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h3>工作经历</h3></div>
          <div class="card-body">
            <div v-if="!content.work_experience?.length" class="faint">暂无</div>
            <div v-for="(w, i) in content.work_experience" :key="'work-' + i" class="entry">
              <div class="entry-title">
                <b>{{ textOrEmpty(w.company) }}</b>
                <span class="tiny faint">{{ rangeText(w.start_date, w.end_date) }}</span>
              </div>
              <div class="tiny muted">{{ textOrEmpty(w.title) }}</div>
              <p class="entry-desc">{{ textOrEmpty(w.description) }}</p>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h3>项目经历</h3></div>
          <div class="card-body">
            <div v-if="!content.projects?.length" class="faint">暂无</div>
            <div v-for="(p, i) in content.projects" :key="'proj-' + i" class="entry">
              <div class="entry-title">
                <b>{{ textOrEmpty(p.name) }}</b>
                <span class="tiny faint">{{ rangeText(p.start_date, p.end_date) }}</span>
              </div>
              <div class="tiny muted">{{ textOrEmpty(p.role) }}</div>
              <p class="entry-desc">{{ textOrEmpty(p.description) }}</p>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h3>技能</h3></div>
          <div class="card-body">
            <div v-if="!content.skills?.length" class="faint">暂无</div>
            <div v-else class="row gap-8 wrap">
              <span v-for="(s, i) in content.skills" :key="'skill-' + i" class="chip">
                {{ textOrEmpty(s.name) }}<template v-if="s.level"> · {{ s.level }}</template>
              </span>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h3>证书</h3></div>
          <div class="card-body">
            <div v-if="!content.certificates?.length" class="faint">暂无</div>
            <div v-for="(c, i) in content.certificates" :key="'cert-' + i" class="entry">
              <div class="entry-title">
                <b>{{ textOrEmpty(c.name) }}</b>
                <span class="tiny faint">{{ textOrEmpty(c.date) }}</span>
              </div>
              <div class="tiny muted">{{ textOrEmpty(c.issuer) }}</div>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h3>自我评价</h3></div>
          <div class="card-body">
            <p class="entry-desc">{{ textOrEmpty(content.self_evaluation) }}</p>
          </div>
        </div>
      </div>

      <div v-else class="card detail-hint">
        <h3>暂无结构化内容</h3>
        <p class="muted">当前解析状态为「{{ detail.parse_status || '未知' }}」，请稍后重试或前往编辑页完善。</p>
      </div>
    </template>
  </div>
</template>

<style scoped>
.resume-detail-page {
  min-width: 0;
}
.detail-title-row {
  align-items: center;
}
.detail-stack {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.detail-hint {
  padding: 20px 22px;
}
.detail-hint h3 {
  margin-bottom: 8px;
}
.detail-error {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  color: #a82a23;
  font-size: 12.5px;
  line-height: 1.6;
}
.basic-grid {
  display: grid;
  grid-template-columns: 96px minmax(0, 1fr);
  gap: 18px;
  align-items: start;
}
.basic-photo {
  width: 96px;
  height: 120px;
  object-fit: cover;
  border-radius: 10px;
  border: 1px solid var(--line-2);
  background: var(--surface-2);
}
.basic-fields {
  display: grid;
  gap: 10px;
  min-width: 0;
}
.field-row {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr);
  gap: 10px;
  align-items: baseline;
  font-size: 13px;
}
.field-row b {
  font-weight: 550;
  word-break: break-word;
}
.entry + .entry {
  margin-top: 14px;
  padding-top: 14px;
  border-top: 1px dashed var(--line-2);
}
.entry-title {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.entry-desc {
  margin: 8px 0 0;
  font-size: 12.5px;
  line-height: 1.65;
  color: var(--ink-2);
  white-space: pre-wrap;
  word-break: break-word;
}

@media (max-width: 768px) {
  .basic-grid {
    grid-template-columns: 1fr;
  }
  .basic-photo {
    width: 80px;
    height: 100px;
  }
  .field-row {
    grid-template-columns: 64px minmax(0, 1fr);
  }
}
</style>
