import request, { type ApiResponse } from '@/utils/request'

export interface SkillItem {
  id: number
  skill_name: string
  skill_canonical: string
  category: string
  category_label: string
  status: string
  status_label: string
  source: string
  resume_id?: number | null
  job_id?: number | null
  note?: string | null
  created_at: string
  updated_at: string
}

export interface SkillOverview {
  total: number
  evidenced_count: number
  confirmed_count: number
  learning_count: number
  to_learn_count: number
  insufficient_count: number
  category_distribution: { name: string; category: string; value: number }[]
  recent_learning: SkillItem[]
  metric_notes: Record<string, string>
}

export interface GapAnalysisOut {
  id: number
  resume_id: number
  job_id: number
  match_id?: number | null
  algorithm_note: string
  created_at: string
  result: {
    evidenced: PrioritizedSkill[]
    to_improve: PrioritizedSkill[]
    insufficient: PrioritizedSkill[]
    user_confirmed: PrioritizedSkill[]
    learning_suggestions: string[]
    match_id?: number | null
    match_total_score?: number | null
    match_algorithm_version?: string | null
    disclaimer: string
  }
}

export interface PrioritizedSkill {
  skill: string
  canonical: string
  category_bucket: string
  status: string
  priority: string
  priority_reason: string
  why_learn: string
  source_jobs: string[]
  note: string
}

export function listSkillsApi(params?: Record<string, string>) {
  return request.get<ApiResponse<SkillItem[]>>('/api/v1/skills', { params })
}

export function createSkillApi(data: { skill_name: string; category?: string; status?: string; note?: string }) {
  return request.post<ApiResponse<SkillItem>>('/api/v1/skills', data)
}

export function updateSkillApi(id: number, data: Record<string, unknown>) {
  return request.put<ApiResponse<SkillItem>>(`/api/v1/skills/${id}`, data)
}

export function deleteSkillApi(id: number) {
  return request.delete<ApiResponse<{ message: string }>>(`/api/v1/skills/${id}`)
}

export function confirmSkillApi(id: number, note?: string) {
  return request.post<ApiResponse<SkillItem>>(`/api/v1/skills/${id}/confirm`, { note })
}

export function skillsOverviewApi() {
  return request.get<ApiResponse<SkillOverview>>('/api/v1/skills/overview')
}

export function syncSkillsFromResumeApi(resume_id: number) {
  return request.post<ApiResponse<{ created: number; updated: number; skipped: number; message: string }>>(
    '/api/v1/skills/sync-from-resume',
    { resume_id },
  )
}

export function createGapAnalysisApi(data: { resume_id: number; job_id: number; match_id?: number }) {
  return request.post<ApiResponse<GapAnalysisOut>>('/api/v1/skills/gap-analysis', data)
}

export function getGapAnalysisApi(id: number) {
  return request.get<ApiResponse<GapAnalysisOut>>(`/api/v1/skills/gap-analysis/${id}`)
}
