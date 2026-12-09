<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const loading = ref(false)
const showPwd = ref(false)

const errors = reactive({
  nickname: '',
  email: '',
  phone: '',
  password: '',
  password2: '',
  agree: '',
})

const form = reactive({
  nickname: '',
  email: '',
  phone: '',
  password: '',
  password2: '',
  agree: false,
})

const strength = computed(() => {
  const p = form.password
  let s = 0
  if (p.length >= 8) s++
  if (/[a-z]/.test(p) && /[A-Z]/.test(p)) s++
  else if (/[a-zA-Z]/.test(p)) s += 0.5
  if (/\d/.test(p)) s++
  if (/[^a-zA-Z0-9]/.test(p)) s++
  return Math.min(4, Math.round(s))
})

const strengthLabel = computed(() => ['强度', '弱', '一般', '较强', '强'][strength.value] || '强度')
const strengthPct = computed(() => `${(strength.value / 4) * 100}%`)
const loginLink = { path: '/login' }

function validate() {
  errors.nickname = ''
  errors.email = ''
  errors.phone = ''
  errors.password = ''
  errors.password2 = ''
  errors.agree = ''

  if (form.password.length < 8 || !/[a-zA-Z]/.test(form.password) || !/\d/.test(form.password)) {
    errors.password = '密码至少 8 位，且包含字母与数字'
  }
  if (form.password2 !== form.password) errors.password2 = '两次输入的密码不一致'

  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) {
    errors.email = '请输入有效的邮箱地址'
  }
  if (form.nickname.trim().length < 2 || form.nickname.trim().length > 16) {
    errors.nickname = '请输入 2-16 个字符的昵称'
  }
  if (!/^1\d{10}$/.test(form.phone.trim())) {
    errors.phone = '请输入 11 位大陆手机号'
  }
  if (!form.agree) errors.agree = '请先同意相关协议'
  return !Object.values(errors).some(Boolean)
}

