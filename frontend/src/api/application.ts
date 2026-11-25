import request, { type ApiResponse } from '@/utils/request'

export type ApplicationStatus =
  | 'pending'
  | 'applied'
  | 'screening'
  | 'written_test'
  | 'interviewing'
  | 'offered'
  | 'rejected'
  | 'withdrawn'

export interface ApplicationItem {
  id: number
  job_id?: number | null
  resume_id?: number | null
  company_name: string
  job_title: string
  location?: string | null
  salary_text?: string | null
  channel?: string | null
  apply_date?: string | null
  status: ApplicationStatus | string
  notes?: string | null
  created_at: string
  updated_at: string
}

export interface ApplicationListResponse {
  items: ApplicationItem[]
  total: number
  page: number
  page_size: number
}

export interface StatusHistoryItem {
  id: number
  application_id: number
  from_status?: string | null
  to_status: string
  note?: string | null
  created_at: string
}

export interface BoardColumn {
  status: string
  label: string
  items: ApplicationItem[]
}

export const STATUS_LABELS: Record<string, string> = {
  pending: '待投递',
  applied: '已投递',
  screening: '简历筛选中',
  written_test: '笔试中',
  interviewing: '面试中',
  offered: '已录用',
  rejected: '已拒绝',
  withdrawn: '已撤回',
}

export function listApplicationsApi(params?: Record<string, unknown>) {
  return request.get<ApiResponse<ApplicationListResponse>>('/api/v1/applications', { params })
}

export function getApplicationApi(id: number) {
  return request.get<ApiResponse<ApplicationItem>>(`/api/v1/applications/${id}`)
}

export function createApplicationApi(data: Partial<ApplicationItem> & { company_name: string; job_title: string }) {
  return request.post<ApiResponse<ApplicationItem>>('/api/v1/applications', data)
}

export function updateApplicationApi(id: number, data: Partial<ApplicationItem>) {
  return request.put<ApiResponse<ApplicationItem>>(`/api/v1/applications/${id}`, data)
}

export function deleteApplicationApi(id: number) {
  return request.delete<ApiResponse<{ message: string }>>(`/api/v1/applications/${id}`)
}

export function patchApplicationStatusApi(id: number, status: string, note?: string) {
  return request.patch<ApiResponse<ApplicationItem>>(`/api/v1/applications/${id}/status`, { status, note })
}

export function applicationHistoryApi(id: number) {
  return request.get<ApiResponse<StatusHistoryItem[]>>(`/api/v1/applications/${id}/history`)
}

export function applicationBoardApi() {
  return request.get<ApiResponse<BoardColumn[]>>('/api/v1/applications/board')
}
