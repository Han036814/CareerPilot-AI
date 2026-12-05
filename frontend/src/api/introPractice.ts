import request, { type ApiResponse } from '@/utils/request'

export type IntroPracticeStatus =
  | 'ready'
  | 'in_progress'
  | 'completed'
  | 'analyzing'
  | 'transcribed'
  | 'analyzed'
  | 'abandoned'
  | 'failed'

export interface IntroPracticeExpression {
  source?: string
  /** Legacy alias: audio/WAV duration used for expression metrics (not MediaRecorder wall-clock). */
  duration_ms?: number | null
  /** Explicit ASR/WAV audio duration (P5.3.2+). */
  audio_duration_ms?: number | null
  duration_kind?: 'audio' | string
  effective_char_count?: number
  speech_rate_cpm?: number | null
  speech_rate_label?: string | null
  pause?: {
    available?: boolean
    source?: string
    count?: number
    avg_ms?: number | null
    max_ms?: number | null
    threshold_ms?: number
  }
  fillers?: {
    total?: number
    per_minute?: number | null
    counts?: Record<string, number>
    ranking?: Array<{ word: string; count: number }>
  }
  suggestions?: string[]
}

export interface IntroPracticeAsrMeta {
  text?: string
  sentences?: Array<Record<string, unknown>>
  words?: Array<Record<string, unknown>>
  duration_ms?: number | null
  model?: string
  request_id?: string | null
}

export interface IntroPracticeItem {
  id: number
  resume_id: number | null
  job_id: number | null
  title: string
  status: IntroPracticeStatus | string
  duration_ms: number | null
  transcript_text: string | null
  expression_json: string | null
  behavior_events_json: string | null
  score_json: string | null
  report_json: string | null
  local_video_kept: boolean
  resume_title: string
  job_title: string
  company_name: string
  overall_score: number | null
  analysis_ready: boolean
  expression_ready?: boolean
  expression?: IntroPracticeExpression | null
  asr?: IntroPracticeAsrMeta | null
  behavior?: IntroBehaviorBundle | null
  report?: IntroPracticeReport | null
  score?: IntroPracticeScore | null
  created_at: string
  updated_at: string
}

export interface IntroScoreDeduction {
  code: string
  title: string
  points: number
  evidence?: string
  evidence_id?: string | null
  evidence_kind?: 'presence' | 'absence' | 'metric' | string
  checked_for?: string | null
  start_ms?: number | null
  end_ms?: number | null
  suggestion?: string
  source?: 'rule' | 'llm' | string
}

export interface IntroScoreBonus {
  code: string
  title: string
  points: number
  evidence?: string
  evidence_id?: string | null
  evidence_kind?: 'presence' | 'absence' | 'metric' | string
  checked_for?: string | null
  start_ms?: number | null
  end_ms?: number | null
  suggestion?: string
  source?: 'rule' | 'llm' | string
}

export interface IntroScoreDimension {
  score: number
  max_score: number
  assessable: boolean
  unavailable_reason?: string | null
  deductions?: IntroScoreDeduction[]
  bonuses?: IntroScoreBonus[]
  evidence_sufficient?: boolean
  scoring_basis?: string | null
  positive_notes?: string[]
}

export interface IntroScoreValidity {
  status?: 'valid' | 'invalid' | 'insufficient_data' | string
  reasons?: string[]
  suggestion?: string
  checks?: Record<string, unknown>
}

export interface IntroPracticeScore {
  version?: string
  rules_version?: string
  overall_score: number
  total_score?: number
  max_score?: number
  raw_score?: number
  raw_max?: number
  score_mode?: 'full' | 'pro_rata' | 'invalid' | 'insufficient' | string
  dimensions: Record<string, IntroScoreDimension>
  coverage?: {
    assessable_dimensions?: number
    total_dimensions?: number
    ratio?: number
  }
  meta?: {
    validity?: IntroScoreValidity
    display?: {
      hide_percentage?: boolean
      headline?: string
      suggestion?: string
    }
    [key: string]: unknown
  }
}

export interface IntroScoreHistoryItem {
  id: number
  title: string
  created_at: string
  overall_score: number | null
  score_mode?: string | null
  rules_version?: string | null
  coverage_ratio?: number | null
  assessable_dimensions?: number | null
  raw_score?: number | null
  raw_max?: number | null
  dimensions?: Record<string, number> | null
  comparable?: boolean
  validity_status?: string | null
}

export interface IntroScoreCompare {
  current_id: number
  previous_id?: number | null
  comparable: boolean
  reason?: string | null
  current_score?: number | null
  previous_score?: number | null
  score_delta?: number | null
  score_mode_current?: string | null
  score_mode_previous?: string | null
  rules_version?: string | null
  dimension_deltas?: Record<string, number | null>
  repeated_codes?: string[]
  improved_codes?: string[]
  new_codes?: string[]
  history?: IntroScoreHistoryItem[]
}

export interface IntroReportIssue {
  title: string
  description?: string
  evidence?: string
  start_ms?: number | null
  end_ms?: number | null
  severity?: string
  suggestion?: string
}

