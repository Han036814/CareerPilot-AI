import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { markApiResult } from '@/utils/health'
import { clearToken, getToken } from '@/utils/storage'
import router from '@/router'

export interface ApiResponse<T = unknown> {
  code: number
  message: string
  data: T
}

const request = axios.create({
  baseURL: '/',
  timeout: 75000,
})

let quotaPromptOpen = false

request.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = getToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

request.interceptors.response.use(
  (response) => {
    markApiResult(true)
    return response
  },
  (error: AxiosError<ApiResponse | { detail?: string }>) => {
    const status = error.response?.status
    const data = error.response?.data
    let message = '网络异常，请稍后重试'

    if (data && typeof data === 'object') {
      if ('detail' in data && data.detail) {
        message = typeof data.detail === 'string' ? data.detail : '请求失败'
      } else if ('message' in data && data.message) {
        message = data.message
      }
    }

    if (status === 401) {
      clearToken()
      const path = router.currentRoute.value.path
      const fullPath = router.currentRoute.value.fullPath
      const onAuthPage =
        path === '/login' ||
        path === '/register' ||
        path === '/admin/login' ||
        path === '/admin/register'
      if (!onAuthPage) {
        ElMessage.error('登录已失效，请重新登录')
        if (path.startsWith('/admin')) {
          router.replace({ path: '/admin/login', query: { redirect: fullPath } })
        } else {
          router.replace({ path: '/login', query: { redirect: fullPath } })
        }
      }
    } else if (status === 403 && typeof message === 'string' && message.includes('额度')) {
      if (!quotaPromptOpen && router.currentRoute.value.path !== '/membership') {
        quotaPromptOpen = true
        ElMessageBox.confirm(message, 'AI 额度不足', {
          confirmButtonText: '前往会员中心升级',
          cancelButtonText: '取消',
          type: 'warning',
        })
          .then(() => {
            router.push('/membership')
          })
          .catch(() => undefined)
          .finally(() => {
            quotaPromptOpen = false
          })
      }
    } else if (status !== 422) {
      ElMessage.error(message)
    }

    markApiResult(!!error.response && (error.response.status ?? 0) < 500)
    return Promise.reject(error)
  },
)

export default request
