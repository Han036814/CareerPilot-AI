import request, { type ApiResponse } from '@/utils/request'

export interface DimensionScore {
  key: string
  label: string
  score: number
  max_score: number
  weight: number
  weighted_score: number
  summary: string
  evidence: string[]
  gaps: string[]
  status: string
}

export interface SkillEvidence {
  skill: string
  canonical: string
  matched: boolean
  sources: string[]
  note: string
}

export interface SkillGapReport {
  required_total: number
  evidenced_count: number
  missing_count: number
  coverage_rate: number
  possessed: SkillEvidence[]
  missing_required: SkillEvidence[]
  nice_to_have_covered: SkillEvidence[]
  nice_to_have_missing: SkillEvidence[]
  needs_manual_confirm: SkillEvidence[]
  learning_suggestions: string[]
  disclaimer: string
}

export interface MatchReport {
  total_score: number
  match_level: string
  dimensions: DimensionScore[]
  matched_skills: string[]
  missing_skills: string[]
  advantages: string[]
  disadvantages: string[]
  suggestions: string[]
  skill_gap: SkillGapReport
  algorithm_version: string
  weights: Record<string, number>
  disclaimer: string
}

export interface MatchRecord {
  id: number
  resume_id: number
  job_id: number
  resume_title: string
  job_title: string
  company_name: string
  total_score: number
  match_level: string
  algorithm_version: string
  created_at: string
}

export interface MatchDetail extends MatchRecord {
  report: MatchReport
  weights: Record<string, number>
  resume_snapshot?: Record<string, unknown> | null
  job_snapshot?: Record<string, unknown> | null
}

export interface MatchListResponse {
  items: MatchRecord[]
  total: number
  page: number
  page_size: number
}

export function createMatchApi(data: { resume_id: number; job_id: number }) {
  return request.post<ApiResponse<MatchDetail>>('/api/v1/matching', data)
}

export function listMatchesApi(params?: { page?: number; page_size?: number }) {
  return request.get<ApiResponse<MatchListResponse>>('/api/v1/matching', { params })
}

export function getMatchApi(id: number) {
  return request.get<ApiResponse<MatchDetail>>(`/api/v1/matching/${id}`)
}

export function deleteMatchApi(id: number) {
  return request.delete<ApiResponse<{ message: string }>>(`/api/v1/matching/${id}`)
}

export function getSkillGapsApi(id: number) {
  return request.get<ApiResponse<SkillGapReport>>(`/api/v1/matching/${id}/skill-gaps`)
}
