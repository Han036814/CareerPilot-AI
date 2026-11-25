import request, { type ApiResponse } from '@/utils/request'

export interface AdvisorStatus {
  configured: boolean
  message: string
  provider?: string | null
  model?: string | null
  tools_available: string[]
}

export interface ConversationItem {
  id: number
  title: string
  created_at: string
  updated_at: string
  message_count: number
}

export interface AdvisorMessage {
  id: number
  conversation_id: number
  role: string
  content: string
  status: string
  error_message?: string | null
  model_name?: string | null
  token_usage?: number | null
  created_at: string
}

export interface ConversationDetail extends ConversationItem {
  messages: AdvisorMessage[]
}

export function advisorStatusApi() {
  return request.get<ApiResponse<AdvisorStatus>>('/api/v1/advisor/status')
}

export function listConversationsApi() {
  return request.get<ApiResponse<ConversationItem[]>>('/api/v1/advisor/conversations')
}

export function createConversationApi(title?: string) {
  return request.post<ApiResponse<ConversationItem>>('/api/v1/advisor/conversations', {
    title: title || '新会话',
  })
}

export function getConversationApi(id: number) {
  return request.get<ApiResponse<ConversationDetail>>(`/api/v1/advisor/conversations/${id}`)
}

export function renameConversationApi(id: number, title: string) {
  return request.put<ApiResponse<ConversationItem>>(`/api/v1/advisor/conversations/${id}`, { title })
}

export function deleteConversationApi(id: number) {
  return request.delete<ApiResponse<{ message: string }>>(`/api/v1/advisor/conversations/${id}`)
}

export function sendAdvisorMessageApi(id: number, content: string) {
  return request.post<ApiResponse<AdvisorMessage>>(`/api/v1/advisor/conversations/${id}/messages`, {
    content,
  })
}