async function onSubmit() {
  if (!validate()) return
  loading.value = true
  try {
    await auth.register(
      {
        nickname: form.nickname.trim(),
        email: form.email.trim(),
        phone: form.phone.trim(),
        password: form.password,
      },
      true,
    )
    ElMessage.success('注册成功')
    router.replace('/dashboard')
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '注册失败')
  } finally {
    loading.value = false
  }
}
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
      <div class="auth-logo">
        <span class="mark">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 3l2 5.4L19.5 10 14 12l-2 5.5L10 12 4.5 10 10 8.4 12 3z" />
            <path d="M4 19.5h9" />
          </svg>
        </span>
        <span>CareerPilot AI<small>AI Career Copilot</small></span>
      </div>

      <div class="auth-copy">
        <span class="eyebrow">START IN 60 SECONDS</span>
        <h1>先看清自己，<br />再决定投<em>哪些岗位</em>。</h1>
        <p>
          注册后上传一份简历，即可得到结构化解析、关键词缺口与可执行的修改建议。免费版即可完成第一次完整诊断。
        </p>
        <div class="auth-proof">
          <div><b>4 步</b><span>完成首次简历诊断</span></div>
          <div><b>12 项</b><span>技能与经历维度</span></div>
          <div><b>0 元</b><span>免费版长期可用</span></div>
        </div>
      </div>

      <div class="auth-foot">CareerPilot AI · 真实业务数据 · JWT 鉴权</div>
    </section>

    <section class="auth-panel">
      <form class="auth-form" novalidate @submit.prevent="onSubmit">
        <div class="auth-mobile-logo">
          <span class="brand-mark" style="width: 34px; height: 34px">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
              <path d="M12 3l2 5.4L19.5 10 14 12l-2 5.5L10 12 4.5 10 10 8.4 12 3z" />
              <path d="M4 19.5h9" />
            </svg>
          </span>
          <div class="brand-text"><b>CareerPilot AI</b><span>AI Career Copilot</span></div>
        </div>

        <h2>创建账号</h2>

        <div class="field" :class="{ 'is-error': errors.nickname }">
          <label for="nickname">昵称<span class="req">*</span></label>
          <div class="input-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="8" r="3.8" />
              <path d="M4.5 20.5a7.5 7.5 0 0 1 15 0" />
            </svg>
            <input id="nickname" v-model="form.nickname" class="input" placeholder="例如：张先生" autocomplete="nickname" />
          </div>
          <div v-if="errors.nickname" class="error-text">{{ errors.nickname }}</div>
        </div>

        <div class="field" :class="{ 'is-error': errors.email }">
          <label for="email">邮箱<span class="req">*</span></label>
          <div class="input-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
              <rect x="3" y="5.5" width="18" height="13" rx="2" />
              <path d="M3.6 7l8.4 6 8.4-6" />
            </svg>
            <input
              id="email"
              v-model="form.email"
              class="input"
              type="email"
              placeholder="you@example.com"
              autocomplete="username"
            />
          </div>
          <div v-if="errors.email" class="error-text">{{ errors.email }}</div>
        </div>

        <div class="field" :class="{ 'is-error': errors.phone }">
          <label for="phone">手机号<span class="req">*</span></label>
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
          <div v-if="errors.phone" class="error-text">{{ errors.phone }}</div>
        </div>

        <div class="field" :class="{ 'is-error': errors.password }">
          <label for="password">密码<span class="req">*</span></label>
          <div class="input-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
              <rect x="4.5" y="10" width="15" height="10.5" rx="2" />
              <path d="M8 10V7.5a4 4 0 0 1 8 0V10" />
              <circle cx="12" cy="15.2" r="1.2" />
            </svg>
            <input
              id="password"
              v-model="form.password"
              class="input"
              :type="showPwd ? 'text' : 'password'"
              placeholder="至少 8 位，包含字母与数字"
              autocomplete="new-password"
            />
            <button type="button" class="suffix pw-toggle" aria-label="显示密码" @click="showPwd = !showPwd">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
                <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" />
                <circle cx="12" cy="12" r="3" />
              </svg>
            </button>
          </div>
          <div class="row gap-6" style="margin-top: 2px">
            <div class="bar bar-sm" style="flex: 1"><i :style="{ width: strengthPct }" /></div>
            <span class="tiny faint">{{ strengthLabel }}</span>
          </div>
          <div v-if="errors.password" class="error-text">{{ errors.password }}</div>
        </div>

        <div class="field" :class="{ 'is-error': errors.password2 }">
          <label for="password2">确认密码<span class="req">*</span></label>
          <div class="input-icon">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7">
              <rect x="4.5" y="10" width="15" height="10.5" rx="2" />
              <path d="M8 10V7.5a4 4 0 0 1 8 0V10" />
              <path d="M9.5 15.5l1.8 1.8 3.4-3.6" />
            </svg>
            <input
              id="password2"
              v-model="form.password2"
              class="input"
              type="password"
              placeholder="再次输入密码"
              autocomplete="new-password"
            />
          </div>
          <div v-if="errors.password2" class="error-text">{{ errors.password2 }}</div>
        </div>

        <label class="check" style="margin: 6px 0 18px">
          <input v-model="form.agree" type="checkbox" />
          <span>我已阅读并同意《用户协议》、《隐私政策》与《AI 使用说明》</span>
        </label>
        <div v-if="errors.agree" class="error-text" style="margin: -12px 0 14px">{{ errors.agree }}</div>

        <button class="btn btn-primary btn-lg btn-block" type="submit" :class="{ 'btn-loading': loading }" :disabled="loading">
          注册并进入工作台
        </button>

        <p class="auth-legal">
          已有账号？<router-link class="link" :to="loginLink">去登录</router-link>
        </p>
      </form>
    </section>
  </div>
</template>
