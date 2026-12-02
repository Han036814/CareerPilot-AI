import request, { type ApiResponse } from '@/utils/request'
import type { ResumeStructuredContent } from '@/api/resume'

export interface SectionSuggestion {
  section: string
  title: string
  original: string
  suggestion: string
  candidate: string
  rules_applied: string[]
  warnings: string[]
}

export interface OptimizationOut {
  id: number
  resume_id: number
  job_id: number
  match_id?: number | null
  status: string
  method: string
  focus?: string | null
  original_content: ResumeStructuredContent
  suggestions: SectionSuggestion[]
  optimized_content: ResumeStructuredContent
  applied_version_number?: number | null
  disclaimer: string
  created_at: string
  updated_at: string
}

export function createOptimizationApi(
  resumeId: number,
  data: { job_id: number; match_id?: number | null; focus?: string | null },
) {
  return request.post<ApiResponse<OptimizationOut>>(`/api/v1/resumes/${resumeId}/optimization`, data)
}

export function listOptimizationsApi(resumeId: number) {
  return request.get<ApiResponse<OptimizationOut[]>>(`/api/v1/resumes/${resumeId}/optimizations`)
}

export function getOptimizationApi(resumeId: number, optId: number) {
  return request.get<ApiResponse<OptimizationOut>>(
    `/api/v1/resumes/${resumeId}/optimizations/${optId}`,
  )
}

export function updateOptimizationApi(
  resumeId: number,
  optId: number,
  data: { optimized_content: ResumeStructuredContent; suggestions?: SectionSuggestion[] },
) {
  return request.put<ApiResponse<OptimizationOut>>(
    `/api/v1/resumes/${resumeId}/optimizations/${optId}`,
    data,
  )
}

export function applyOptimizationApi(resumeId: number, optId: number, change_note?: string) {
  return request.post<ApiResponse<OptimizationOut>>(
    `/api/v1/resumes/${resumeId}/optimizations/${optId}/apply`,
    { change_note: change_note || '应用规则化简历优化' },
  )
}

export function discardOptimizationApi(resumeId: number, optId: number) {
  return request.post<ApiResponse<OptimizationOut>>(
    `/api/v1/resumes/${resumeId}/optimizations/${optId}/discard`,
  )
}
