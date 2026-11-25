<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { listResumesApi } from '@/api/resume'
import { listApplicationsApi } from '@/api/application'
import { membershipOverviewApi } from '@/api/membership'

const auth = useAuthStore()
const router = useRouter()
const saving = ref(false)
const pwdSaving = ref(false)
const activeNav = ref('sec-profile')
const resumeCount = ref(0)
const appCount = ref(0)
const planName = ref('免费版')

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
  ElMessage.success('通知偏好已保存到本机')
}

const completeness = computed(() => {
  let n = 20
  if (form.nickname) n += 10
  if (form.real_name) n += 8
  if (form.phone) n += 8
  if (form.city) n += 8
  if (form.target_position) n += 14
  if (form.target_city) n += 8
  if (form.expected_salary) n += 8
  if (form.bio) n += 8
  if (form.education) n += 8
  return Math.min(100, n)
})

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

async function saveProfile() {
  if (!form.nickname || form.nickname.trim().length < 2) {
    ElMessage.warning('昵称至少 2 个字符')
    return
  }
  saving.value = true
  try {
    await auth.updateProfile({ ...form })
    ElMessage.success('资料已保存')
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '保存失败')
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
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '修改失败')
  } finally {
    pwdSaving.value = false
  }
}

onMounted(async () => {
  if (!auth.user) await auth.fetchMe()
  syncForm()
  loadNotifyPrefs()
  try {
    const [r, a, m] = await Promise.all([
      listResumesApi(),
      listApplicationsApi({ page: 1, page_size: 1 }),
      membershipOverviewApi(),
    ])
    resumeCount.value = r.data.data.length
    appCount.value = a.data.data.total
    planName.value = m.data.data.plan_name
  } catch {
    // optional stats
  }
})
</script>

<template>
  <div>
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

    <div class="profile-head" style="margin-bottom: 16px">
      <div class="avatar-edit">
        <span class="avatar avatar-lg">{{ auth.initial }}</span>
      </div>
      <div class="grow" style="min-width: 200px">
        <div class="row gap-8 wrap">
          <h2 style="font-size: 18px">{{ auth.displayName }}</h2>
          <span class="badge badge-violet">{{ planName }}</span>
          <span class="badge badge-green">资料完整度 {{ completeness }}%</span>
        </div>
        <div class="row gap-12 wrap tiny muted mt-4">
          <span v-if="form.city">{{ form.city }}</span>
          <span v-if="form.years_of_experience != null">{{ form.years_of_experience }} 年经验</span>
          <span>{{ auth.user?.email }}</span>
        </div>
        <div class="keyword-row mt-8">
          <span v-if="form.target_position" class="chip">{{ form.target_position }}</span>
          <span v-if="form.target_city" class="chip">{{ form.target_city }}</span>
          <span v-if="form.education" class="chip">{{ form.education }}</span>
        </div>
      </div>
      <div class="row gap-8">
        <div class="stat-mini"><b>{{ resumeCount }}</b><span>简历</span></div>
        <div class="stat-mini"><b>{{ appCount }}</b><span>投递</span></div>
        <div class="stat-mini"><b>{{ completeness }}</b><span>完整度</span></div>
      </div>
    </div>

    <div class="grid g-3-1" style="align-items: start">
      <div class="col gap-16" style="min-width: 0">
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
              <div class="field">
                <label>学历</label>
                <input v-model="form.education" class="input" placeholder="用于匹配参考" />
              </div>
            </div>
          </div>
        </div>

        <div id="sec-skills" class="card">
          <div class="card-head">
            <h3>技能信息</h3>
            <button class="btn btn-sm btn-outline" type="button" @click="router.push('/skills')">技能中心</button>
          </div>
          <div class="card-body">
            <div class="banner banner-info">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
              </svg>
              <div>技能会用于岗位匹配与技能差距分析，请只填写真实掌握的内容。可在技能中心维护详细条目。</div>
            </div>
            <div class="row gap-8 wrap mt-12">
              <span v-if="form.target_position" class="chip chip-blue">{{ form.target_position }}</span>
              <span v-if="form.education" class="chip">{{ form.education }}</span>
              <span v-if="!form.target_position && !form.education" class="faint tiny">暂无技能标签，请完善求职意向或前往技能中心</span>
            </div>
          </div>
        </div>

        <div id="sec-security" class="card">
          <div class="card-head">
            <h3>账户安全</h3>
            <span class="badge badge-green">JWT 鉴权</span>
          </div>
          <div class="card-body" style="padding-top: 4px">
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
            <div class="form-grid" style="margin-top: 8px">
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
          <div class="card-body" style="padding: 8px">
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
          <div class="card-body" style="padding-top: 4px">
            <div class="setting-row" style="padding: 11px 0">
              <div class="grow"><b>面试提醒</b><span>面试前提醒（本地偏好）</span></div>
              <label class="switch"><input v-model="notify.interview" type="checkbox" /></label>
            </div>
            <div class="setting-row" style="padding: 11px 0">
              <div class="grow"><b>投递跟进</b><span>投递后提醒主动跟进</span></div>
              <label class="switch"><input v-model="notify.followup" type="checkbox" /></label>
            </div>
            <div class="setting-row" style="padding: 11px 0">
              <div class="grow"><b>AI 分析完成</b><span>分析或优化完成时通知</span></div>
              <label class="switch"><input v-model="notify.ai_done" type="checkbox" /></label>
            </div>
            <div class="setting-row" style="padding: 11px 0">
              <div class="grow"><b>岗位推荐</b><span>每周推荐匹配岗位</span></div>
              <label class="switch"><input v-model="notify.job_rec" type="checkbox" /></label>
            </div>
            <div class="setting-row" style="padding: 11px 0">
              <div class="grow"><b>产品更新</b><span>新功能与活动通知</span></div>
              <label class="switch"><input v-model="notify.product" type="checkbox" /></label>
            </div>
            <div class="tiny faint mt-8">偏好保存在本机浏览器，刷新后仍有效（未接服务端推送）。</div>
            <button class="btn btn-sm btn-outline btn-block mt-12" type="button" @click="saveNotifyPrefs">保存通知偏好</button>
          </div>
        </div>

        <div class="card card-pad" style="background: linear-gradient(160deg, #f7faff, #eef3ff); border-color: #dfe8fb">
          <div class="row gap-8" style="margin-bottom: 6px">
            <b style="font-size: 12.5px">资料完整度 {{ completeness }}%</b>
          </div>
          <div class="bar bar-green"><i :style="{ width: completeness + '%' }" /></div>
          <p class="tiny muted mt-8" style="line-height: 1.6">
            补充目标岗位、期望城市与简介后，匹配建议会更贴合。
          </p>
          <button class="btn btn-sm btn-outline btn-block mt-12" type="button" @click="scrollTo('sec-intent')">
            去完善
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
