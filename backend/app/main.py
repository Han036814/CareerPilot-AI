from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1 import api_router
from app.core.config import settings
from app.core.database import Base, engine
from app.models import (  # noqa: F401
    AdminSetting,
    AdvisorConversation,
    AdvisorMessage,
    AiUsageLog,
    ApplicationStatusHistory,
    AuditLog,
    Feedback,
    JobApplication,
    JobMatchRecord,
    JobPosition,
    LearningPath,
    LearningRecord,
    LearningResource,
    LearningTask,
    LearningTaskDependency,
    MembershipPlan,
    MockInterview,
    MockInterviewQuestion,
    IntroPracticeSession,
    Resume,
    ResumeOptimizationRecord,
    ResumeVersion,
    SkillDependency,
    SkillGapAnalysis,
    SkillHistory,
    User,
    UserProfile,
    UserSkill,
    UserSubscription,
)
from app.utils.files import ensure_upload_dir


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_upload_dir()
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.5.0",
    description="CareerPilot AI — AI 智能求职助手平台 API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_prefix)


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name, "env": settings.app_env}


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError):
    raw_errors = exc.errors()
    # Pydantic may put Exception objects in ctx — make JSON-safe
    errors = []
    for err in raw_errors:
        item = dict(err)
        ctx = item.get("ctx")
        if isinstance(ctx, dict):
            item["ctx"] = {k: (str(v) if not isinstance(v, (str, int, float, bool, type(None))) else v) for k, v in ctx.items()}
        errors.append(item)
    detail = errors[0].get("msg", "参数校验失败") if errors else "参数校验失败"
    return JSONResponse(
        status_code=422,
        content={"code": 422, "message": detail, "data": errors},
    )


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_exception_handler(_: Request, exc: SQLAlchemyError):
    return JSONResponse(
        status_code=500,
        content={"code": 500, "message": "数据库错误", "data": str(exc.__class__.__name__)},
    )
