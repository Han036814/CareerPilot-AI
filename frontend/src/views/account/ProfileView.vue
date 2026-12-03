<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { listResumesApi } from '@/api/resume'
import { listApplicationsApi } from '@/api/application'
import { membershipOverviewApi } from '@/api/membership'
import { listSkillsApi, type SkillItem } from '@/api/skill'

defineOptions({ name: 'ProfileView' })

const auth = useAuthStore()
const router = useRouter()
const saving = ref(false)
const pwdSaving = ref(false)
const activeNav = ref('sec-profile')
const resumeCount = ref<number | null>(null)
const appCount = ref<number | null>(null)
const planName = ref('')
const planCode = ref('')
const skills = ref<SkillItem[]>([])

const PROFILE_FIELDS: [string, string][] = [
  ['nickname', '昵称'],
  ['real_name', '姓名'],
  ['phone', '手机号'],
  ['gender', '性别'],
  ['city', '所在城市'],
  ['education', '学历'],
  ['years_of_experience', '工作年限'],
  ['target_position', '目标岗位'],
  ['target_city', '期望城市'],
  ['expected_salary', '期望薪资'],
  ['bio', '个人简介'],
]

const fieldLabel: Record<string, string> = Object.fromEntries(PROFILE_FIELDS)

const form = reactive({
  nickname: '',
  real_name: '',
  phone: '',
  gender: '',
  city: '',
  education: '',
  years_of_experience: undefined as number | undefined,
  target_position: '',
  target_city: '',
  expected_salary: '',
  bio: '',
})

const pwdForm = reactive({
  old_password: '',
  new_password: '',
  confirm: '',
})

const NOTIFY_KEY = 'careerpilot_notify_prefs'
const notify = reactive({
  interview: true,
  followup: true,
  ai_done: true,
  job_rec: false,
  product: false,
})

function isFieldFilled(val: unknown): boolean {
  if (typeof val === 'number') return !Number.isNaN(val)
  if (val == null) return false
  return String(val).trim() !== ''
}

const filledCount = computed(() => {
  let n = 0
  for (const [key] of PROFILE_FIELDS) {
    if (isFieldFilled((form as Record<string, unknown>)[key])) n += 1
  }
  return n
})

const missingLabels = computed(() => {
  const labels: string[] = []
  for (const [key, label] of PROFILE_FIELDS) {
    if (!isFieldFilled((form as Record<string, unknown>)[key])) labels.push(label)
  }
  return labels
})

const completenessPct = computed(() => Math.round((filledCount.value / 11) * 100))

const confirmedCount = computed(() => skills.value.filter((s) => s.status === 'confirmed').length)

const visibleSkills = computed(() => skills.value.slice(0, 8))
const skillsOverflow = computed(() => Math.max(0, skills.value.length - 8))

function loadNotifyPrefs() {
  try {
    const raw = localStorage.getItem(NOTIFY_KEY)
    if (!raw) return
    Object.assign(notify, JSON.parse(raw))
  } catch {
    // ignore
  }
}

function saveNotifyPrefs() {
  localStorage.setItem(NOTIFY_KEY, JSON.stringify({ ...notify }))
}

function syncForm() {
  const u = auth.user
  if (!u) return
  form.nickname = u.nickname || ''
  form.real_name = u.profile?.real_name || ''
  form.phone = u.profile?.phone || ''
  form.gender = u.profile?.gender || ''
  form.city = u.profile?.city || ''
  form.education = u.profile?.education || ''
  form.years_of_experience = u.profile?.years_of_experience ?? undefined
  form.target_position = u.profile?.target_position || ''
  form.target_city = u.profile?.target_city || ''
  form.expected_salary = u.profile?.expected_salary || ''
  form.bio = u.profile?.bio || ''
}

function scrollTo(id: string) {
  activeNav.value = id
  const t = document.getElementById(id)
  if (t) t.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function extractError(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { loc?: unknown[]; msg?: string }
    const loc = first?.loc
    const last = Array.isArray(loc) ? loc[loc.length - 1] : undefined
    if (typeof last === 'string' && fieldLabel[last]) {
      return `${fieldLabel[last]}填写有误`
    }
  }
  return fallback
}

async function saveProfile() {
  if (!form.nickname || form.nickname.trim().length < 2) {
    ElMessage.warning('昵称至少 2 个字符')
    return
  }
  saving.value = true
  try {
    const payload: Record<string, unknown> = { ...form }
    if (
      payload.years_of_experience === '' ||
      payload.years_of_experience == null ||
      Number.isNaN(Number(payload.years_of_experience))
    ) {
      delete payload.years_of_experience
    }
    await auth.updateProfile(payload)
    ElMessage.success('资料已保存')
  } catch (err: unknown) {
    ElMessage.error(extractError(err, '保存失败'))
  } finally {
    saving.value = false
  }
}

