import request, { type ApiResponse } from '@/utils/request'

export interface NamedCount {
  name: string
  value: number
}

export interface TrendPoint {
  date: string
  value: number
}

export interface AnalyticsOverview {
  resume_count: number
  job_count: number
  match_count: number
  average_match_score: number | null
  application_count: number
  interview_count: number
  offered_count: number
  rejected_count: number
  metric_notes: Record<string, string>
}

export interface ApplicationsAnalytics {
  total: number
  status_distribution: NamedCount[]
  daily_trend: TrendPoint[]
  company_distribution: NamedCount[]
  channel_distribution: NamedCount[]
  interviewing_count: number
  offered_count: number
  rejected_count: number
  offer_conversion_rate: number | null
  interview_conversion_rate: number | null
  denominator_notes: Record<string, string>
}

export interface MatchingAnalytics {
  match_count: number
  average_score: number | null
  high_match_count: number
  level_distribution: NamedCount[]
  recent_trend: TrendPoint[]
  top_matched_skills: NamedCount[]
  metric_notes: Record<string, string>
}

export interface InterviewsAnalytics {
  interview_count: number
  submitted_count: number
  type_distribution: NamedCount[]
  answer_count: number
  evaluated_count: number
  daily_trend: TrendPoint[]
  metric_notes: Record<string, string>
}

export interface TrendsAnalytics {
  application_trend: TrendPoint[]
  match_trend: TrendPoint[]
  interview_trend: TrendPoint[]
  funnel: NamedCount[]
  status_pie: NamedCount[]
  match_level_pie: NamedCount[]
  range_start?: string | null
  range_end?: string | null
}

export type DateRangeParams = { date_from?: string; date_to?: string }

export function analyticsOverviewApi() {
  return request.get<ApiResponse<AnalyticsOverview>>('/api/v1/analytics/overview')
}

export function analyticsApplicationsApi(params?: DateRangeParams) {
  return request.get<ApiResponse<ApplicationsAnalytics>>('/api/v1/analytics/applications', { params })
}

export function analyticsMatchingApi(params?: DateRangeParams) {
  return request.get<ApiResponse<MatchingAnalytics>>('/api/v1/analytics/matching', { params })
}

export function analyticsInterviewsApi(params?: DateRangeParams) {
  return request.get<ApiResponse<InterviewsAnalytics>>('/api/v1/analytics/interviews', { params })
}

export function analyticsTrendsApi(params?: DateRangeParams) {
  return request.get<ApiResponse<TrendsAnalytics>>('/api/v1/analytics/trends', { params })
}
