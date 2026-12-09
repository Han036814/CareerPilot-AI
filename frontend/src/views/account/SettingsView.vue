<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { membershipOverviewApi } from '@/api/membership'
import { isRemembered, setRememberPreference } from '@/utils/storage'

defineOptions({ name: 'SettingsView' })

// package.json resolveJsonModule 未开；与 frontend/package.json version 对齐
const appVersion = '0.0.0'

type SectionKey = 'profile' | 'security' | 'membership' | 'data' | 'about'

const SECTIONS: { key: SectionKey; label: string; sub: string }[] = [
  { key: 'profile', label: '个人资料', sub: '基本信息与求职意向，影响匹配与顾问建议' },
  { key: 'security', label: '账号安全', sub: '登录状态与密码安全' },
  { key: 'membership', label: '会员与额度', sub: '套餐、AI 用量与升级入口' },
  { key: 'data', label: '数据与缓存', sub: '仅清理本机浏览器数据，不影响云端' },
  { key: 'about', label: '关于', sub: '产品版本与数据说明' },
]

const SECTION_KEYS = new Set<string>(SECTIONS.map((s) => s.key))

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

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const activeSection = ref<SectionKey>('profile')
const pwdSaving = ref(false)
const profileSaving = ref(false)
const clearing = ref(false)
const planName = ref('')
const planExpires = ref<string | null>(null)
const quotaLeft = ref<number | null>(null)
const quotaTotal = ref<number | null>(null)
const localCacheCount = ref(0)
const rememberEnabled = ref(isRemembered())

const pwdForm = reactive({
  old_password: '',
  new_password: '',
  confirm: '',
})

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

const sectionMeta = computed(
  () => SECTIONS.find((s) => s.key === activeSection.value) || SECTIONS[0],
)

function applySectionFromQuery() {
  const s = String(route.query.section || '')
  if (SECTION_KEYS.has(s)) activeSection.value = s as SectionKey
}

