from fastapi import APIRouter

from app.api.v1 import (
    admin,
    advisor,
    analytics,
    applications,
    auth,
    interviews,
    intro_practices,
    jobs,
    learning,
    matching,
    membership,
    optimizations,
    resumes,
    skills,
    users,
)


api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["认证"])
api_router.include_router(users.router, prefix="/users", tags=["用户"])
api_router.include_router(resumes.router, prefix="/resumes", tags=["简历"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["岗位"])
api_router.include_router(matching.router, prefix="/matching", tags=["岗位匹配"])
api_router.include_router(optimizations.router, prefix="/resumes", tags=["简历优化"])
api_router.include_router(applications.router, prefix="/applications", tags=["求职投递"])
api_router.include_router(interviews.router, prefix="/interviews", tags=["模拟面试"])
api_router.include_router(intro_practices.router, prefix="/intro-practices", tags=["自我介绍训练"])
api_router.include_router(advisor.router, prefix="/advisor", tags=["求职顾问"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["求职数据"])
api_router.include_router(skills.router, prefix="/skills", tags=["技能画像"])
api_router.include_router(learning.router, prefix="/learning", tags=["学习路线"])
api_router.include_router(membership.router, prefix="/membership", tags=["会员中心"])
api_router.include_router(admin.router, prefix="/admin", tags=["管理后台"])
