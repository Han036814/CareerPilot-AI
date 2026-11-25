<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { oauthProvidersApi, oauthStartUrl, type OAuthProvidersPayload } from '@/api/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const loading = ref(false)
const showPwd = ref(false)
const emailErr = ref('')
const pwErr = ref('')
const mode = ref<'qq_email' | 'email'>('qq_email')
const providers = ref<OAuthProvidersPayload | null>(null)
const oauthLoading = ref<'wechat' | 'qq' | null>(null)

function fillDemo() {
  mode.value = 'qq_email'
  form.email = 'zhang.yuhang@qq.com'
  form.password = 'careerpilot'
  emailErr.value = ''
  pwErr.value = ''
  ElMessage.success('已填入演示账号')
}

const form = reactive({
  email: 'zhang.yuhang@qq.com',
  password: 'careerpilot',
  remember: true,
})

const emailLabel = computed(() => (mode.value === 'qq_email' ? 'QQ 邮箱' : '邮箱'))
const emailPlaceholder = computed(() => (mode.value === 'qq_email' ? '例如 123456@qq.com' : 'you@example.com'))
const submitLabel = computed(() => (mode.value === 'qq_email' ? 'QQ 邮箱登录' : '登录'))

function isQqEmail(email: string) {
  const e = email.trim().toLowerCase()
  return e.endsWith('@qq.com') || e.endsWith('@foxmail.com')
}

function validate() {
  emailErr.value = ''
  pwErr.value = ''
  const email = form.email.trim()
  const emailOk = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)
  if (!emailOk) emailErr.value = '请输入有效的邮箱地址'
  else if (mode.value === 'qq_email' && !isQqEmail(email)) {
    emailErr.value = 'QQ 邮箱登录仅支持 @qq.com 或 @foxmail.com'
  }
  if (form.password.length < 6) pwErr.value = '密码至少 6 位'
  return !emailErr.value && !pwErr.value
}

async function onSubmit() {
  if (!validate()) return
  loading.value = true
  try {
    if (mode.value === 'qq_email') {
      await auth.loginQqEmail({ email: form.email.trim(), password: form.password }, form.remember)
    } else {
      await auth.login({ email: form.email.trim(), password: form.password }, form.remember)
    }
    ElMessage.success('登录成功')
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/dashboard'
    router.replace(redirect)
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(detail || '登录失败，请检查邮箱和密码')
  } finally {
    loading.value = false
  }
}

function onForgot() {
  ElMessageBox.alert(
    mode.value === 'qq_email'
      ? '请使用已在本平台注册的 QQ 邮箱账号。若忘记密码，可重新注册或联系管理员重置。'
      : '请联系管理员重置密码，或使用已注册邮箱重新注册。',
    '忘记密码',
    { confirmButtonText: '知道了' },
  )
}

async function onOAuth(provider: 'wechat' | 'qq') {
  const status = providers.value?.[provider]
  if (status && !status.configured) {
    ElMessage.warning(status.message || '该登录方式暂不可用')
    return
  }
  oauthLoading.value = provider
  try {
    window.location.href = oauthStartUrl(provider, form.remember)
  } catch {
    oauthLoading.value = null
    ElMessage.error('无法发起授权，请稍后重试')
  }
}

onMounted(async () => {
  try {
    const { data } = await oauthProvidersApi()
    providers.value = data.data
  } catch {
    providers.value = null
  }
})
</script>

