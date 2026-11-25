import request, { type ApiResponse } from '@/utils/request'

export interface MembershipPlan {
  code: string
  name: string
  price_month: number
  price_year: number
  price_label: string
  period_label: string
  quota: number
  resume_limit: number
  features: string[]
  current: boolean
  highlighted?: boolean
}

export interface MembershipOverview {
  plan_code: string
  plan_name: string
  status: string
  cycle: string
  expires_at: string | null
  disclaimer: string
  usage: Record<string, number>
  plans: MembershipPlan[]
}

export function membershipOverviewApi() {
  return request.get<ApiResponse<MembershipOverview>>('/api/v1/membership/overview')
}

export function membershipSubscribeApi(plan_code: string, cycle: 'month' | 'year' = 'month') {
  return request.post<ApiResponse<MembershipOverview>>('/api/v1/membership/subscribe', {
    plan_code,
    cycle,
  })
}