export interface IntroPracticeReport {
  version?: string
  overall_summary?: string
  content_analysis?: {
    strengths?: string[]
    problems?: IntroReportIssue[]
    missing_points?: string[]
    suggestions?: string[]
  }
  expression_analysis?: {
    summary?: string
    problems?: IntroReportIssue[]
    suggestions?: string[]
    metrics_ref?: Record<string, unknown> | null
  }
  behavior_analysis?: {
    available?: boolean
    summary?: string
    events?: IntroBehaviorEvent[]
    suggestions?: string[]
    unavailable_reason?: string | null
  }
  resume_match?: {
    available?: boolean
    strengths?: string[]
    gaps?: string[]
    suggestions?: string[]
    unavailable_reason?: string | null
  }
  job_match?: {
    available?: boolean
    strengths?: string[]
    gaps?: string[]
    suggestions?: string[]
    unavailable_reason?: string | null
  }
  action_plan?: string[]
  meta?: Record<string, unknown>
}

export interface IntroBehaviorEvent {
  type: string
  start_ms: number
  end_ms: number
  duration_ms: number
  count: number
  severity: string
  signals?: Record<string, number>
  evidence_level?: string
  suggestion?: string | null
}

export interface IntroBehaviorBundle {
  version?: number
  coverage?: {
    frames_total?: number
    valid_face_frames?: number
    coverage_ratio?: number
    gaze?: { available?: boolean; reason?: string }
    hands?: {
      available?: boolean
      in_frame?: boolean
      visible_ratio?: number
      gesture_change_count?: number
      reason?: string
    }
    head_motion?: {
      available?: boolean
      pitch_std?: number | null
      yaw_std?: number | null
      natural?: boolean
      reason?: string
    }
  }
  events?: IntroBehaviorEvent[]
}

export interface IntroPracticeListResponse {
  items: IntroPracticeItem[]
  total: number
  page: number
  page_size: number
}

export interface IntroPracticeCreatePayload {
  resume_id?: number | null
  job_id?: number | null
  title?: string | null
}

/** Client PUT whitelist — score/report/expression JSON are server-owned only. */
export interface IntroPracticeUpdatePayload {
  title?: string | null
  status?: IntroPracticeStatus | string | null
  duration_ms?: number | null
  transcript_text?: string | null
  behavior_events_json?: string | null
  local_video_kept?: boolean | null
}

export function listIntroPracticesApi(params?: { page?: number; page_size?: number }) {
  return request.get<ApiResponse<IntroPracticeListResponse>>('/api/v1/intro-practices', { params })
}

export function createIntroPracticeApi(data: IntroPracticeCreatePayload = {}) {
  return request.post<ApiResponse<IntroPracticeItem>>('/api/v1/intro-practices', data)
}

export function getIntroPracticeApi(id: number) {
  return request.get<ApiResponse<IntroPracticeItem>>(`/api/v1/intro-practices/${id}`)
}

export function updateIntroPracticeApi(id: number, data: IntroPracticeUpdatePayload) {
  return request.put<ApiResponse<IntroPracticeItem>>(`/api/v1/intro-practices/${id}`, data)
}

export function deleteIntroPracticeApi(id: number) {
  return request.delete<ApiResponse<{ message: string }>>(`/api/v1/intro-practices/${id}`)
}

/** Upload audio-only blob for ASR + expression analysis (never upload video). */
export function analyzeIntroPracticeAudioApi(
  id: number,
  payload: { file: Blob; filename?: string },
) {
  const form = new FormData()
  form.append('file', payload.file, payload.filename || 'intro-audio.webm')
  return request.post<ApiResponse<IntroPracticeItem>>(
    `/api/v1/intro-practices/${id}/analyze-audio`,
    form,
    { timeout: 120000 },
  )
}

/** Save structured visual behavior timeline (no video upload). */
export function saveIntroBehaviorEventsApi(id: number, payload: IntroBehaviorBundle & { replace?: boolean }) {
  return request.put<ApiResponse<IntroPracticeItem>>(`/api/v1/intro-practices/${id}/behavior-events`, {
    version: payload.version ?? 1,
    coverage: payload.coverage ?? null,
    events: payload.events ?? [],
    replace: payload.replace !== false,
  })
}

export function clearIntroBehaviorEventsApi(id: number) {
  return request.delete<ApiResponse<IntroPracticeItem>>(`/api/v1/intro-practices/${id}/behavior-events`)
}

/** Generate / regenerate AI comprehensive report (requires ASR transcript). */
export function analyzeIntroPracticeReportApi(id: number) {
  return request.post<ApiResponse<IntroPracticeItem>>(
    `/api/v1/intro-practices/${id}/analyze`,
    {},
    { timeout: 120000 },
  )
}

/** P5 100-point scoring (rule + LLM deductions; backend aggregates). */
export function scoreIntroPracticeApi(id: number, data?: { target_duration_ms?: number }) {
  return request.post<ApiResponse<IntroPracticeItem>>(
    `/api/v1/intro-practices/${id}/score`,
    data || {},
    { timeout: 120000 },
  )
}

export function introPracticeScoreHistoryApi(params?: { limit?: number }) {
  return request.get<ApiResponse<{ items: IntroScoreHistoryItem[]; total: number }>>(
    '/api/v1/intro-practices/score-history',
    { params },
  )
}

export function introPracticeScoreCompareApi(id: number) {
  return request.get<ApiResponse<IntroScoreCompare>>(`/api/v1/intro-practices/${id}/score-compare`)
}
