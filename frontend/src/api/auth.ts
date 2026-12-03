import request, { type ApiResponse } from '@/utils/request'

export interface UserBrief {
  id: number
  email: string
  nickname: string
  role: string
  avatar_url?: string | null
}

export interface UserProfile {
  real_name?: string | null
  phone?: string | null
  gender?: string | null
  city?: string | null
  education?: string | null
  years_of_experience?: number | null
  target_position?: string | null
  target_city?: string | null
  expected_salary?: string | null
  bio?: string | null
}

export interface UserInfo extends UserBrief {
  is_active: boolean
  created_at: string
  profile?: UserProfile | null
}

export interface TokenPayload {
  access_token: string
  token_type: string
  user: UserBrief
}

export function registerApi(data: {
  email: string
  password: string
  nickname: string
  phone: string
}) {
  return request.post<ApiResponse<TokenPayload>>('/api/v1/auth/register', data)
}

export function registerAdminApi(data: {
  email: string
  password: string
  invite_code: string
}) {
  return request.post<ApiResponse<TokenPayload>>('/api/v1/auth/register/admin', data)
}

export function loginApi(data: { email: string; password: string }) {
  return request.post<ApiResponse<TokenPayload>>('/api/v1/auth/login', data)
}

export function loginQqEmailApi(data: { email: string; password: string }) {
  return request.post<ApiResponse<TokenPayload>>('/api/v1/auth/login/qq-email', data)
}

export function loginByPhoneApi(data: { phone: string; password: string }) {
  return request.post<ApiResponse<TokenPayload>>('/api/v1/auth/login/phone', data)
}

export function sendEmailCodeApi(data: { email: string; purpose?: 'login' | 'reset' }) {
  return request.post<ApiResponse<{ message: string }>>('/api/v1/auth/email-code/send', data)
}

export function loginByEmailCodeApi(data: { email: string; code: string }) {
  return request.post<ApiResponse<TokenPayload>>('/api/v1/auth/login/email-code', data)
}

export function resetPasswordApi(data: { email: string; code: string; new_password: string }) {
  return request.post<ApiResponse<{ message: string }>>('/api/v1/auth/password/reset', data)
}

export function resetPasswordByPhoneApi(data: {
  phone: string
  code: string
  new_password: string
}) {
  return request.post<ApiResponse<{ message: string }>>('/api/v1/auth/password/reset/phone', data)
}

export function sendSmsCodeApi(data: { phone: string; purpose?: 'login' | 'reset' }) {
  return request.post<ApiResponse<{ message: string }>>('/api/v1/auth/sms-code/send', data)
}

export function loginBySmsCodeApi(data: { phone: string; code: string }) {
  return request.post<ApiResponse<TokenPayload>>('/api/v1/auth/login/sms-code', data)
}

export interface OAuthProviderStatus {
  configured: boolean
  demo?: boolean
  label: string
  message: string
}

export interface OAuthProvidersPayload {
  wechat: OAuthProviderStatus
  qq: OAuthProviderStatus
  qq_email: OAuthProviderStatus
  frontend_callback: string
  demo_mode?: boolean
  demo_email?: string | null
}

export function oauthProvidersApi() {
  return request.get<ApiResponse<OAuthProvidersPayload>>('/api/v1/auth/oauth/providers')
}

export function oauthStartUrl(provider: 'wechat' | 'qq', remember = true) {
  const base = import.meta.env.VITE_API_BASE || ''
  const q = new URLSearchParams({
    remember: remember ? '1' : '0',
    redirect: 'true',
  })
  return `${base}/api/v1/auth/oauth/${provider}/start?${q.toString()}`
}

export function fetchMeApi() {
  return request.get<ApiResponse<UserInfo>>('/api/v1/auth/me')
}

export function logoutApi() {
  return request.post<ApiResponse<{ message: string }>>('/api/v1/auth/logout')
}

export function updateProfileApi(data: Record<string, unknown>) {
  return request.put<ApiResponse<UserInfo>>('/api/v1/users/me', data)
}

export function changePasswordApi(data: { old_password: string; new_password: string }) {
  return request.post<ApiResponse<{ message: string }>>('/api/v1/users/me/password', data)
}
