<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

type Portal = 'user' | 'admin'
type OuterTab = 'qq' | 'phone'
type AuthMethod = 'password' | 'code'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const loading = ref(false)
const showPwd = ref(false)
const showResetPwd = ref(false)
const emailErr = ref('')
const pwErr = ref('')
const pw2Err = ref('')
const phoneErr = ref('')
const codeErr = ref('')
const outerTab = ref<OuterTab>('qq')
const authMethod = ref<AuthMethod>('password')
const showResetForm = ref(false)
const codeSending = ref(false)
const codeCountdown = ref(0)
let codeTimer: number | undefined

const portal = ref<Portal>(route.query.portal === 'admin' ? 'admin' : 'user')

const clockText = ref('--:--:--')
const sessionId = ref('CP-····-····')
const typedLine1 = ref('')
const typedPrefix = ref('')
const typedEm = ref('')
const typedSuffix = ref('')
const typingDone = ref(false)
const reduceMotion = ref(false)

let clockTimer: number | undefined
let typeTimer: number | undefined
let typeAborted = false

function pad2(n: number) {
  return String(n).padStart(2, '0')
}

function refreshClock() {
  const now = new Date()
  clockText.value = `${pad2(now.getHours())}:${pad2(now.getMinutes())}:${pad2(now.getSeconds())}`
}

function makeSessionId() {
  const chunk = () => Math.random().toString(16).slice(2, 6).toUpperCase()
  return `CP-${chunk()}-${chunk()}`
}

async function runTypewriter() {
  const line1 = '把求职这件事，'
  const prefix = '交给一套'
  const em = '可执行的系统'
  const suffix = '。'
  if (reduceMotion.value) {
    typedLine1.value = line1
    typedPrefix.value = prefix
    typedEm.value = em
    typedSuffix.value = suffix
    typingDone.value = true
    return
  }

  const sleep = (ms: number) =>
    new Promise<void>((resolve) => {
      typeTimer = window.setTimeout(resolve, ms)
    })

  for (const ch of line1) {
    if (typeAborted) return
    typedLine1.value += ch
    await sleep(48)
  }
  if (typeAborted) return
  await sleep(180)
  for (const ch of prefix) {
    if (typeAborted) return
    typedPrefix.value += ch
    await sleep(42)
  }
  for (const ch of em) {
    if (typeAborted) return
    typedEm.value += ch
    await sleep(56)
  }
  if (typeAborted) return
  typedSuffix.value = suffix
  typingDone.value = true
}

const form = reactive({
  email: '',
  password: '',
  password2: '',
  phone: '',
  code: '',
  remember: true,
})

const isPhoneTab = computed(() => portal.value === 'user' && outerTab.value === 'phone')
const isCodeLogin = computed(() => portal.value === 'user' && authMethod.value === 'code')
const emailLabel = computed(() => (portal.value === 'admin' ? '账号' : 'QQ 邮箱'))
const emailPlaceholder = computed(() =>
  portal.value === 'admin' ? '请输入管理员账号' : '例如 123456@qq.com',
)
const codeBtnLabel = computed(() =>
  codeCountdown.value > 0 ? `${codeCountdown.value}s 后重发` : '获取验证码',
)
const registerLink = computed(() =>
  portal.value === 'admin' ? { path: '/register', query: { portal: 'admin' } } : { path: '/register' },
)
const cardTitle = computed(() => (showResetForm.value ? '重置密码' : '欢迎回来'))
const cardSub = computed(() => {
  if (showResetForm.value) {
    return isPhoneTab.value
      ? '通过手机号短信验证码设置新密码。'
      : '通过 QQ 邮箱验证码设置新密码。'
  }
  return portal.value === 'admin' ? '使用管理员账号与密码登录后台。' : '选择 QQ 邮箱或手机号登录。'
})

function clearFieldErrors() {
  emailErr.value = ''
  pwErr.value = ''
  pw2Err.value = ''
  phoneErr.value = ''
  codeErr.value = ''
}

