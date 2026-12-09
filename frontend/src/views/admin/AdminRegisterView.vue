<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { registerAdminApi } from '@/api/auth'

const router = useRouter()
const loading = ref(false)
const showPwd = ref(false)

const errors = reactive({
  email: '',
  password: '',
  password2: '',
})

const form = reactive({
  email: '',
  password: '',
  password2: '',
})

function validate() {
  errors.email = ''
  errors.password = ''
  errors.password2 = ''

  if (form.email.trim().length < 2 || form.email.trim().length > 64) {
    errors.email = '请输入 2-64 位账号'
  }
  if (form.password.length < 8 || !/[a-zA-Z]/.test(form.password) || !/\d/.test(form.password)) {
    errors.password = '密码至少 8 位，且包含字母与数字'
  }
  if (form.password2 !== form.password) {
    errors.password2 = '两次输入的密码不一致'
  }
  return !errors.email && !errors.password && !errors.password2
}

async function onSubmit() {
  if (!validate()) return
  loading.value = true
  try {
    await registerAdminApi({
      email: form.email.trim(),
      password: form.password,
    })
    ElMessage.success('管理员注册成功，请登录')
    await router.replace('/admin/login')
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '注册失败')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="console-auth">
    <div class="console-card">
      <div class="console-brand">
        <span class="console-mark" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 3l2 5.4L19.5 10 14 12l-2 5.5L10 12 4.5 10 10 8.4 12 3z" />
            <path d="M4 19.5h9" />
          </svg>
        </span>
        <div>
          <h1>CareerPilot Console</h1>
          <p>平台运营管理后台</p>
        </div>
      </div>

      <form class="console-form" novalidate @submit.prevent="onSubmit">
        <div class="field" :class="{ 'is-error': errors.email }">
          <label for="admin-reg-email">管理员账号</label>
          <input
            id="admin-reg-email"
            v-model="form.email"
            class="input"
            type="text"
            placeholder="请输入管理员账号"
            autocomplete="username"
          />
          <div v-if="errors.email" class="error-text">{{ errors.email }}</div>
        </div>

        <div class="field" :class="{ 'is-error': errors.password }">
          <label for="admin-reg-password">设置密码</label>
          <div class="pwd-wrap">
            <input
              id="admin-reg-password"
              v-model="form.password"
              class="input"
              :type="showPwd ? 'text' : 'password'"
              placeholder="至少 8 位，包含字母与数字"
              autocomplete="new-password"
            />
            <button class="pwd-toggle" type="button" @click="showPwd = !showPwd">
              {{ showPwd ? '隐藏' : '显示' }}
            </button>
          </div>
          <div v-if="errors.password" class="error-text">{{ errors.password }}</div>
        </div>

        <div class="field" :class="{ 'is-error': errors.password2 }">
          <label for="admin-reg-password2">确认密码</label>
          <input
            id="admin-reg-password2"
            v-model="form.password2"
            class="input"
            type="password"
            placeholder="再次输入密码"
            autocomplete="new-password"
          />
          <div v-if="errors.password2" class="error-text">{{ errors.password2 }}</div>
        </div>

        <button
          class="btn btn-primary btn-lg btn-block"
          type="submit"
          :class="{ 'btn-loading': loading }"
          :disabled="loading"
        >
          注册管理员
        </button>
      </form>

      <p class="console-foot">
        已有管理员账号？
        <router-link class="link" to="/admin/login">去登录</router-link>
      </p>
    </div>
  </div>
</template>

<style scoped>
.console-auth {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 32px 16px;
  background:
    radial-gradient(900px 480px at 18% 12%, rgba(80, 110, 160, 0.18), transparent 60%),
    radial-gradient(700px 420px at 88% 88%, rgba(40, 70, 110, 0.16), transparent 55%),
    linear-gradient(160deg, #0b1220 0%, #121a2b 48%, #0e1624 100%);
  color: rgba(255, 255, 255, 0.88);
}
.console-card {
  width: min(420px, 100%);
  padding: 32px 28px 24px;
  border-radius: 16px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  background: rgba(16, 24, 40, 0.92);
  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.35);
}
.console-brand {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 28px;
}
.console-mark {
  width: 42px;
  height: 42px;
  border-radius: 12px;
  display: grid;
  place-items: center;
  background: rgba(143, 176, 255, 0.16);
  border: 1px solid rgba(143, 176, 255, 0.28);
  flex: none;
}
.console-mark svg {
  width: 22px;
  height: 22px;
  color: #9fb7ff;
}
.console-brand h1 {
  margin: 0;
  font-size: 20px;
  font-weight: 650;
  letter-spacing: -0.02em;
  color: #fff;
}
.console-brand p {
  margin: 4px 0 0;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.55);
}
.console-form .field {
  margin-bottom: 16px;
}
.console-form label {
  display: block;
  margin-bottom: 6px;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.68);
}
.console-form .input {
  width: 100%;
  background: rgba(255, 255, 255, 0.04);
  border-color: rgba(255, 255, 255, 0.14);
  color: #fff;
}
.pwd-wrap {
  position: relative;
}
.pwd-wrap .input {
  padding-right: 64px;
}
.pwd-toggle {
  position: absolute;
  right: 10px;
  top: 50%;
  transform: translateY(-50%);
  border: 0;
  background: transparent;
  color: rgba(255, 255, 255, 0.55);
  font-size: 12px;
  cursor: pointer;
}
.console-foot {
  margin: 18px 0 0;
  text-align: center;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.6);
}
.console-foot .link {
  color: #9fb7ff;
}
</style>