<template>
  <div class="auth">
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
        <span class="eyebrow">YOUR AI-POWERED CAREER COPILOT</span>
        <h1>把求职这件事，<br />交给一套<em>可执行的系统</em>。</h1>
        <p>
          从简历诊断到岗位匹配，从逐段优化到模拟面试，再到每一次投递的进度追踪。CareerPilot 不是聊天机器人，而是你求职全程的工作台。
        </p>
        <div class="auth-proof">
          <div><b>12,846</b><span>正在使用的求职者</span></div>
          <div><b>86</b><span>平均简历提分 / 100</span></div>
          <div><b>3.2×</b><span>面试邀约提升（示例）</span></div>
        </div>
      </div>

      <div class="auth-foot">CareerPilot AI · 支持微信 / QQ / QQ 邮箱登录</div>
    </section>

    <section class="auth-panel">
      <form class="auth-form" novalidate @submit.prevent="onSubmit">
        <div class="auth-mobile-logo">
          <span class="brand-mark" style="width: 34px; height: 34px">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 3l2 5.4L19.5 10 14 12l-2 5.5L10 12 4.5 10 10 8.4 12 3z" />
              <path d="M4 19.5h9" />
            </svg>
          </span>
          <div class="brand-text"><b>CareerPilot AI</b><span>AI Career Copilot</span></div>
        </div>

        <h2>欢迎回来</h2>
        <p class="sub">选择登录方式。微信与 QQ 走官方 OAuth；QQ 邮箱使用本站账号密码。</p>

        <div class="login-mode-tabs" role="tablist">
          <button type="button" class="mode-tab" :class="{ active: mode === 'qq_email' }" @click="mode = 'qq_email'">
            QQ 邮箱
          </button>
          <button type="button" class="mode-tab" :class="{ active: mode === 'email' }" @click="mode = 'email'">
            其他邮箱
          </button>
        </div>

        <div class="auth-note">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round">
            <circle cx="12" cy="12" r="9" />
            <path d="M12 11v5.5" />
            <circle cx="12" cy="8" r=".9" fill="currentColor" stroke="none" />
          </svg>
          <div>
            <template v-if="mode === 'qq_email'">
              <b>演示账号：</b>zhang.yuhang@qq.com / careerpilot（已预填）。
              微信 / QQ 未配置 AppID 时点击也会进入该账号。
              <a class="link" href="#" @click.prevent="fillDemo">重新填入</a>
            </template>
            <template v-else>
              <b>邮箱登录：</b>演示账号 zhang.yuhang@qq.com / careerpilot 也可用此方式。
              微信 / QQ 未配置 AppID 时走演示登录。
              <a class="link" href="#" @click.prevent="fillDemo">填入演示账号</a>
            </template>
          </div>
        </div>

        <div class="field" :class="{ 'is-error': emailErr }">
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
              type="email"
              :placeholder="emailPlaceholder"
              autocomplete="email"
            />
          </div>
          <div v-if="emailErr" class="error-text">{{ emailErr }}</div>
        </div>

        <div class="field" :class="{ 'is-error': pwErr }">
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

        <div class="auth-alt">
          <label class="check">
            <input v-model="form.remember" type="checkbox" />
            <span>记住登录状态</span>
          </label>
          <a class="link" @click.prevent="onForgot">忘记密码？</a>
        </div>

        <button class="btn btn-primary btn-lg btn-block" type="submit" :class="{ 'btn-loading': loading }" :disabled="loading">
          {{ submitLabel }}
        </button>

        <div class="auth-split">或使用以下方式</div>
        <div class="sso-row">
          <button
            class="btn btn-outline"
            type="button"
            :disabled="oauthLoading === 'wechat'"
            :title="providers?.wechat?.message"
            @click="onOAuth('wechat')"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
              <path d="M9 4.5c-3.6 0-6.5 2.4-6.5 5.4 0 1.7 1 3.2 2.5 4.2L4.5 17l2.6-1.3c.6.3 1.2.5 1.9.6" />
              <path d="M15 9.5c-3 0-5.5 2-5.5 4.6s2.5 4.6 5.5 4.6c.6 0 1.2-.1 1.7-.2l2.3 1.1-.5-2c1.2-.8 2-2.1 2-3.5 0-2.6-2.4-4.6-5.5-4.6z" />
            </svg>
            {{ oauthLoading === 'wechat' ? '跳转中…' : '微信' }}
            <span v-if="providers?.wechat?.demo" class="sso-badge">演示</span>
            <span v-else-if="providers && !providers.wechat.configured" class="sso-badge">待配置</span>
          </button>
          <button
            class="btn btn-outline"
            type="button"
            :disabled="oauthLoading === 'qq'"
            :title="providers?.qq?.message"
            @click="onOAuth('qq')"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="12" r="9" />
              <path d="M8.5 14.5c.8 1.4 2.1 2.3 3.5 2.3s2.7-.9 3.5-2.3" />
              <circle cx="9.2" cy="10.2" r="1" fill="currentColor" stroke="none" />
              <circle cx="14.8" cy="10.2" r="1" fill="currentColor" stroke="none" />
            </svg>
            {{ oauthLoading === 'qq' ? '跳转中…' : 'QQ' }}
            <span v-if="providers?.qq?.demo" class="sso-badge">演示</span>
            <span v-else-if="providers && !providers.qq.configured" class="sso-badge">待配置</span>
          </button>
        </div>
        <p v-if="providers" class="tiny faint" style="margin-top: 10px; line-height: 1.55">
          微信：{{ providers.wechat.demo ? '演示登录' : providers.wechat.configured ? '已就绪' : '未配置' }} ·
          QQ：{{ providers.qq.demo ? '演示登录' : providers.qq.configured ? '已就绪' : '未配置' }} ·
          QQ 邮箱：可用
        </p>

        <p class="auth-legal">
          还没有账号？<router-link class="link" to="/register">免费注册</router-link><br />
          登录即表示同意《用户协议》与《隐私政策》。
        </p>
      </form>
    </section>
  </div>
</template>

<style scoped>
.login-mode-tabs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
  padding: 4px;
  margin: 0 0 16px;
  background: #eef2f9;
  border-radius: 12px;
}
.mode-tab {
  height: 36px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: var(--muted);
  font-weight: 600;
  cursor: pointer;
}
.mode-tab.active {
  background: #fff;
  color: var(--ink);
  box-shadow: var(--shadow-xs);
}
.sso-badge {
  margin-left: 4px;
  font-size: 10px;
  color: var(--amber);
  background: var(--amber-wash);
  border-radius: 999px;
  padding: 1px 6px;
}
</style>