function resetFormFields() {
  form.email = ''
  form.password = ''
  form.password2 = ''
  form.phone = ''
  form.code = ''
}

function switchPortalMode(_next?: Portal) {
  clearFieldErrors()
  resetFormFields()
  outerTab.value = 'qq'
  authMethod.value = 'password'
  showResetForm.value = false
}

function openResetForm() {
  clearFieldErrors()
  form.password = ''
  form.password2 = ''
  form.code = ''
  showResetForm.value = true
}

function backToLoginForm() {
  clearFieldErrors()
  form.password = ''
  form.password2 = ''
  form.code = ''
  showResetForm.value = false
}

function clearCodeCountdown() {
  codeCountdown.value = 0
  if (codeTimer) {
    window.clearInterval(codeTimer)
    codeTimer = undefined
  }
}

function setOuterTab(next: OuterTab) {
  if (outerTab.value === next) return
  clearFieldErrors()
  form.code = ''
  form.password = ''
  form.password2 = ''
  if (next === 'qq') form.phone = ''
  else form.email = ''
  if (showResetForm.value) clearCodeCountdown()
  outerTab.value = next
  authMethod.value = 'password'
}

function setAuthMethod(next: AuthMethod) {
  if (authMethod.value === next) return
  clearFieldErrors()
  form.code = ''
  form.password = ''
  authMethod.value = next
}

function setPortal(next: Portal) {
  if (portal.value === next) return
  portal.value = next
  const query = { ...route.query }
  if (next === 'admin') query.portal = 'admin'
  else delete query.portal
  router.replace({ path: '/login', query })
  switchPortalMode(next)
}

function isQqEmail(email: string) {
  const e = email.trim().toLowerCase()
  return e.endsWith('@qq.com') || e.endsWith('@foxmail.com')
}

function isPhone(phone: string) {
  return /^1\d{10}$/.test(phone.trim())
}

function startCodeCountdown() {
  codeCountdown.value = 60
  if (codeTimer) window.clearInterval(codeTimer)
  codeTimer = window.setInterval(() => {
    codeCountdown.value -= 1
    if (codeCountdown.value <= 0 && codeTimer) {
      window.clearInterval(codeTimer)
      codeTimer = undefined
    }
  }, 1000)
}

function codeSendErrorMessage(err: unknown) {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof detail === 'string' && detail.trim()
    ? detail
    : '验证码发送失败，请稍后重试'
}

async function onSendCode() {
  emailErr.value = ''
  phoneErr.value = ''
  codeErr.value = ''
  if (codeCountdown.value > 0 || codeSending.value) return

  if (isPhoneTab.value) {
    const phone = form.phone.trim()
    if (!isPhone(phone)) {
      phoneErr.value = '请输入 11 位大陆手机号'
      return
    }
    codeSending.value = true
    try {
      await auth.sendSmsCode({
        phone,
        purpose: showResetForm.value ? 'reset' : 'login',
      })
      ElMessage.success('验证码已发送，5 分钟内有效')
      startCodeCountdown()
    } catch (err: unknown) {
      ElMessage.error(codeSendErrorMessage(err))
    } finally {
      codeSending.value = false
    }
    return
  }

  const email = form.email.trim()
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) || !isQqEmail(email)) {
    emailErr.value = '请输入有效的 QQ 邮箱（@qq.com / @foxmail.com）'
    return
  }
  codeSending.value = true
  try {
    await auth.sendEmailCode({
      email,
      purpose: showResetForm.value ? 'reset' : 'login',
    })
    ElMessage.success('验证码已发送，5 分钟内有效')
    startCodeCountdown()
  } catch (err: unknown) {
    ElMessage.error(codeSendErrorMessage(err))
  } finally {
    codeSending.value = false
  }
}

