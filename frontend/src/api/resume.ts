import request, { type ApiResponse } from '@/utils/request'
import { getToken } from '@/utils/storage'

export interface ResumeBasicInfo {
  name: string
  phone: string
  email: string
  city: string
  target_position: string
  /** 证件照 URL，空则使用演示占位图 */
  photo_url: string
}

/** 演示用证件照占位图 */
export const DEFAULT_RESUME_PHOTO = '/demo/resume-id-photo.jpg'

export interface EducationItem {
  school: string
  degree: string
  major: string
  start_date: string
  end_date: string
  description: string
}

export interface WorkItem {
  company: string
  title: string
  start_date: string
  end_date: string
  description: string
}

export interface ProjectItem {
  name: string
  role: string
  start_date: string
  end_date: string
  description: string
}

export interface SkillItem {
  name: string
  level: string
}

export interface CertificateItem {
  name: string
  issuer: string
  date: string
}

export interface ResumeStructuredContent {
  basic: ResumeBasicInfo
  education: EducationItem[]
  work_experience: WorkItem[]
  projects: ProjectItem[]
  skills: SkillItem[]
  certificates: CertificateItem[]
  self_evaluation: string
  extraction_notes: string[]
}

export interface ResumeListItem {
  id: number
  title: string
  source: string
  parse_status: string
  parse_error?: string | null
  original_filename?: string | null
  file_ext?: string | null
  file_size?: number | null
  current_version: number
  basic_name: string
  basic_email: string
  target_position: string
  created_at: string
  updated_at: string
}

export interface ResumeDetail {
  id: number
  title: string
  source: string
  parse_status: string
  parse_error?: string | null
  original_filename?: string | null
  file_ext?: string | null
  file_size?: number | null
  mime_type?: string | null
  raw_text?: string | null
  content: ResumeStructuredContent
  current_version: number
  created_at: string
  updated_at: string
}

export interface ResumeVersionItem {
  id: number
  resume_id: number
  version_number: number
  title: string
  change_note?: string | null
  created_at: string
  is_current: boolean
}

export interface VersionCompareResult {
  resume_id: number
  left_version: number
  right_version: number
  title_changed: boolean
  left_title: string
  right_title: string
  left_content: ResumeStructuredContent
  right_content: ResumeStructuredContent
  changed_sections: string[]
  diff_summary: Array<{ section: string; left: unknown; right: unknown }>
}

export interface AIAnalyzeStatus {
  configured: boolean
  message: string
  provider?: string | null
  model?: string | null
  disclaimer?: string | null
  llm_key_present?: boolean | null
}

export function emptyContent(): ResumeStructuredContent {
  return {
    basic: {
      name: '',
      phone: '',
      email: '',
      city: '',
      target_position: '',
      photo_url: DEFAULT_RESUME_PHOTO,
    },
    education: [],
    work_experience: [],
    projects: [],
    skills: [],
    certificates: [],
    self_evaluation: '',
    extraction_notes: [],
  }
}

export function listResumesApi() {
  return request.get<ApiResponse<ResumeListItem[]>>('/api/v1/resumes')
}

export function getResumeApi(id: number) {
  return request.get<ApiResponse<ResumeDetail>>(`/api/v1/resumes/${id}`)
}

export function createResumeApi(data: { title: string; content?: ResumeStructuredContent }) {
  return request.post<ApiResponse<ResumeDetail>>('/api/v1/resumes', data)
}

export function uploadResumeApi(file: File) {
  const form = new FormData()
  form.append('file', file)
  return request.post<ApiResponse<ResumeDetail>>('/api/v1/resumes/upload', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export function updateResumeApi(
  id: number,
  data: { title?: string; content: ResumeStructuredContent; change_note?: string },
) {
  return request.put<ApiResponse<ResumeDetail>>(`/api/v1/resumes/${id}`, data)
}

export function deleteResumeApi(id: number) {
  return request.delete<ApiResponse<{ message: string }>>(`/api/v1/resumes/${id}`)
}

export function listVersionsApi(id: number) {
  return request.get<ApiResponse<ResumeVersionItem[]>>(`/api/v1/resumes/${id}/versions`)
}

export function getVersionApi(id: number, version: number) {
  return request.get<ApiResponse<ResumeVersionItem & { content: ResumeStructuredContent; raw_text?: string }>>(
    `/api/v1/resumes/${id}/versions/${version}`,
  )
}

export function compareVersionsApi(id: number, left: number, right: number) {
  return request.get<ApiResponse<VersionCompareResult>>(`/api/v1/resumes/${id}/versions/compare`, {
    params: { left, right },
  })
}

export function restoreVersionApi(id: number, version: number, change_note?: string) {
  return request.post<ApiResponse<ResumeDetail>>(`/api/v1/resumes/${id}/versions/${version}/restore`, {
    change_note: change_note || `从版本 v${version} 恢复`,
  })
}

export function aiStatusApi() {
  return request.get<ApiResponse<AIAnalyzeStatus>>('/api/v1/resumes/ai/status')
}

export function analyzeResumeApi(id: number) {
  return request.post<ApiResponse<Record<string, unknown>>>(`/api/v1/resumes/${id}/analyze`)
}

export async function downloadResumeFile(id: number, filename?: string) {
  const token = getToken()
  const resp = await fetch(`/api/v1/resumes/${id}/download`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  })
  if (!resp.ok) {
    const text = await resp.text()
    throw new Error(text || '下载失败')
  }
  const blob = await resp.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename || `resume-${id}`
  a.click()
  URL.revokeObjectURL(url)
}
