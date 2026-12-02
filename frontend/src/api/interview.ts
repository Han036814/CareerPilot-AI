import request, { type ApiResponse } from '@/utils/request'

export interface InterviewQuestion {
  id: number
  sort_order: number
  question_type: string
  difficulty: string
  question_source: string
  content: string
  basis?: string | null
  answer_text?: string | null
  answered_at?: string | null
}

export interface InterviewItem {
  id: number
  resume_id?: number | null
  job_id?: number | null
  title: string
  interview_type: string
  difficulty: string
  question_count: number
  status: string
  evaluation_status: string
  question_source: string
  started_at?: string | null
  submitted_at?: string | null
  created_at: string
  updated_at: string
  resume_title?: string
  job_title?: string
  company_name?: string
  answered_count?: number
}

export interface InterviewDetail extends InterviewItem {
  questions: InterviewQuestion[]
  disclaimer: string
  evaluation?: Record<string, unknown> | null
  evaluation_message: string
}

export interface InterviewListResponse {
  items: InterviewItem[]
  total: number
  page: number
  page_size: number
}

export interface InterviewReport {
  interview: InterviewDetail
  completed_questions: number
  unanswered_questions: number
  evaluation_status: string
  evaluation_message: string
  suggestions: string[]
}

export function listInterviewsApi(params?: { page?: number; page_size?: number }) {
  return request.get<ApiResponse<InterviewListResponse>>('/api/v1/interviews', { params })
}

export function createInterviewApi(data: {
  resume_id: number
  job_id: number
  interview_type: string
  difficulty: string
  question_count: number
  title?: string
}) {
  return request.post<ApiResponse<InterviewDetail>>('/api/v1/interviews', data)
}

export function getInterviewApi(id: number) {
  return request.get<ApiResponse<InterviewDetail>>(`/api/v1/interviews/${id}`)
}

export function startInterviewApi(id: number) {
  return request.post<ApiResponse<InterviewDetail>>(`/api/v1/interviews/${id}/start`)
}

export function pauseInterviewApi(id: number) {
  return request.post<ApiResponse<InterviewDetail>>(`/api/v1/interviews/${id}/pause`)
}

export function answerInterviewApi(id: number, question_id: number, answer_text: string) {
  return request.post<ApiResponse<InterviewDetail>>(`/api/v1/interviews/${id}/answers`, {
    question_id,
    answer_text,
  })
}

export interface BehaviorQuestionMetric {
  index: number
  look_down_ratio: number
  head_shake_count: number
  hand_ratio: number
  gesture_change_count: number
  frames: number
}

export interface BehaviorReport {
  camera_on: boolean
  questions: BehaviorQuestionMetric[]
}

export function submitInterviewApi(id: number, behavior?: BehaviorReport) {
  if (behavior) {
    return request.post<ApiResponse<InterviewDetail>>(`/api/v1/interviews/${id}/submit`, {
      behavior,
    })
  }
  return request.post<ApiResponse<InterviewDetail>>(`/api/v1/interviews/${id}/submit`)
}

export function interviewReportApi(id: number) {
  return request.get<ApiResponse<InterviewReport>>(`/api/v1/interviews/${id}/report`)
}

export function evaluateInterviewApi(id: number) {
  return request.post<ApiResponse<InterviewDetail>>(`/api/v1/interviews/${id}/evaluate`)
}