function validate() {
  clearFieldErrors()
  if (isPhoneTab.value) {
    if (!isPhone(form.phone)) phoneErr.value = '请输入 11 位大陆手机号'
    if (isCodeLogin.value) {
      if (!/^\d{6}$/.test(form.code.trim())) codeErr.value = '请输入 6 位数字验证码'
      return !phoneErr.value && !codeErr.value
    }
    if (form.password.length < 6) pwErr.value = '密码至少 6 位'
    return !phoneErr.value && !pwErr.value
  }

  const email = form.email.trim()
  if (portal.value === 'admin') {
    if (email.length < 2) emailErr.value = '请输入账号'
  } else {
    const emailOk = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)
    if (!emailOk) emailErr.value = '请输入有效的邮箱地址'
    else if (!isQqEmail(email)) {
      emailErr.value = 'QQ 邮箱登录仅支持 @qq.com 或 @foxmail.com'
    }
  }
  if (isCodeLogin.value) {
    if (!/^\d{6}$/.test(form.code.trim())) codeErr.value = '请输入 6 位数字验证码'
    return !emailErr.value && !codeErr.value
  }
  if (form.password.length < 6) pwErr.value = '密码至少 6 位'
  return !emailErr.value && !pwErr.value
}

function resolveRedirect(defaultPath: string) {
  const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : ''
  if (!redirect) return defaultPath
  const isAdminTarget = redirect.startsWith('/admin')
  if (portal.value === 'admin') return isAdminTarget ? redirect : defaultPath
  if (isAdminTarget) return defaultPath
  return redirect
}

function validateReset() {
  clearFieldErrors()
  if (isPhoneTab.value) {
    if (!isPhone(form.phone)) phoneErr.value = '请输入 11 位大陆手机号'
  } else {
    const email = form.email.trim()
    const emailOk = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)
    if (!emailOk) emailErr.value = '请输入有效的邮箱地址'
    else if (!isQqEmail(email)) emailErr.value = '仅支持 @qq.com 或 @foxmail.com'
  }
  if (!/^\d{6}$/.test(form.code.trim())) codeErr.value = '请输入 6 位数字验证码'
  if (form.password.length < 8 || !/[a-zA-Z]/.test(form.password) || !/\d/.test(form.password)) {
    pwErr.value = '密码至少 8 位，且包含字母与数字'
  }
  if (form.password2 !== form.password) pw2Err.value = '两次输入的密码不一致'
  return (
    !emailErr.value &&
    !phoneErr.value &&
    !codeErr.value &&
    !pwErr.value &&
    !pw2Err.value
  )
}

async function onSubmit() {
  if (showResetForm.value) {
    if (!validateReset()) return
    loading.value = true
    try {
      if (isPhoneTab.value) {
        await auth.resetPasswordByPhone({
          phone: form.phone.trim(),
          code: form.code.trim(),
          new_password: form.password,
        })
      } else {
        await auth.resetPassword({
          email: form.email.trim(),
          code: form.code.trim(),
          new_password: form.password,
        })
      }
      ElMessage.success('密码重置成功，请重新登录')
      backToLoginForm()
      form.password = ''
      authMethod.value = 'password'
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
      ElMessage.error(typeof detail === 'string' ? detail : '密码重置失败，请稍后重试')
    } finally {
      loading.value = false
    }
    return
  }

  if (!validate()) return
  loading.value = true
  try {
    if (portal.value === 'admin') {
      await auth.login({ email: form.email.trim(), password: form.password }, form.remember)
      if (auth.user?.role !== 'admin') {
        await auth.logout()
        ElMessage.error('请切换到用户端登录')
        return
      }
      ElMessage.success('管理员登录成功')
      await router.replace(resolveRedirect('/admin/overview'))
      return
    }

    if (isPhoneTab.value) {
      if (isCodeLogin.value) {
        await auth.loginBySmsCode(
          { phone: form.phone.trim(), code: form.code.trim() },
          form.remember,
        )
      } else {
        await auth.loginByPhone({ phone: form.phone.trim(), password: form.password }, form.remember)
      }
    } else if (isCodeLogin.value) {
      await auth.loginByEmailCode(
        { email: form.email.trim(), code: form.code.trim() },
        form.remember,
      )
    } else {
      await auth.loginQqEmail({ email: form.email.trim(), password: form.password }, form.remember)
    }

    if (auth.user?.role === 'admin') {
      await auth.logout()
      ElMessage.error('请切换到管理端登录')
      return
    }
    ElMessage.success('登录成功')
    await router.replace(resolveRedirect('/dashboard'))
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '登录失败，请检查账号和密码')
  } finally {
    loading.value = false
  }
}