async function savePassword() {
  if (!pwdForm.old_password || !pwdForm.new_password) {
    ElMessage.warning('请填写密码')
    return
  }
  if (pwdForm.new_password.length < 8) {
    ElMessage.warning('新密码至少 8 位')
    return
  }
  if (!/[a-zA-Z]/.test(pwdForm.new_password) || !/\d/.test(pwdForm.new_password)) {
    ElMessage.warning('新密码需同时包含字母和数字')
    return
  }
  if (pwdForm.new_password !== pwdForm.confirm) {
    ElMessage.warning('两次输入的新密码不一致')
    return
  }
  pwdSaving.value = true
  try {
    await auth.changePassword({
      old_password: pwdForm.old_password,
      new_password: pwdForm.new_password,
    })
    ElMessage.success('密码已修改')
    pwdForm.old_password = ''
    pwdForm.new_password = ''
    pwdForm.confirm = ''
  } catch (err: unknown) {
    ElMessage.error(extractError(err, '修改失败'))
  } finally {
    pwdSaving.value = false
  }
}

let sectionObserver: IntersectionObserver | null = null

function setupSectionObserver() {
  const ids = ['sec-profile', 'sec-intent', 'sec-skills', 'sec-security']
  sectionObserver = new IntersectionObserver(
    (entries) => {
      const visible = entries
        .filter((e) => e.isIntersecting)
        .sort((a, b) => b.intersectionRatio - a.intersectionRatio)
      if (visible[0]?.target?.id) {
        activeNav.value = visible[0].target.id
      }
    },
    { rootMargin: '-30% 0px -60% 0px', threshold: [0, 0.25, 0.5, 1] },
  )
  for (const id of ids) {
    const el = document.getElementById(id)
    if (el) sectionObserver.observe(el)
  }
}

onMounted(async () => {
  if (!auth.user) await auth.fetchMe()
  syncForm()
  loadNotifyPrefs()
  setupSectionObserver()

  const results = await Promise.allSettled([
    listResumesApi(),
    listApplicationsApi({ page: 1, page_size: 1 }),
    membershipOverviewApi(),
    listSkillsApi(),
  ])

  if (results[0].status === 'fulfilled') {
    resumeCount.value = results[0].value.data.data.length
  }
  if (results[1].status === 'fulfilled') {
    appCount.value = results[1].value.data.data.total
  }
  if (results[2].status === 'fulfilled') {
    planName.value = results[2].value.data.data.plan_name
    planCode.value = results[2].value.data.data.plan_code
  }
  if (results[3].status === 'fulfilled') {
    skills.value = results[3].value.data.data || []
  }
})

onUnmounted(() => {
  sectionObserver?.disconnect()
  sectionObserver = null
})
</script>