function setSection(key: SectionKey) {
  activeSection.value = key
  const nextQuery = { ...route.query, section: key }
  router.replace({ path: '/settings', query: nextQuery }).catch(() => undefined)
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

function refreshLocalCacheCount() {
  let n = 0
  try {
    for (let i = 0; i < localStorage.length; i += 1) {
      const key = localStorage.key(i)
      if (!key) continue
      if (key.startsWith('intro_target_duration_') || key === 'careerpilot_notify_prefs') n += 1
    }
  } catch {
    n = 0
  }
  localCacheCount.value = n
}

function fmtExpires(iso: string | null) {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso.slice(0, 10)
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${m}-${day}`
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

function onRememberChange(val: string | number | boolean) {
  const next = Boolean(val)
  const prev = !next
  try {
    setRememberPreference(next)
    rememberEnabled.value = next
    ElMessage.success(next ? '已开启登录保持' : '已关闭登录保持，关闭浏览器后需重新登录')
  } catch {
    rememberEnabled.value = prev
    ElMessage.error('更新登录保持失败')
  }
}

async function saveProfile() {
  if (!form.nickname || form.nickname.trim().length < 2) {
    ElMessage.warning('昵称至少 2 个字符')
    setSection('profile')
    return
  }
  profileSaving.value = true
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
    syncForm()
    ElMessage.success('资料已保存')
  } catch (err: unknown) {
    ElMessage.error(extractError(err, '保存失败'))
  } finally {
    profileSaving.value = false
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

async function clearLocalCache() {
  if (localCacheCount.value <= 0) {
    ElMessage.info('没有可清理的本地缓存')
    return
  }
  const ok = await ElMessageBox.confirm(
    `将清除 ${localCacheCount.value} 项本地练习偏好缓存（不影响账号与云端数据）。`,
    '清理本地缓存',
    { type: 'warning', confirmButtonText: '清理', cancelButtonText: '取消' },
  ).catch(() => false)
  if (!ok) return

  clearing.value = true
  try {
    const keys: string[] = []
    for (let i = 0; i < localStorage.length; i += 1) {
      const key = localStorage.key(i)
      if (!key) continue
      if (key.startsWith('intro_target_duration_') || key === 'careerpilot_notify_prefs') keys.push(key)
    }
    keys.forEach((k) => localStorage.removeItem(k))
    refreshLocalCacheCount()
    ElMessage.success(`已清理 ${keys.length} 项`)
  } finally {
    clearing.value = false
  }
}

async function onLogout() {
  const ok = await ElMessageBox.confirm('确认退出当前账号？', '退出登录', {
    type: 'warning',
    confirmButtonText: '退出',
    cancelButtonText: '取消',
  }).catch(() => false)
  if (!ok) return
  await auth.logout()
  router.push('/login')
}

watch(
  () => route.query.section,
  () => applySectionFromQuery(),
)

onMounted(async () => {
  applySectionFromQuery()
  if (!auth.user) await auth.fetchMe()
  syncForm()
  refreshLocalCacheCount()
  rememberEnabled.value = isRemembered()

  const results = await Promise.allSettled([membershipOverviewApi()])
  if (results[0].status === 'fulfilled') {
    const m = results[0].value.data.data
    planName.value = m.plan_name
    planExpires.value = m.expires_at
    const usage = m.usage || {}
    const used = Number(usage.ai_used ?? usage.used ?? 0)
    const total = Number(usage.ai_total ?? usage.total ?? 0)
    if (total > 0) {
      quotaTotal.value = total
      quotaLeft.value = Math.max(0, total - used)
    }
  }
})
</script>

<template>
  <div class="settings-page">
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">SETTINGS</span></div>
        <h1>设置</h1>
        <p class="sub">管理个人资料、登录安全、会员额度与本机缓存。</p>
      </div>
    </div>

    <div class="settings-layout">
      <aside class="card settings-nav-card">
        <div class="nav-mini">
          <button
            type="button"
            :class="{ 'is-active': activeSection === 'profile' }"
            @click="setSection('profile')"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
              <circle cx="12" cy="8" r="3.8" />
              <path d="M4.5 20.5a7.5 7.5 0 0 1 15 0" />
            </svg>
            个人资料
          </button>
          <button
            type="button"
            :class="{ 'is-active': activeSection === 'security' }"
            @click="setSection('security')"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
              <path d="M12 3.5l7 3v5.2c0 4.2-2.8 7.8-7 8.8-4.2-1-7-4.6-7-8.8V6.5l7-3z" />
              <path d="M9.5 12.2l1.7 1.7 3.3-3.4" />
            </svg>
            账号安全
          </button>
          <button
            type="button"
            :class="{ 'is-active': activeSection === 'membership' }"
            @click="setSection('membership')"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
              <path d="M3 8l4 3 5-6 5 6 4-3-2 11H5L3 8z" />
              <path d="M5 19h14" />
            </svg>
            会员与额度
          </button>
          <button
            type="button"
            :class="{ 'is-active': activeSection === 'data' }"
            @click="setSection('data')"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
              <ellipse cx="12" cy="6" rx="7.5" ry="2.8" />
              <path d="M4.5 6v6c0 1.5 3.4 2.8 7.5 2.8s7.5-1.3 7.5-2.8V6" />
              <path d="M4.5 12v6c0 1.5 3.4 2.8 7.5 2.8s7.5-1.3 7.5-2.8v-6" />
            </svg>
            数据与缓存
          </button>
          <button
            type="button"
            :class="{ 'is-active': activeSection === 'about' }"
            @click="setSection('about')"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
              <circle cx="12" cy="12" r="8.5" />
              <path d="M12 11v5.5M12 8.2v.5" />
            </svg>
            关于
          </button>
        </div>
        <div class="nav-footer">
          <button class="btn btn-sm btn-outline btn-block logout-btn" type="button" @click="onLogout">
            退出登录
          </button>
        </div>
      </aside>

      <div class="card settings-panel">
        <div class="card-head">
          <div>
            <h3>{{ sectionMeta.label }}</h3>
            <div class="tiny faint">{{ sectionMeta.sub }}</div>
          </div>
          <button
            v-show="activeSection === 'profile'"
            class="btn btn-sm btn-primary"
            type="button"
            :disabled="profileSaving"
            @click="saveProfile"
          >
            {{ profileSaving ? '保存中…' : '保存资料' }}
          </button>
        </div>

        <div class="card-body">
          <section v-show="activeSection === 'profile'" class="panel-section">
            <div class="section-block">
              <div class="block-title">基本信息</div>
              <div class="form-grid mt-12">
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
                  <div class="hint">暂不支持在此修改邮箱</div>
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
                  <textarea v-model="form.bio" class="textarea" rows="3" placeholder="背景、方向与优势" />
                </div>
              </div>
            </div>

            <div class="section-block intent-block">
              <div class="block-title">求职意向</div>
              <div class="tiny faint mt-4">直接影响岗位匹配与推荐</div>
              <div class="form-grid mt-12">
                <div class="field">
                  <label>目标岗位</label>
                  <input v-model="form.target_position" class="input" placeholder="如：AI 应用开发工程师" />
                </div>
                <div class="field">
                  <label>期望薪资</label>
                  <input v-model="form.expected_salary" class="input" placeholder="如：25k-35k" />
                </div>
                <div class="field full">
                  <label>期望城市</label>
                  <input v-model="form.target_city" class="input" placeholder="如：上海 / 杭州" />
                </div>
              </div>
            </div>
          </section>

          <section v-show="activeSection === 'security'" class="panel-section">
            <div class="section-block">
              <div class="block-title">登录状态</div>
              <div class="pref-row pref-row--plain">
                <div class="pref-text">
                  <div class="pref-title">登录保持</div>
                  <div class="pref-desc">开启后关闭浏览器仍保持登录；关闭后登录态仅保留在当前浏览器会话</div>
                </div>
                <div class="pref-control">
                  <el-switch :model-value="rememberEnabled" @change="onRememberChange" />
                </div>
              </div>
            </div>

            <div class="section-block pwd-block">
              <div class="block-title">修改密码</div>
              <div class="tiny faint mt-4">需同时包含字母与数字，至少 8 位</div>
              <div class="form-grid mt-12">
                <div class="field">
                  <label>原密码</label>
                  <input
                    v-model="pwdForm.old_password"
                    class="input"
                    type="password"
                    autocomplete="current-password"
                  />
                </div>
                <div class="field">
                  <label>新密码</label>
                  <input
                    v-model="pwdForm.new_password"
                    class="input"
                    type="password"
                    autocomplete="new-password"
                  />
                </div>
                <div class="field full">
                  <label>确认新密码</label>
                  <input
                    v-model="pwdForm.confirm"
                    class="input"
                    type="password"
                    autocomplete="new-password"
                  />
                </div>
              </div>
              <button
                class="btn btn-sm btn-primary mt-8"
                type="button"
                :disabled="pwdSaving"
                @click="savePassword"
              >
                {{ pwdSaving ? '更新中…' : '更新密码' }}
              </button>
            </div>
          </section>

          <section v-show="activeSection === 'membership'" class="panel-section">
            <div class="list">
              <div class="list-row">
                <div class="grow">
                  <div class="row-title">当前套餐</div>
                  <div class="row-sub">{{ planName || '—' }}</div>
                </div>
              </div>
              <div class="list-row">
                <div class="grow">
                  <div class="row-title">剩余 AI 额度</div>
                  <div class="row-sub">
                    <template v-if="quotaLeft != null">{{ quotaLeft }} / {{ quotaTotal }}</template>
                    <template v-else>—</template>
                  </div>
                </div>
              </div>
              <div class="list-row">
                <div class="grow">
                  <div class="row-title">到期日</div>
                  <div class="row-sub">{{ fmtExpires(planExpires) }}</div>
                </div>
              </div>
            </div>

            <div class="list-row is-link" @click="router.push('/membership')">
              <div class="grow">
                <div class="row-title">会员中心</div>
                <div class="row-sub">套餐与 AI 用量</div>
              </div>
              <svg class="chevron" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                <path d="M9 6l6 6-6 6" />
              </svg>
            </div>
          </section>

          <section v-show="activeSection === 'data'" class="panel-section">
            <div class="setting-row">
              <div class="list-icon amber">
                <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
                  <path d="M4 7h16M9 7V5.5A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5V7M6.5 7l.8 12.2A1.5 1.5 0 0 0 8.8 20.5h6.4a1.5 1.5 0 0 0 1.5-1.3L17.5 7" />
                </svg>
              </div>
              <div class="grow">
                <b>清理本地缓存</b>
                <span>自我介绍训练目标时长等浏览器本地偏好（当前 {{ localCacheCount }} 项）</span>
              </div>
              <button
                class="btn btn-sm btn-outline"
                type="button"
                :disabled="clearing || localCacheCount === 0"
                @click="clearLocalCache"
              >
                {{ clearing ? '清理中…' : '清理' }}
              </button>
            </div>
            <p class="tiny faint note-line">
              简历、投递、面试与学习记录均保存在云端账号中，清理本地缓存不会删除这些数据。
            </p>
          </section>

          <section v-show="activeSection === 'about'" class="panel-section">
            <div class="list">
              <div class="list-row">
                <div class="grow">
                  <div class="row-title">CareerPilot AI</div>
                  <div class="row-sub">版本 v{{ appVersion }}</div>
                </div>
              </div>
            </div>
            <p class="tiny faint note-line">
              AI 能力由大模型提供，你的简历、面试与投递数据仅用于本人求职分析。
            </p>
          </section>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.settings-page {
  min-width: 0;
}

.settings-layout {
  display: grid;
  grid-template-columns: 208px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.settings-nav-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 12px;
  min-width: 0;
}

.settings-nav-card .nav-mini {
  flex: 1;
}

.nav-footer {
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px solid var(--line-2);
}

.logout-btn {
  color: var(--red);
  border-color: #f0c7c3;
}

.logout-btn:hover {
  background: var(--red-wash);
}

.settings-panel {
  min-width: 0;
}

.panel-section {
  min-width: 0;
}

.section-block {
  margin-bottom: 4px;
}

.block-title {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink-2);
}

.intent-block,
.pwd-block {
  margin-top: 8px;
  padding-top: 16px;
  border-top: 1px solid var(--line-2);
}

.pref-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 15px 0;
  border-bottom: 1px solid var(--line-2);
}

.pref-row:last-child {
  border-bottom: 0;
}

.pref-row--plain {
  border-bottom: 0;
  padding-bottom: 4px;
}

.pref-text {
  min-width: 0;
}

.pref-title {
  font-size: 13.5px;
  font-weight: 600;
}

.pref-desc {
  font-size: 12px;
  color: var(--faint);
  line-height: 1.5;
  margin-top: 3px;
}

.pref-control {
  flex: none;
}

.chevron {
  color: var(--faint);
  flex: none;
}

.note-line {
  margin-top: 14px;
  line-height: 1.6;
}

:deep(.el-switch) {
  --el-switch-on-color: var(--blue);
}

@media (max-width: 900px) {
  .settings-layout {
    grid-template-columns: 1fr;
  }

  .settings-nav-card .nav-mini {
    flex-direction: row;
    overflow-x: auto;
  }

  .settings-nav-card .nav-mini button {
    flex: none;
    white-space: nowrap;
  }

  .nav-footer {
    margin-top: 0;
  }

  .form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
