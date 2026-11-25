<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const loading = ref(false)
const form = reactive({
  email: 'admin@careerpilot.ai',
  password: 'admin123',
  remember: true,
})

async function onSubmit() {
  loading.value = true
  try {
    await auth.login({ email: form.email.trim(), password: form.password }, form.remember)
    if (auth.user?.role !== 'admin') {
      await auth.logout()
      ElMessage.error('该账号不是管理员')
      return
    }
    ElMessage.success('管理员登录成功')
    router.replace('/admin/overview')
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(detail || '登录失败')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="auth admin-auth">
    <section class="auth-panel" style="margin: 0 auto; max-width: 440px; padding: 48px 24px">
      <form class="auth-form" novalidate @submit.prevent="onSubmit">
        <h2>管理后台登录</h2>
        <p class="sub">CareerPilot Admin Console · 演示账号已预填</p>
        <div class="field">
          <label>管理员邮箱</label>
          <input v-model="form.email" class="input" type="email" autocomplete="username" />
        </div>
        <div class="field">
          <label>密码</label>
          <input v-model="form.password" class="input" type="password" autocomplete="current-password" />
        </div>
        <label class="check" style="margin-bottom: 14px">
          <input v-model="form.remember" type="checkbox" />
          <span>记住登录状态</span>
        </label>
        <button class="btn btn-primary btn-lg btn-block" type="submit" :disabled="loading">
          {{ loading ? '登录中…' : '进入后台' }}
        </button>
        <p class="tiny faint" style="margin-top: 14px">
          演示：admin@careerpilot.ai / admin123 ·
          <router-link class="link" to="/login">返回用户登录</router-link>
        </p>
      </form>
    </section>
  </div>
</template>