function onForgot() {
  if (portal.value === 'admin') {
    ElMessageBox.alert('请联系管理员重置密码，或使用已注册邮箱重新注册。', '忘记密码', {
      confirmButtonText: '知道了',
    })
    return
  }
  openResetForm()
}

watch(
  () => route.query.portal,
  (value) => {
    const next: Portal = value === 'admin' ? 'admin' : 'user'
    if (portal.value !== next) {
      portal.value = next
      switchPortalMode(next)
    }
  },
)

onMounted(() => {
  reduceMotion.value = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  sessionId.value = makeSessionId()
  refreshClock()
  clockTimer = window.setInterval(refreshClock, 1000)
  void runTypewriter()
})

onUnmounted(() => {
  typeAborted = true
  if (clockTimer) window.clearInterval(clockTimer)
  if (typeTimer) window.clearTimeout(typeTimer)
  if (codeTimer) window.clearInterval(codeTimer)
})
</script>

<template>
  <div class="auth">
    <div class="auth-fx" aria-hidden="true">
      <span class="auth-fx-scan" />
      <span class="auth-fx-beam" />
      <span class="auth-fx-orb auth-fx-orb-a" />
      <span class="auth-fx-orb auth-fx-orb-b" />
      <span class="auth-fx-dot" />
      <span class="auth-fx-dot" />
      <span class="auth-fx-dot" />
      <span class="auth-fx-dot" />
    </div>

    <section class="auth-brand">
      <div class="auth-brand-top">
        <div class="auth-logo">
          <span class="mark">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 3l2 5.4L19.5 10 14 12l-2 5.5L10 12 4.5 10 10 8.4 12 3z" />
              <path d="M4 19.5h9" />
            </svg>
          </span>
          <span>CareerPilot AI<small>AI Career Copilot</small></span>
        </div>
        <div class="auth-status" aria-hidden="true">
          <i class="auth-status-dot" />
          <span>SYSTEM ONLINE</span>
        </div>
      </div>

      <div class="auth-copy">
        <span class="eyebrow">YOUR AI-POWERED CAREER COPILOT</span>
        <h1>
          <span>{{ typedLine1 }}</span><span v-if="!typedLine1 || (!typingDone && !typedPrefix)" class="type-caret" />
          <br />
          <span>{{ typedPrefix }}</span><em>{{ typedEm }}</em><span>{{ typedSuffix }}</span>
          <span v-if="typedPrefix && !typingDone" class="type-caret" />
        </h1>
        <p>
          从简历诊断到岗位匹配，从逐段优化到模拟面试，再到每一次投递的进度追踪。CareerPilot 不是聊天机器人，而是你求职全程的工作台。
        </p>
        <div class="auth-proof-wrap">
          <div class="auth-radar" aria-hidden="true">
            <span class="auth-radar-ring" />
            <span class="auth-radar-ring r2" />
            <span class="auth-radar-sweep" />
            <span class="auth-radar-blip" />
          </div>
          <div class="auth-proof">
            <div><b>12,846</b><span>正在使用的求职者</span></div>
            <div><b>86</b><span>平均简历提分 / 100</span></div>
            <div><b>3.2×</b><span>面试邀约提升（示例）</span></div>
          </div>
        </div>
      </div>

      <div class="auth-foot">
        <span>NODE CN-EAST · TLS 1.3 · LATENCY 18ms</span>
        <span>{{ clockText }} · {{ sessionId }}</span>
      </div>
    </section>

    <section class="auth-panel">
      <form class="auth-form" novalidate @submit.prevent="onSubmit">
        <span class="auth-hud tl" aria-hidden="true" />
        <span class="auth-hud tr" aria-hidden="true" />
        <span class="auth-hud bl" aria-hidden="true" />
        <span class="auth-hud br" aria-hidden="true" />

        <div class="auth-mobile-logo">
          <span class="brand-mark" style="width: 34px; height: 34px">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 3l2 5.4L19.5 10 14 12l-2 5.5L10 12 4.5 10 10 8.4 12 3z" />
              <path d="M4 19.5h9" />
            </svg>
          </span>
          <div class="brand-text"><b>CareerPilot AI</b><span>AI Career Copilot</span></div>
        </div>

        <div class="auth-gate" aria-hidden="true">
          <span>AUTH GATEWAY · {{ sessionId }}</span>
          <span>{{ clockText }}</span>
        </div>

        <h2>{{ cardTitle }}</h2>
        <p class="sub">{{ cardSub }}</p>

        <template v-if="showResetForm">
          <div class="login-mode-tabs" role="tablist">
            <button
              type="button"
              class="mode-tab"
              :class="{ active: outerTab === 'qq' }"
              @click="setOuterTab('qq')"
            >
              QQ 邮箱
            </button>
            <button
              type="button"
              class="mode-tab"
              :class="{ active: outerTab === 'phone' }"
              @click="setOuterTab('phone')"
            >
              手机号
            </button>
          </div>

          <div v-if="!isPhoneTab" class="field" :class="{ 'is-error': emailErr }">
            <label for="reset-email">QQ 邮箱</label>
            <div class="input-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
                <rect x="3" y="5.5" width="18" height="13" rx="2" />
                <path d="M3.6 7l8.4 6 8.4-6" />
              </svg>
              <input
                id="reset-email"
                v-model="form.email"
                class="input"
                type="email"
                placeholder="例如 123456@qq.com"
                autocomplete="username"
              />
            </div>
            <div v-if="emailErr" class="error-text">{{ emailErr }}</div>
          </div>

          <div v-else class="field" :class="{ 'is-error': phoneErr }">
            <label for="reset-phone">手机号</label>
            <div class="input-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
                <rect x="7" y="2.5" width="10" height="19" rx="2" />
                <path d="M11 18.5h2" />
              </svg>
              <input
                id="reset-phone"
                v-model="form.phone"
                class="input"
                type="tel"
                maxlength="11"
                placeholder="请输入手机号"
                autocomplete="tel"
              />
            </div>
            <div v-if="phoneErr" class="error-text">{{ phoneErr }}</div>
          </div>

          <div class="field" :class="{ 'is-error': codeErr }">
            <label for="reset-code">验证码</label>
            <div class="code-row">
              <div class="input-icon code-input">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
                  <rect x="3.5" y="6" width="17" height="12" rx="2" />
                  <path d="M8 12h8M8 15h5" />
                </svg>
                <input
                  id="reset-code"
                  v-model="form.code"
                  class="input"
                  type="text"
                  inputmode="numeric"
                  maxlength="6"
                  placeholder="6 位数字验证码"
                  autocomplete="one-time-code"
                />
              </div>
              <button
                class="btn btn-outline code-btn"
                type="button"
                :disabled="codeSending || codeCountdown > 0"
                @click="onSendCode"
              >
                {{ codeSending ? '发送中…' : codeBtnLabel }}
              </button>
            </div>
            <div v-if="codeErr" class="error-text">{{ codeErr }}</div>
          </div>

          <div class="field" :class="{ 'is-error': pwErr }">
            <label for="reset-password">新密码</label>
            <div class="input-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
                <rect x="4.5" y="10" width="15" height="10.5" rx="2" />
                <path d="M8 10V7.5a4 4 0 0 1 8 0V10" />
                <circle cx="12" cy="15.2" r="1.2" />
              </svg>
              <input
                id="reset-password"
                v-model="form.password"
                class="input"
                :type="showResetPwd ? 'text' : 'password'"
                placeholder="至少 8 位，包含字母与数字"
                autocomplete="new-password"
              />
              <button type="button" class="suffix pw-toggle" aria-label="显示密码" @click="showResetPwd = !showResetPwd">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" />
                  <circle cx="12" cy="12" r="3" />
                </svg>
              </button>
            </div>
            <div v-if="pwErr" class="error-text">{{ pwErr }}</div>
          </div>

          <div class="field" :class="{ 'is-error': pw2Err }">
            <label for="reset-password2">确认密码</label>
            <div class="input-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
                <rect x="4.5" y="10" width="15" height="10.5" rx="2" />
                <path d="M8 10V7.5a4 4 0 0 1 8 0V10" />
                <circle cx="12" cy="15.2" r="1.2" />
              </svg>
              <input
                id="reset-password2"
                v-model="form.password2"
                class="input"
                type="password"
                placeholder="再次输入新密码"
                autocomplete="new-password"
              />
            </div>
            <div v-if="pw2Err" class="error-text">{{ pw2Err }}</div>
          </div>

          <button class="btn btn-primary btn-lg btn-block" type="submit" :class="{ 'btn-loading': loading }" :disabled="loading">
            重置密码
          </button>
          <p class="tiny" style="margin-top: 14px; text-align: center">
            <a class="link" href="#" @click.prevent="backToLoginForm">返回登录</a>
          </p>
        </template>

        <template v-else>
          <div v-if="portal === 'user'" class="login-mode-tabs" role="tablist">
            <button
              type="button"
              class="mode-tab"
              :class="{ active: outerTab === 'qq' }"
              @click="setOuterTab('qq')"
            >
              QQ 邮箱
            </button>
            <button
              type="button"
              class="mode-tab"
              :class="{ active: outerTab === 'phone' }"
              @click="setOuterTab('phone')"
            >
              手机号
            </button>
          </div>

          <div v-if="!isPhoneTab" class="field" :class="{ 'is-error': emailErr }">
            <label for="email">{{ emailLabel }}</label>
            <div class="input-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
                <rect x="3" y="5.5" width="18" height="13" rx="2" />
                <path d="M3.6 7l8.4 6 8.4-6" />
              </svg>
              <input
                id="email"
                v-model="form.email"
                class="input"
                :type="portal === 'admin' ? 'text' : 'email'"
                :placeholder="emailPlaceholder"
                autocomplete="username"
              />
            </div>
            <div v-if="emailErr" class="error-text">{{ emailErr }}</div>
          </div>

          <div v-if="isPhoneTab" class="field" :class="{ 'is-error': phoneErr }">
            <label for="phone">手机号</label>
            <div class="input-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
                <rect x="7" y="2.5" width="10" height="19" rx="2" />
                <path d="M11 18.5h2" />
              </svg>
              <input
                id="phone"
                v-model="form.phone"
                class="input"
                type="tel"
                maxlength="11"
                placeholder="请输入手机号"
                autocomplete="tel"
              />
            </div>
            <div v-if="phoneErr" class="error-text">{{ phoneErr }}</div>
          </div>

          <div v-if="isCodeLogin" class="field" :class="{ 'is-error': codeErr }">
            <label for="code">验证码</label>
            <div class="code-row">
              <div class="input-icon code-input">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
                  <rect x="3.5" y="6" width="17" height="12" rx="2" />
                  <path d="M8 12h8M8 15h5" />
                </svg>
                <input
                  id="code"
                  v-model="form.code"
                  class="input"
                  type="text"
                  inputmode="numeric"
                  maxlength="6"
                  placeholder="6 位数字验证码"
                  autocomplete="one-time-code"
                />
              </div>
              <button
                class="btn btn-outline code-btn"
                type="button"
                :disabled="codeSending || codeCountdown > 0"
                @click="onSendCode"
              >
                {{ codeSending ? '发送中…' : codeBtnLabel }}
              </button>
            </div>
            <div v-if="codeErr" class="error-text">{{ codeErr }}</div>
          </div>

          <div v-if="!isCodeLogin" class="field" :class="{ 'is-error': pwErr }">
            <label for="password">密码</label>
            <div class="input-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
                <rect x="4.5" y="10" width="15" height="10.5" rx="2" />
                <path d="M8 10V7.5a4 4 0 0 1 8 0V10" />
                <circle cx="12" cy="15.2" r="1.2" />
              </svg>
              <input
                id="password"
                v-model="form.password"
                class="input"
                :type="showPwd ? 'text' : 'password'"
                placeholder="输入密码"
                autocomplete="current-password"
              />
              <button type="button" class="suffix pw-toggle" aria-label="显示密码" @click="showPwd = !showPwd">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" />
                  <circle cx="12" cy="12" r="3" />
                </svg>
              </button>
            </div>
            <div v-if="pwErr" class="error-text">{{ pwErr }}</div>
          </div>

          <p class="auth-method-switch tiny" :class="{ 'is-placeholder': portal === 'admin' }">
            <template v-if="portal === 'user'">
              <a
                v-if="!isCodeLogin"
                class="link"
                href="#"
                @click.prevent="setAuthMethod('code')"
              >使用验证码登录</a>
              <a
                v-else
                class="link"
                href="#"
                @click.prevent="setAuthMethod('password')"
              >使用密码登录</a>
            </template>
            <span v-else aria-hidden="true">使用验证码登录</span>
          </p>

          <div class="auth-alt">
            <label class="check">
              <input v-model="form.remember" type="checkbox" />
              <span>记住登录状态</span>
            </label>
            <a class="link" @click.prevent="onForgot">忘记密码？</a>
          </div>

          <button class="btn btn-primary btn-lg btn-block" type="submit" :class="{ 'btn-loading': loading }" :disabled="loading">
            登录
          </button>

          <div class="auth-split">切换登录门户</div>
          <div class="sso-row">
            <button class="btn btn-outline" type="button" :class="{ active: portal === 'user' }" @click="setPortal('user')">
              用户端
            </button>
            <button class="btn btn-outline" type="button" :class="{ active: portal === 'admin' }" @click="setPortal('admin')">
              管理端
            </button>
          </div>
          <p class="tiny faint" style="margin-top: 10px; line-height: 1.55">
            用户端：求职工作台 · 管理端：管理后台 · QQ 邮箱：可用
          </p>

          <p class="auth-legal">
            还没有账号？<router-link class="link" :to="registerLink">免费注册</router-link><br />
            登录即表示同意《用户协议》与《隐私政策》。
          </p>
        </template>
      </form>
    </section>
  </div>
