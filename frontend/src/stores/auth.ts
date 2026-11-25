import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import {
  changePasswordApi,
  fetchMeApi,
  loginApi,
  loginQqEmailApi,
  logoutApi,
  registerApi,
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

  async function register(payload: { email: string; password: string; nickname: string }, remember = true) {
    const { data } = await registerApi(payload)
    token.value = data.data.access_token
    setToken(data.data.access_token, remember)
    await fetchMe()
    return data.data
  }

  async function login(payload: { email: string; password: string }, remember = true) {
    const { data } = await loginApi(payload)
    token.value = data.data.access_token
    setToken(data.data.access_token, remember)
    await fetchMe()
    return data.data
  }

  async function loginQqEmail(payload: { email: string; password: string }, remember = true) {
    const { data } = await loginQqEmailApi(payload)
    token.value = data.data.access_token
    setToken(data.data.access_token, remember)
    await fetchMe()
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
    fetchMe,
    bootstrap,
    updateProfile,
    changePassword,
    logout,
  }
})
