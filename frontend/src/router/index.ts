import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/auth/LoginView.vue'),
    meta: { public: true, title: '登录' },
  },
  {
    path: '/register',
    name: 'register',
    component: () => import('@/views/auth/RegisterView.vue'),
    meta: { public: true, title: '注册' },
  },
  {
    path: '/oauth/callback',
    name: 'oauth-callback',
    component: () => import('@/views/auth/OAuthCallbackView.vue'),
    meta: { public: true, title: '第三方登录' },
  },
  {
    path: '/',
    component: () => import('@/layouts/MainLayout.vue'),
    meta: { requiresAuth: true },
    children: [
      { path: '', redirect: '/dashboard' },
      {
        path: 'dashboard',
        name: 'dashboard',
        component: () => import('@/views/dashboard/DashboardView.vue'),
        meta: { title: '工作台', group: '概览' },
      },
      {
        path: 'profile',
        name: 'profile',
        component: () => import('@/views/account/ProfileView.vue'),
        meta: { title: '个人中心', group: '账户' },
      },
      {
        path: 'resumes',
        name: 'resumes',
        component: () => import('@/views/resumes/ResumesView.vue'),
        meta: { title: '简历中心', group: '求职准备' },
      },
      {
        path: 'resumes/:id',
        name: 'resume-detail',
        component: () => import('@/views/resumes/ResumeDetailView.vue'),
        meta: { title: '简历详情', group: '求职准备' },
      },
      {
        path: 'resumes/:id/edit',
        name: 'resume-edit',
        component: () => import('@/views/resumes/ResumeEditorView.vue'),
        meta: { title: '简历编辑', group: '求职准备' },
      },
      {
        path: 'resumes/:id/versions',
        name: 'resume-versions',
        component: () => import('@/views/resumes/ResumeVersionsView.vue'),
        meta: { title: '版本管理', group: '求职准备' },
      },
      {
        path: 'analysis',
        name: 'analysis',
        component: () => import('@/views/analysis/AnalysisView.vue'),
        meta: { title: 'AI 简历分析', group: '求职准备' },
      },
      {
        path: 'optimize',
        name: 'optimize',
        component: () => import('@/views/optimize/OptimizeView.vue'),
        meta: { title: 'AI 简历优化', group: '求职准备' },
      },
      {
        path: 'interview',
        name: 'interview',
        component: () => import('@/views/interview/InterviewsView.vue'),
        meta: { title: 'AI 模拟面试', group: '求职准备' },
      },
      {
        path: 'interview/:id/report',
        name: 'interview-report',
        component: () => import('@/views/interview/InterviewReportView.vue'),
        meta: { title: '面试报告', group: '求职准备' },
      },
      {
        path: 'interview/:id',
        name: 'interview-session',
        component: () => import('@/views/interview/InterviewSessionView.vue'),
        meta: { title: '面试答题', group: '求职准备' },
      },
      {
        path: 'intro-practice',
        name: 'intro-practice',
        component: () => import('@/views/intro-practice/IntroPracticeListView.vue'),
        meta: { title: '自我介绍训练', group: '求职准备' },
      },
      {
        path: 'intro-practice/new',
        name: 'intro-practice-new',
        component: () => import('@/views/intro-practice/IntroPracticeSessionView.vue'),
        meta: { title: '准备自我介绍训练', group: '求职准备' },
      },
      {
        path: 'intro-practice/:id/report',
        name: 'intro-practice-report',
        component: () => import('@/views/intro-practice/IntroPracticeReportView.vue'),
        meta: { title: '自我介绍训练报告', group: '求职准备' },
      },
      {
        path: 'intro-practice/:id',
        name: 'intro-practice-session',
        component: () => import('@/views/intro-practice/IntroPracticeSessionView.vue'),
        meta: { title: '自我介绍训练', group: '求职准备' },
      },
      {
        path: 'jobs',
        name: 'jobs',
        component: () => import('@/views/jobs/JobsView.vue'),
        meta: { title: '岗位中心', group: '找工作' },
      },
      {
        path: 'jobs/:id',
        name: 'job-detail',
        component: () => import('@/views/jobs/JobDetailView.vue'),
        meta: { title: '岗位详情', group: '找工作' },
      },
      {
        path: 'match',
        name: 'match',
        component: () => import('@/views/match/MatchView.vue'),
        meta: { title: '岗位匹配', group: '找工作' },
      },
      {
        path: 'match/history',
        name: 'match-history',
        component: () => import('@/views/match/MatchHistoryView.vue'),
        meta: { title: '匹配历史', group: '找工作' },
      },
      {
        path: 'match/:id',
        name: 'match-report',
        component: () => import('@/views/match/MatchReportView.vue'),
        meta: { title: '匹配报告', group: '找工作' },
      },
      {
        path: 'applications',
        name: 'applications',
        component: () => import('@/views/applications/ApplicationsView.vue'),
        meta: { title: '投递管理', group: '找工作' },
      },
      {
        path: 'applications/:id',
        name: 'application-detail',
        component: () => import('@/views/applications/ApplicationDetailView.vue'),
        meta: { title: '投递详情', group: '找工作' },
      },
      {
        path: 'skills',
        name: 'skills',
        component: () => import('@/views/skills/SkillsView.vue'),
        meta: { title: '技能发展', group: '成长与数据' },
      },
      {
        path: 'skills/gap',
        name: 'skills-gap',
        component: () => import('@/views/skills/SkillGapView.vue'),
        meta: { title: '技能差距分析', group: '成长与数据' },
      },
      {
        path: 'learning',
        name: 'learning',
        component: () => import('@/views/learning/LearningPathsView.vue'),
        meta: { title: '学习路线', group: '成长与数据' },
      },
      {
        path: 'learning/growth',
        name: 'learning-growth',
        component: () => import('@/views/learning/LearningGrowthView.vue'),
        meta: { title: '学习成长', group: '成长与数据' },
      },
      {
        path: 'learning/resources',
        name: 'learning-resources',
        component: () => import('@/views/learning/LearningResourcesView.vue'),
        meta: { title: '学习资源', group: '成长与数据' },
      },
      {
        path: 'learning/tasks/:id',
        name: 'learning-task',
        component: () => import('@/views/learning/LearningTaskView.vue'),
        meta: { title: '学习任务', group: '成长与数据' },
      },
      {
        path: 'learning/:id',
        name: 'learning-detail',
        component: () => import('@/views/learning/LearningPathDetailView.vue'),
        meta: { title: '路线详情', group: '成长与数据' },
      },
      {
        path: 'advisor',
        name: 'advisor',
        component: () => import('@/views/advisor/AdvisorView.vue'),
        meta: { title: 'AI 求职顾问', group: '成长与数据' },
      },
      {
        path: 'analytics',
        name: 'analytics',
        component: () => import('@/views/analytics/AnalyticsView.vue'),
        meta: { title: '求职数据', group: '成长与数据' },
      },
      {
        path: 'membership',
        name: 'membership',
        component: () => import('@/views/membership/MembershipView.vue'),
        meta: { title: '会员中心', group: '账户' },
      },
    ],
  },
  {
    path: '/admin/login',
    name: 'admin-login',
    redirect: { path: '/login', query: { portal: 'admin' } },
  },
  {
    path: '/admin',
    component: () => import('@/layouts/AdminLayout.vue'),
    meta: { requiresAuth: true, requiresAdmin: true },
    children: [
      { path: '', redirect: '/admin/overview' },
      {
        path: 'overview',
        name: 'admin-overview',
        component: () => import('@/views/admin/OverviewView.vue'),
        meta: { title: '数据概览', group: '运营总览', requiresAdmin: true },
      },
      {
        path: 'users',
        name: 'admin-users',
        component: () => import('@/views/admin/UsersView.vue'),
        meta: { title: '用户管理', group: '运营', requiresAdmin: true },
      },
      {
        path: 'plans',
        name: 'admin-plans',
        component: () => import('@/views/admin/PlansView.vue'),
        meta: { title: '会员套餐', group: '商业化', requiresAdmin: true },
      },
      {
        path: 'ai',
        name: 'admin-ai',
        component: () => import('@/views/admin/AiUsageView.vue'),
        meta: { title: 'AI 使用管理', group: '成本与调用', requiresAdmin: true },
      },
      {
        path: 'logs',
        name: 'admin-logs',
        component: () => import('@/views/admin/LogsView.vue'),
        meta: { title: '系统日志', group: '审计与支持', requiresAdmin: true },
      },
      {
        path: 'feedback',
        name: 'admin-feedback',
        component: () => import('@/views/admin/FeedbackView.vue'),
        meta: { title: '用户反馈', group: '审计与支持', requiresAdmin: true },
      },
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  await auth.bootstrap()

  const isAdminRoute = to.path.startsWith('/admin')
  document.title = isAdminRoute
    ? `${String(to.meta.title || '管理后台')} · CareerPilot 管理后台`
    : `${String(to.meta.title || 'CareerPilot AI')} · CareerPilot AI`

  if (to.meta.public) {
    if (auth.isAuthenticated && (to.name === 'login' || to.name === 'register')) {
      return { path: auth.user?.role === 'admin' ? '/admin/overview' : '/dashboard' }
    }
    return true
  }

  if (to.meta.requiresAuth && !auth.isAuthenticated) {
    return {
      path: '/login',
      query: isAdminRoute
        ? { portal: 'admin', redirect: to.fullPath }
        : { redirect: to.fullPath },
    }
  }

  if ((to.meta.requiresAdmin || isAdminRoute) && auth.user?.role !== 'admin') {
    return { path: '/dashboard' }
  }

  return true
})

export default router
