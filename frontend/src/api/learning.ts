import request, { type ApiResponse } from '@/utils/request'

export interface LearningPath {
  id: number
  name: string
  job_id?: number | null
  resume_id?: number | null
  gap_analysis_id?: number | null
  start_date?: string | null
  end_date?: string | null
  daily_minutes: number
  intensity: string
  total_tasks: number
  completed_tasks: number
  progress_percent: number
  status: string
  plan_source: string
  disclaimer: string
  created_at: string
  updated_at: string
}

export interface LearningTask {
  id: number
  path_id: number
  title: string
  skill_name: string
  skill_canonical: string
  description?: string | null
  learning_goal?: string | null
  sort_order: number
  priority: string
  estimated_minutes: number
  actual_minutes: number
  completion_criteria?: string | null
  status: string
  notes?: string | null
  started_at?: string | null
  completed_at?: string | null
  depends_on_task_ids: number[]
  created_at: string
  updated_at: string
}

export interface LearningPathDetail extends LearningPath {
  tasks: LearningTask[]
  dependency_warnings: string[]
}

export interface LearningResource {
  id: number
  task_id?: number | null
  name: string
  resource_type: string
  category?: string | null
  url?: string | null
  description?: string | null
  source: string
  is_favorite: boolean
  created_at: string
  updated_at: string
}

export interface LearningOverview {
  total_minutes: number
  completed_tasks: number
  learning_tasks: number
  pending_tasks: number
  skipped_tasks: number
  active_paths: number
  completed_paths: number
  metric_notes: Record<string, string>
}

export interface LearningTrends {
  weekly_minutes: { week: string; value: number }[]
  task_completion_trend: { date: string; value: number }[]
  path_progress: { name: string; total: number; completed: number; progress: number }[]
}

export function listPathsApi() {
  return request.get<ApiResponse<LearningPath[]>>('/api/v1/learning/paths')
}

export function createPathApi(data: {
  resume_id: number
  job_id: number
  name?: string
  daily_minutes?: number
  intensity?: string
  gap_analysis_id?: number
}) {
  return request.post<ApiResponse<LearningPathDetail>>('/api/v1/learning/paths', data)
}

export function getPathApi(id: number) {
  return request.get<ApiResponse<LearningPathDetail>>(`/api/v1/learning/paths/${id}`)
}

export function pausePathApi(id: number) {
  return request.post<ApiResponse<LearningPath>>(`/api/v1/learning/paths/${id}/pause`)
}

export function resumePathApi(id: number) {
  return request.post<ApiResponse<LearningPath>>(`/api/v1/learning/paths/${id}/resume`)
}

export function replanPathApi(id: number) {
  return request.post<ApiResponse<LearningPathDetail>>(`/api/v1/learning/paths/${id}/replan`)
}

export function deletePathApi(id: number) {
  return request.delete<ApiResponse<{ message: string }>>(`/api/v1/learning/paths/${id}`)
}

export function getTaskApi(id: number) {
  return request.get<ApiResponse<LearningTask>>(`/api/v1/learning/tasks/${id}`)
}

export function startTaskApi(id: number) {
  return request.post<ApiResponse<LearningTask>>(`/api/v1/learning/tasks/${id}/start`)
}

export function completeTaskApi(id: number) {
  return request.post<ApiResponse<{ task: LearningTask; path: LearningPath; confirm_skill_hint: string }>>(
    `/api/v1/learning/tasks/${id}/complete`,
  )
}

export function skipTaskApi(id: number) {
  return request.post<ApiResponse<{ task: LearningTask; path: LearningPath; confirm_skill_hint: string }>>(
    `/api/v1/learning/tasks/${id}/skip`,
  )
}

export function addTaskRecordApi(
  id: number,
  data: { duration_minutes: number; notes?: string; outcome?: string; practice_url?: string },
) {
  return request.post(`/api/v1/learning/tasks/${id}/records`, data)
}

export function listResourcesApi() {
  return request.get<ApiResponse<LearningResource[]>>('/api/v1/learning/resources')
}

export function createResourceApi(data: Partial<LearningResource> & { name: string }) {
  return request.post<ApiResponse<LearningResource>>('/api/v1/learning/resources', data)
}

export function deleteResourceApi(id: number) {
  return request.delete(`/api/v1/learning/resources/${id}`)
}

export function learningOverviewApi() {
  return request.get<ApiResponse<LearningOverview>>('/api/v1/learning/analytics/overview')
}

export function learningTrendsApi() {
  return request.get<ApiResponse<LearningTrends>>('/api/v1/learning/analytics/trends')
}

export function learningProgressApi() {
  return request.get<ApiResponse<{ overview: LearningOverview; trends: LearningTrends; skills: Record<string, unknown> }>>(
    '/api/v1/learning/analytics/progress',
  )
}
