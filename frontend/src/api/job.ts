import request, { type ApiResponse } from '@/utils/request'

export interface JobItem {
  id: number
  title: string
  company_name: string
  industry?: string | null
  location?: string | null
  salary_min?: number | null
  salary_max?: number | null
  salary_negotiable: boolean
  salary_text?: string | null
  education_requirement?: string | null
  years_min?: number | null
  years_max?: number | null
  years_text?: string | null
  job_type: string
  description?: string | null
  responsibilities?: string | null
  requirements?: string | null
  required_skills: string[]
  nice_to_have_skills: string[]
  source?: string | null
  raw_jd_text?: string | null
  status: string
  is_favorite: boolean
  created_at: string
  updated_at: string
}

export interface JobListResponse {
  items: JobItem[]
  total: number
  page: number
  page_size: number
}

export interface JobPayload {
  title: string
  company_name: string
  industry?: string | null
  location?: string | null
  salary_min?: number | null
  salary_max?: number | null
  salary_negotiable?: boolean
  salary_text?: string | null
  education_requirement?: string | null
  years_min?: number | null
  years_max?: number | null
  years_text?: string | null
  job_type?: string
  description?: string | null
  responsibilities?: string | null
  requirements?: string | null
  required_skills?: string[]
  nice_to_have_skills?: string[]
  source?: string | null
  raw_jd_text?: string | null
  status?: string
}

export interface JdExtractResult {
  title: string
  company_name: string
  location: string
  education_requirement: string
  years_text: string
  required_skills: string[]
  nice_to_have_skills: string[]
  notes: string[]
  method: string
}

export function emptyJobPayload(): JobPayload {
  return {
    title: '',
    company_name: '',
    industry: '',
    location: '',
    salary_min: null,
    salary_max: null,
    salary_negotiable: false,
    salary_text: '',
    education_requirement: '',
    years_min: null,
    years_max: null,
    years_text: '',
    job_type: '全职',
    description: '',
    responsibilities: '',
    requirements: '',
    required_skills: [],
    nice_to_have_skills: [],
    source: '手动录入',
    raw_jd_text: '',
    status: 'active',
  }
}

export function listJobsApi(params: {
  q?: string
  location?: string
  education?: string
  years_min?: number
  favorite_only?: boolean
  page?: number
  page_size?: number
}) {
  return request.get<ApiResponse<JobListResponse>>('/api/v1/jobs', { params })
}

export function getJobApi(id: number) {
  return request.get<ApiResponse<JobItem>>(`/api/v1/jobs/${id}`)
}

export function createJobApi(data: JobPayload) {
  return request.post<ApiResponse<JobItem>>('/api/v1/jobs', data)
}

export function updateJobApi(id: number, data: Partial<JobPayload>) {
  return request.put<ApiResponse<JobItem>>(`/api/v1/jobs/${id}`, data)
}

export function deleteJobApi(id: number) {
  return request.delete<ApiResponse<{ message: string }>>(`/api/v1/jobs/${id}`)
}

export function favoriteJobApi(id: number) {
  return request.post<ApiResponse<JobItem>>(`/api/v1/jobs/${id}/favorite`)
}

export function unfavoriteJobApi(id: number) {
  return request.delete<ApiResponse<JobItem>>(`/api/v1/jobs/${id}/favorite`)
}

export function extractJdApi(raw_jd_text: string) {
  return request.post<ApiResponse<JdExtractResult>>('/api/v1/jobs/extract-jd', { raw_jd_text })
}
