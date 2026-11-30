import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { ElMessage } from 'element-plus'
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
      if (router.currentRoute.value.path !== '/login') {
        ElMessage.error('登录已失效，请重新登录')
        const fullPath = router.currentRoute.value.fullPath
        const isAdmin = fullPath.startsWith('/admin')
        router.replace({
          path: '/login',
          query: isAdmin
            ? { portal: 'admin', redirect: fullPath }
            : { redirect: fullPath },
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