<template>
  <div class="profile-page">
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">ACCOUNT SETTINGS</span></div>
        <h1>个人中心</h1>
        <p class="sub">维护个人资料、求职意向与账户安全设置。资料越完整，匹配与建议越准确。所有修改都会写入 MySQL。</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-primary" type="button" :disabled="saving" @click="saveProfile">
          {{ saving ? '保存中…' : '保存全部修改' }}
        </button>
      </div>
    </div>

    <div class="profile-head profile-head-block">
      <span class="avatar avatar-lg" title="头像上传暂未开放">{{ auth.initial }}</span>
      <div class="grow identity">
        <div class="row gap-8 wrap">
          <h2 class="identity-name">{{ auth.displayName }}</h2>
          <span v-if="planName" class="badge" :class="planCode === 'pro' ? 'badge-violet' : ''">{{ planName }}</span>
          <span class="badge badge-green">资料完整度（已填 {{ filledCount }}/11 项）</span>
        </div>
        <div class="row gap-12 wrap tiny muted mt-4">
          <span v-if="form.city">{{ form.city }}</span>
          <span v-if="form.years_of_experience != null && !Number.isNaN(form.years_of_experience)">
            {{ form.years_of_experience }} 年经验
          </span>
          <span>{{ auth.user?.email }}</span>
        </div>
        <div class="keyword-row mt-8">
          <span v-if="form.target_position" class="chip">{{ form.target_position }}</span>
          <span v-if="form.target_city" class="chip">{{ form.target_city }}</span>
          <span v-if="form.education" class="chip">{{ form.education }}</span>
        </div>
      </div>
      <div class="row gap-8">
        <div class="stat-mini"><b>{{ resumeCount ?? '—' }}</b><span>简历</span></div>
        <div class="stat-mini"><b>{{ appCount ?? '—' }}</b><span>投递</span></div>
        <div class="stat-mini"><b>{{ filledCount }}</b><span>已填项</span></div>
      </div>
    </div>

    <div class="grid g-3-1 profile-cols">
      <div class="col gap-16 main-col">
        <div id="sec-profile" class="card">
          <div class="card-head">
            <div>
              <h3>个人资料</h3>
              <div class="tiny faint">用于简历生成与账号识别</div>
            </div>
            <span class="badge">基本信息</span>
          </div>
          <div class="card-body">
            <div class="form-grid">
              <div class="field">
                <label>姓名</label>
                <input v-model="form.real_name" class="input" placeholder="真实姓名" />
              </div>
              <div class="field">
                <label>昵称</label>
                <input v-model="form.nickname" class="input" />
              </div>
              <div class="field">
                <label>邮箱</label>
                <input class="input" :value="auth.user?.email" disabled />
                <div class="hint">修改邮箱需重新验证（暂未开放）</div>
              </div>
              <div class="field">
                <label>手机号</label>
                <input v-model="form.phone" class="input" />
              </div>
              <div class="field">
                <label>所在城市</label>
                <input v-model="form.city" class="input" placeholder="如：上海" />
              </div>
              <div class="field">
                <label>性别</label>
                <select v-model="form.gender" class="select">
                  <option value="">请选择</option>
                  <option value="男">男</option>
                  <option value="女">女</option>
                  <option value="其他">其他</option>
                </select>
              </div>
              <div class="field">
                <label>学历</label>
                <input v-model="form.education" class="input" placeholder="如：本科 / 硕士" />
              </div>
              <div class="field">
                <label>工作年限</label>
                <input
                  v-model.number="form.years_of_experience"
                  class="input"
                  type="number"
                  min="0"
                  max="50"
                  placeholder="年"
                />
              </div>
              <div class="field full">
                <label>个人简介</label>
                <textarea v-model="form.bio" class="textarea" rows="3" />
              </div>
            </div>
          </div>
        </div>

        <div id="sec-intent" class="card">
          <div class="card-head">
            <h3>求职意向</h3>
            <span class="badge badge-blue">匹配依据</span>
          </div>
          <div class="card-body">
            <div class="form-grid">
              <div class="field">
                <label>目标岗位</label>
                <input v-model="form.target_position" class="input" placeholder="如：AI 应用开发工程师" />
              </div>
              <div class="field">
                <label>期望薪资</label>
                <input v-model="form.expected_salary" class="input" placeholder="如：25k-35k" />
              </div>
              <div class="field">
                <label>期望城市</label>
                <input v-model="form.target_city" class="input" placeholder="如：上海 / 杭州" />
              </div>
            </div>
          </div>
        </div>

        <div id="sec-skills" class="card">
          <div class="card-head">
            <div>
              <h3>技能信息</h3>
              <div class="tiny faint">共 {{ skills.length }} 项 · 已确认 {{ confirmedCount }} 项</div>
            </div>
            <button class="btn btn-sm btn-outline" type="button" @click="router.push('/skills')">技能中心</button>
          </div>
          <div class="card-body">
            <div class="banner banner-info">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
              </svg>
              <div>技能会用于岗位匹配与技能差距分析，请只填写真实掌握的内容。可在技能中心维护详细条目。</div>
            </div>
            <div v-if="skills.length" class="row gap-8 wrap mt-12">
              <span
                v-for="s in visibleSkills"
                :key="s.id"
                class="chip"
                :title="s.status_label"
              >{{ s.skill_name }}</span>
              <span v-if="skillsOverflow > 0" class="chip">+{{ skillsOverflow }}</span>
            </div>
            <div v-else class="col gap-8 mt-12">
              <span class="faint tiny">暂无技能，去技能中心添加</span>
              <button class="btn btn-sm btn-outline" type="button" @click="router.push('/skills')">去技能中心</button>
            </div>
          </div>
        </div>

        <div id="sec-security" class="card">
          <div class="card-head">
            <h3>账户安全</h3>
            <span class="badge badge-green">JWT 鉴权</span>
          </div>
          <div class="card-body card-body-tight">
            <div class="setting-row">
              <div class="list-icon blue">
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                  <rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" />
                </svg>
              </div>
              <div class="grow">
                <b>登录密码</b>
                <span>建议每 6 个月更新；需同时包含字母与数字，至少 8 位</span>
              </div>
            </div>
            <div class="form-grid intent-grid">
              <div class="field">
                <label>原密码</label>
                <input v-model="pwdForm.old_password" class="input" type="password" autocomplete="current-password" />
              </div>
              <div class="field">
                <label>新密码</label>
                <input v-model="pwdForm.new_password" class="input" type="password" autocomplete="new-password" />
              </div>
              <div class="field full">
                <label>确认新密码</label>
                <input v-model="pwdForm.confirm" class="input" type="password" autocomplete="new-password" />
              </div>
            </div>
            <button class="btn btn-sm btn-outline mt-12" type="button" :disabled="pwdSaving" @click="savePassword">
              {{ pwdSaving ? '更新中…' : '更新密码' }}
            </button>
          </div>
        </div>
      </div>

      <div class="col gap-16">
        <div class="card">
          <div class="card-head"><h3>设置导航</h3></div>
          <div class="card-body nav-body">
            <div class="nav-mini">
              <button type="button" :class="{ 'is-active': activeNav === 'sec-profile' }" @click="scrollTo('sec-profile')">个人资料</button>
              <button type="button" :class="{ 'is-active': activeNav === 'sec-intent' }" @click="scrollTo('sec-intent')">求职意向</button>
              <button type="button" :class="{ 'is-active': activeNav === 'sec-skills' }" @click="scrollTo('sec-skills')">技能信息</button>
              <button type="button" :class="{ 'is-active': activeNav === 'sec-security' }" @click="scrollTo('sec-security')">账户安全</button>
              <button type="button" @click="router.push('/membership')">会员与额度</button>
              <button type="button" @click="router.push('/advisor')">AI 顾问</button>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h3>消息通知</h3></div>
          <div class="card-body card-body-tight">
            <div class="setting-row notify-row">
              <div class="grow"><b>面试提醒</b><span>记录是否希望收到面试提醒</span></div>
              <label class="switch"><input v-model="notify.interview" type="checkbox" @change="saveNotifyPrefs" /></label>
            </div>
            <div class="setting-row notify-row">
              <div class="grow"><b>投递跟进</b><span>记录是否希望在投递后跟进</span></div>
              <label class="switch"><input v-model="notify.followup" type="checkbox" @change="saveNotifyPrefs" /></label>
            </div>
            <div class="setting-row notify-row">
              <div class="grow"><b>AI 分析完成</b><span>记录是否希望分析完成时通知</span></div>
              <label class="switch"><input v-model="notify.ai_done" type="checkbox" @change="saveNotifyPrefs" /></label>
            </div>
            <div class="setting-row notify-row">
              <div class="grow"><b>岗位推荐</b><span>记录是否关注每周岗位推荐</span></div>
              <label class="switch"><input v-model="notify.job_rec" type="checkbox" @change="saveNotifyPrefs" /></label>
            </div>
            <div class="setting-row notify-row">
              <div class="grow"><b>产品更新</b><span>记录是否关注新功能与活动</span></div>
              <label class="switch"><input v-model="notify.product" type="checkbox" @change="saveNotifyPrefs" /></label>
            </div>
            <div class="tiny faint mt-8">偏好仅保存在本机浏览器，服务端未接入推送，不会真正发送提醒</div>
          </div>
        </div>

        <div class="card card-pad promo-card">
          <div class="row gap-8 promo-title">
            <b>资料完整度（已填 {{ filledCount }}/11 项）</b>
          </div>
          <div class="bar bar-green"><i v-bind:style='{ width: completenessPct + "%" }' /></div>
          <p class="tiny muted mt-8 promo-note">
            <template v-if="missingLabels.length">待补：{{ missingLabels.join('、') }}</template>
            <template v-else>资料已填写完整</template>
          </p>
          <button class="btn btn-sm btn-outline btn-block mt-12" type="button" @click="scrollTo('sec-intent')">
            去完善
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.profile-page {
  min-width: 0;
}
.profile-head-block {
  margin-bottom: 16px;
}
.identity {
  min-width: 200px;
}
.identity-name {
  font-size: 18px;
}
.profile-cols {
  align-items: start;
}
.main-col {
  min-width: 0;
}
.card-body-tight {
  padding-top: 4px;
}
.intent-grid {
  margin-top: 8px;
}
.nav-body {
  padding: 8px;
}
.notify-row {
  padding: 11px 0;
}
.promo-card {
  background: linear-gradient(160deg, #f7faff, #eef3ff);
  border-color: #dfe8fb;
}
.promo-title {
  margin-bottom: 6px;
  font-size: 12.5px;
}
.promo-title b {
  font-size: 12.5px;
}
.promo-note {
  line-height: 1.6;
}

@media (max-width: 768px) {
  .profile-page,
  .profile-cols,
  .main-col,
  .identity {
    min-width: 0;
  }
  .profile-head-block {
    flex-wrap: wrap;
  }
}
</style>