</template>

<style scoped>
.auth-brand-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}
.auth-status {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 28px;
  padding: 0 10px;
  border-radius: 999px;
  border: 1px solid rgba(143, 176, 255, 0.28);
  background: rgba(8, 23, 51, 0.35);
  font-family: var(--mono, ui-monospace, monospace);
  font-size: 10px;
  letter-spacing: 0.14em;
  color: rgba(255, 255, 255, 0.72);
}
.auth-status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #5dffb0;
  box-shadow: 0 0 0 0 rgba(93, 255, 176, 0.45);
  animation: authPulse 2.2s ease-out infinite;
}
.auth-gate {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
  font-family: var(--mono, ui-monospace, monospace);
  font-size: 10px;
  letter-spacing: 0.12em;
  color: rgba(184, 207, 255, 0.72);
  text-transform: uppercase;
}
.auth-proof-wrap {
  position: relative;
  margin-top: 34px;
}
.auth-proof-wrap .auth-proof {
  margin-top: 0;
}
.auth-radar {
  position: absolute;
  right: -10px;
  top: -58px;
  width: 72px;
  height: 72px;
  border-radius: 50%;
  pointer-events: none;
  opacity: 0.85;
}
.auth-radar-ring {
  position: absolute;
  inset: 8px;
  border-radius: 50%;
  border: 1px solid rgba(143, 176, 255, 0.28);
}
.auth-radar-ring.r2 {
  inset: 18px;
  border-color: rgba(143, 176, 255, 0.18);
}
.auth-radar-sweep {
  position: absolute;
  inset: 8px;
  border-radius: 50%;
  background: conic-gradient(from 0deg, rgba(120, 180, 255, 0.35), transparent 35%);
  animation: authRadarSweep 3.6s linear infinite;
  will-change: transform;
  -webkit-mask: radial-gradient(farthest-side, transparent calc(100% - 1px), #000 calc(100% - 1px));
  mask: radial-gradient(farthest-side, transparent calc(100% - 1px), #000 calc(100% - 1px));
}
.auth-radar-blip {
  position: absolute;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #9ec0ff;
  top: 22px;
  right: 20px;
  box-shadow: 0 0 8px rgba(158, 192, 255, 0.8);
  animation: authTwinkle 2.8s ease-in-out infinite;
}
.type-caret {
  display: inline-block;
  width: 2px;
  height: 0.9em;
  margin-left: 3px;
  vertical-align: -2px;
  background: #8fb0ff;
  animation: authCaret 0.9s steps(1) infinite;
}
.auth-hud {
  position: absolute;
  width: 14px;
  height: 14px;
  pointer-events: none;
  z-index: 2;
  border-color: rgba(158, 192, 255, 0.7);
  border-style: solid;
}
.auth-hud.tl {
  top: 10px;
  left: 10px;
  border-width: 1.5px 0 0 1.5px;
}
.auth-hud.tr {
  top: 10px;
  right: 10px;
  border-width: 1.5px 1.5px 0 0;
}
.auth-hud.bl {
  bottom: 10px;
  left: 10px;
  border-width: 0 0 1.5px 1.5px;
}
.auth-hud.br {
  bottom: 10px;
  right: 10px;
  border-width: 0 1.5px 1.5px 0;
}
.login-mode-tabs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
  padding: 4px;
  margin: 0 0 10px;
  background: rgba(8, 23, 51, 0.4);
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 12px;
}
.mode-tab {
  height: 36px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: rgba(255, 255, 255, 0.55);
  font-weight: 600;
  font-size: 13px;
  cursor: pointer;
  padding: 0 4px;
}
.mode-tab.active {
  background: rgba(255, 255, 255, 0.14);
  color: #fff;
  box-shadow: none;
}
.auth-method-switch {
  margin: -4px 0 12px;
  text-align: right;
  min-height: 1.5em;
  line-height: 1.5;
}
.auth-method-switch.is-placeholder {
  visibility: hidden;
}
.code-row {
  display: flex;
  gap: 8px;
  align-items: stretch;
}
.code-input {
  flex: 1;
  min-width: 0;
}
.code-btn {
  flex: none;
  min-width: 112px;
  white-space: nowrap;
}
@keyframes authPulse {
  0% {
    box-shadow: 0 0 0 0 rgba(93, 255, 176, 0.45);
  }
  70% {
    box-shadow: 0 0 0 8px rgba(93, 255, 176, 0);
  }
  100% {
    box-shadow: 0 0 0 0 rgba(93, 255, 176, 0);
  }
}
@keyframes authRadarSweep {
  to {
    transform: rotate(360deg);
  }
}
@keyframes authCaret {
  50% {
    opacity: 0;
  }
}
@keyframes authTwinkle {
  0%,
  100% {
    opacity: 0.25;
  }
  50% {
    opacity: 1;
  }
}
@media (prefers-reduced-motion: reduce) {
  .auth-status-dot,
  .auth-radar-sweep,
  .auth-radar-blip,
  .type-caret {
    animation: none;
  }
}
</style>
