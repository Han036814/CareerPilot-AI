import request, { type ApiResponse } from '@/utils/request'

export interface ExpressionFillerItem {
  word: string
  count: number
}

export interface ExpressionPauseMetric {
  available?: boolean
  source?: string
  count?: number
  avg_ms?: number | null
  max_ms?: number | null
  threshold_ms?: number
}

export interface ExpressionMetric {
  source?: string
  duration_ms?: number | null
  effective_char_count?: number
  speech_rate_cpm?: number | null
  speech_rate_label?: string | null
  pause?: ExpressionPauseMetric
  fillers?: {
    total?: number
    per_minute?: number | null
    counts?: Record<string, number>
    ranking?: ExpressionFillerItem[]
  }
  suggestions?: string[]
  index?: number
  question_id?: number
}

export type BehaviorStatus = 'ok' | 'camera_off' | 'unavailable'

/** Phase 3.2 optional Face Blendshapes stats nested in behavior_json. */
export interface FacialMetricPayload {
  available: boolean
  sample_count?: number | null
  sample_ratio?: number | null
  smile_mean?: number | null
  smile_range?: number | null
  brow_activity_mean?: number | null
  brow_activity_range?: number | null
  mouth_activity_mean?: number | null
  mouth_activity_range?: number | null
  blendshape_keys?: string[]
}

/** Phase 3.0/3.2 per-question behavior contract (MediaPipe outputs only). */
export interface QuestionBehaviorPayload {
  status: BehaviorStatus
  camera_on: boolean
  frames?: number | null
  look_down_ratio?: number | null
  head_shake_count?: number | null
  hand_ratio?: number | null
  gesture_change_count?: number | null
  facial?: FacialMetricPayload | null
}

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
  expression?: ExpressionMetric | null
  behavior?: QuestionBehaviorPayload | null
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

export function pauseInterviewApi(id: number, behavior?: { question_id: number; behavior: QuestionBehaviorPayload }) {
  if (behavior) {
    return request.post<ApiResponse<InterviewDetail>>(`/api/v1/interviews/${id}/pause`, behavior)
  }
  return request.post<ApiResponse<InterviewDetail>>(`/api/v1/interviews/${id}/pause`)
}

export function saveInterviewBehaviorApi(
  id: number,
  payload: { question_id: number; behavior: QuestionBehaviorPayload },
) {
  return request.post<ApiResponse<InterviewDetail>>(`/api/v1/interviews/${id}/behaviors`, payload)
}

export function answerInterviewApi(
  id: number,
  question_id: number,
  answer_text: string,
  behavior?: QuestionBehaviorPayload,
) {
  return request.post<ApiResponse<InterviewDetail>>(`/api/v1/interviews/${id}/answers`, {
    question_id,
    answer_text,
    ...(behavior ? { behavior } : {}),
  })
}

/** Upload recorded answer audio for DashScope ASR → answer_text. */
export function uploadAnswerAudioApi(
  interviewId: number,
  payload: { question_id: number; file: Blob; filename?: string },
) {
  const form = new FormData()
  form.append('question_id', String(payload.question_id))
  form.append('file', payload.file, payload.filename || 'answer.webm')
  return request.post<ApiResponse<InterviewDetail>>(
    `/api/v1/interviews/${interviewId}/answers/audio`,
    form,
    {
      // Omit Content-Type so the browser/axios sets multipart boundary correctly.
      timeout: 120000,
    },
  )
}

export interface BehaviorQuestionMetric {
  index: number
  question_id?: number
  status?: BehaviorStatus | string | null
  camera_on?: boolean | null
  look_down_ratio?: number | null
  head_shake_count?: number | null
  hand_ratio?: number | null
  gesture_change_count?: number | null
  frames?: number | null
  facial?: FacialMetricPayload | null
}

export interface FacialSummary {
  available?: boolean
  question_count?: number
  sample_count_total?: number | null
  sample_ratio_mean?: number | null
  smile_mean?: number | null
  smile_range_mean?: number | null
  brow_activity_mean?: number | null
  brow_activity_range_mean?: number | null
  mouth_activity_mean?: number | null
  mouth_activity_range_mean?: number | null
}

export interface BehaviorReport {
  camera_on: boolean
  has_behavior_metrics?: boolean
  has_facial_metrics?: boolean
  facial_summary?: FacialSummary | null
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
