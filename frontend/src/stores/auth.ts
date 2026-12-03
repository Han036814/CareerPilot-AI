import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import {
  changePasswordApi,
  fetchMeApi,
  loginApi,
  loginByEmailCodeApi,
  loginByPhoneApi,
  loginBySmsCodeApi,
  loginQqEmailApi,
  logoutApi,
  registerApi,
  resetPasswordApi,
  resetPasswordByPhoneApi,
  sendEmailCodeApi,
  sendSmsCodeApi,
  updateProfileApi,
  type UserInfo,
} from '@/api/auth'
import { clearToken, getToken, setToken } from '@/utils/storage'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string | null>(getToken())
  const user = ref<UserInfo | null>(null)
  const bootstrapped = ref(false)

  const isAuthenticated = computed(() => !!token.value)
  const isAdmin = computed(() => user.value?.role === 'admin')
  const displayName = computed(() => user.value?.nickname || '用户')
  const initial = computed(() => (displayName.value.trim().charAt(0) || 'U').toUpperCase())

  async function applyToken(accessToken: string, remember: boolean) {
    token.value = accessToken
    setToken(accessToken, remember)
    await fetchMe()
  }

  async function register(
    payload: { email: string; password: string; nickname: string; phone: string },
    remember = true,
  ) {
    const { data } = await registerApi(payload)
    await applyToken(data.data.access_token, remember)
    return data.data
  }

  async function login(payload: { email: string; password: string }, remember = true) {
    const { data } = await loginApi(payload)
    await applyToken(data.data.access_token, remember)
    return data.data
  }

  async function loginQqEmail(payload: { email: string; password: string }, remember = true) {
    const { data } = await loginQqEmailApi(payload)
    await applyToken(data.data.access_token, remember)
    return data.data
  }

  async function loginByPhone(payload: { phone: string; password: string }, remember = true) {
    const { data } = await loginByPhoneApi(payload)
    await applyToken(data.data.access_token, remember)
    return data.data
  }

  async function sendEmailCode(payload: { email: string; purpose?: 'login' | 'reset' }) {
    const { data } = await sendEmailCodeApi(payload)
    return data.data
  }

  async function resetPassword(payload: { email: string; code: string; new_password: string }) {
    const { data } = await resetPasswordApi(payload)
    return data.data
  }

  async function resetPasswordByPhone(payload: {
    phone: string
    code: string
    new_password: string
  }) {
    const { data } = await resetPasswordByPhoneApi(payload)
    return data.data
  }

  async function loginByEmailCode(payload: { email: string; code: string }, remember = true) {
    const { data } = await loginByEmailCodeApi(payload)
    await applyToken(data.data.access_token, remember)
    return data.data
  }

  async function sendSmsCode(payload: { phone: string; purpose?: 'login' | 'reset' }) {
    const { data } = await sendSmsCodeApi(payload)
    return data.data
  }

  async function loginBySmsCode(payload: { phone: string; code: string }, remember = true) {
    const { data } = await loginBySmsCodeApi(payload)
    await applyToken(data.data.access_token, remember)
    return data.data
  }

  async function fetchMe() {
    if (!token.value) {
      user.value = null
      return null
    }
    const { data } = await fetchMeApi()
    user.value = data.data
    return data.data
  }

  async function bootstrap() {
    if (bootstrapped.value) return
    try {
      if (token.value) {
        await fetchMe()
      }
    } catch {
      token.value = null
      user.value = null
      clearToken()
    } finally {
      bootstrapped.value = true
    }
  }

  async function updateProfile(payload: Record<string, unknown>) {
    const { data } = await updateProfileApi(payload)
    user.value = data.data
    return data.data
  }

  async function changePassword(payload: { old_password: string; new_password: string }) {
    await changePasswordApi(payload)
  }

  async function logout() {
    try {
      if (token.value) await logoutApi()
    } catch {
      // ignore network errors on logout
    } finally {
      token.value = null
      user.value = null
      clearToken()
    }
  }

  return {
    token,
    user,
    bootstrapped,
    isAuthenticated,
    isAdmin,
    displayName,
    initial,
    register,
    login,
    loginQqEmail,
    loginByPhone,
    sendEmailCode,
    loginByEmailCode,
    resetPassword,
    resetPasswordByPhone,
    sendSmsCode,
    loginBySmsCode,
    fetchMe,
    bootstrap,
    updateProfile,
    changePassword,
    logout,
  }
})
