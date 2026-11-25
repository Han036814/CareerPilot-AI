<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { setToken } from '@/utils/storage'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const message = ref('正在完成第三方登录…')

onMounted(async () => {
  const error = typeof route.query.error === 'string' ? route.query.error : ''
  const token = typeof route.query.token === 'string' ? route.query.token : ''
  const remember = route.query.remember !== '0'
  const provider = typeof route.query.provider === 'string' ? route.query.provider : ''

  if (error) {
    message.value = error
    ElMessage.error(error)
    setTimeout(() => router.replace('/login'), 1600)
    return
  }
  if (!token) {
    message.value = '未收到登录凭证，请重试'
    ElMessage.error(message.value)
    setTimeout(() => router.replace('/login'), 1600)
    return
  }

  try {
    setToken(token, remember)
    auth.token = token
    await auth.fetchMe()
    ElMessage.success(provider ? `${provider.toUpperCase()} 登录成功` : '登录成功')
    router.replace('/dashboard')
  } catch {
    message.value = '登录凭证无效，请重新授权'
    ElMessage.error(message.value)
    setTimeout(() => router.replace('/login'), 1600)
  }
})
</script>

<template>
  <div class="auth" style="display: grid; place-items: center; min-height: 100%">
    <div class="card card-pad" style="max-width: 420px; text-align: center">
      <h2 style="margin-bottom: 8px">第三方登录</h2>
      <p class="muted">{{ message }}</p>
    </div>
  </div>
</template>
