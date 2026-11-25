import request, { type ApiResponse } from '@/utils/request'

export interface AdminOverview {
  kpis: Record<string, number>
  trend: { labels: string[]; users: number[]; calls: number[] }
  plan_mix: { name: string; value: number }[]
  models: { name: string; calls: number; avgMs: number; cost: number; share: number }[]
  health: { api: string; model: string; queue: string; message: string }
  activity: { time: string; actor: string; action: string; target: string; status: string }[]
}

export interface AdminUser {
  id: number
  nickname: string
  email: string
  plan_code: string
  plan_name: string
  status: string
  is_active: boolean
  role: string
  resume_count: number
  call_count: number
  registered_at?: string | null
  last_active_at?: string | null
}

export interface AdminPlan {
  id: number
  code: string
  name: string
  price_month: number
  price_year: number
  price_label: string
  period_label: string
  quota: number
  resume_limit: number
  features: string[]
  status: string
  sort_order: number
  user_count: number
  updated_at?: string | null
}

export interface AiUsageItem {
  id: number
  request_id?: string | null
  user_label: string
  feature: string
  model: string
  tokens: number
  latency_ms: number
  cost: number
  status: string
  created_at: string
}

export interface AuditLogItem {
  id: number
  category: string
  actor: string
  action: string
  target?: string | null
  ip?: string | null
  device?: string | null
  status: string
  created_at: string
}

export interface FeedbackItem {
  id: number
  user_label: string
  feedback_type: string
  content: string
  rating?: number | null
  status: string
  reply?: string | null
  handled_by?: string | null
  handled_at?: string | null
  created_at: string
}

export function adminOverviewApi() {
  return request.get<ApiResponse<AdminOverview>>('/api/v1/admin/overview')
}

export function adminUsersApi(params?: Record<string, unknown>) {
  return request.get<ApiResponse<{ items: AdminUser[]; total: number; page: number; page_size: number }>>(
    '/api/v1/admin/users',
    { params },
  )
}

export function adminUserPatchApi(id: number, data: Record<string, unknown>) {
  return request.patch<ApiResponse<AdminUser>>(`/api/v1/admin/users/${id}`, data)
}

export function adminPlansApi() {
  return request.get<ApiResponse<AdminPlan[]>>('/api/v1/admin/plans')
}

export function adminPlanCreateApi(data: Record<string, unknown>) {
  return request.post<ApiResponse<AdminPlan>>('/api/v1/admin/plans', data)
}

export function adminPlanPatchApi(id: number, data: Record<string, unknown>) {
  return request.patch<ApiResponse<AdminPlan>>(`/api/v1/admin/plans/${id}`, data)
}

export function adminAiUsageApi(params?: Record<string, unknown>) {
  return request.get<
    ApiResponse<{ items: AiUsageItem[]; total: number; page: number; page_size: number; kpis: Record<string, number> }>
  >('/api/v1/admin/ai-usage', { params })
}

export function adminAiCostsApi() {
  return request.get<ApiResponse<{ by_model: { name: string; calls: number; cost: number }[]; total_cost: number; total_calls: number }>>(
    '/api/v1/admin/ai-usage/costs',
  )
}

export function adminAiLimitsApi() {
  return request.get<ApiResponse<Record<string, number>>>('/api/v1/admin/ai-limits')
}

export function adminAiLimitsPatchApi(data: Record<string, number>) {
  return request.patch<ApiResponse<Record<string, number>>>('/api/v1/admin/ai-limits', data)
}

export function adminLogsApi(params?: Record<string, unknown>) {
  return request.get<
    ApiResponse<{ items: AuditLogItem[]; total: number; page: number; page_size: number; risk_stats: Record<string, number> }>
  >('/api/v1/admin/logs', { params })
}

export function adminFeedbackApi(params?: Record<string, unknown>) {
  return request.get<ApiResponse<{ items: FeedbackItem[]; total: number; page: number; page_size: number }>>(
    '/api/v1/admin/feedback',
    { params },
  )
}

export function adminFeedbackPatchApi(id: number, data: Record<string, unknown>) {
  return request.patch<ApiResponse<FeedbackItem>>(`/api/v1/admin/feedback/${id}`, data)
}
