from datetime import datetime, timedelta, timezone
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.admin import MembershipPlan, UserSubscription
from app.models.application import JobApplication
from app.models.interview import MockInterview
from app.models.job import JobMatchRecord, JobPosition
from app.models.learning import LearningPath, LearningRecord
from app.models.resume import Resume
from app.models.skill import UserSkill
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.usage import count_monthly_ai_usage, resolve_effective_plan_code, resolve_user_quota

router = APIRouter()


class MembershipPlanOut(BaseModel):
    code: str
    name: str
    price_month: int = 0
    price_year: int = 0
    price_label: str
    period_label: str = ""
    quota: int = 60
    resume_limit: int = 3
    features: list[str] = Field(default_factory=list)
    current: bool = False
    highlighted: bool = False


class MembershipOverview(BaseModel):
    plan_code: str = "free"
    plan_name: str = "免费版"
    status: str = "正常"
    cycle: str = "month"
    expires_at: str | None = None
    disclaimer: str = "本地演示开通：可切换套餐与额度，不产生真实扣费。"
    usage: dict
    plans: list[MembershipPlanOut]


class SubscribeIn(BaseModel):
    plan_code: str
    cycle: str = "month"  # month | year


ALLOWED_PLAN_CODES = ("free", "pro")

DEFAULT_PLANS: list[dict] = [
    {
        "code": "free",
        "name": "免费版",
        "price_month": 0,
        "price_year": 0,
        "price_label": "¥0",
        "period_label": "永久免费",
        "quota": 60,
        "resume_limit": 3,
        "features": ["简历管理与规则解析", "岗位匹配", "投递看板", "每月 60 次 AI 额度"],
        "status": "启用",
        "sort_order": 1,
    },
    {
        "code": "pro",
        "name": "VIP 专业版",
        "price_month": 39,
        "price_year": 358,
        "price_label": "¥39 / 月",
        "period_label": "月付 · 年付 ¥358",
        "quota": 1200,
        "resume_limit": 20,
        "features": ["1200 次 AI 额度", "模拟面试", "简历优化", "优先匹配报告"],
        "status": "启用",
        "sort_order": 2,
    },
]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_plans(db: Session) -> None:
    count = db.query(MembershipPlan).filter(MembershipPlan.is_deleted == 0).count()
    if count:
        return
    for spec in DEFAULT_PLANS:
        db.add(
            MembershipPlan(
                code=spec["code"],
                name=spec["name"],
                price_month=spec["price_month"],
                price_year=spec["price_year"],
                price_label=spec["price_label"],
                period_label=spec["period_label"],
                quota=spec["quota"],
                resume_limit=spec["resume_limit"],
                features_json=json.dumps(spec["features"], ensure_ascii=False),
                status=spec["status"],
                sort_order=spec["sort_order"],
            )
        )
    db.commit()


def _normalize_plan_code(code: str | None) -> str:
    if code in ALLOWED_PLAN_CODES:
        return code or "free"
    # legacy max / campus / *_year → VIP 专业版
    if code and code != "free":
        return "pro"
    return "free"


def _get_or_create_sub(db: Session, user_id: int) -> UserSubscription:
    sub = db.query(UserSubscription).filter(UserSubscription.user_id == user_id).first()
    if sub:
        normalized = _normalize_plan_code(sub.plan_code)
        if sub.plan_code != normalized:
            sub.plan_code = normalized
            db.add(sub)
            db.commit()
            db.refresh(sub)
        return sub
    sub = UserSubscription(
        user_id=user_id,
        plan_code="free",
        status="正常",
        cycle="month",
        started_at=_now(),
        expires_at=None,
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return sub


def _parse_features(raw: str | None) -> list[str]:
    try:
        data = json.loads(raw or "[]")
        return data if isinstance(data, list) else []
    except Exception:  # noqa: BLE001
        return []


def _plan_row(db: Session, code: str) -> MembershipPlan | None:
    return (
        db.query(MembershipPlan)
        .filter(MembershipPlan.code == code, MembershipPlan.is_deleted == 0)
        .first()
    )


def _build_overview(db: Session, user: User) -> MembershipOverview:
    _ensure_plans(db)
    sub = _get_or_create_sub(db, user.id)
    uid = user.id

    # Monthly count — same口径 as require_ai_quota.
    ai_used = count_monthly_ai_usage(db, uid)
    stored_code = _normalize_plan_code(sub.plan_code)
    if sub.plan_code != stored_code:
        sub.plan_code = stored_code
        db.add(sub)
        db.commit()
        db.refresh(sub)
    # Display plan_code from subscription; quota uses effective (pro expiry → free).
    current_code = stored_code
    effective_code = resolve_effective_plan_code(db, uid)
    quota_total = resolve_user_quota(db, uid)
    plan = _plan_row(db, current_code) or _plan_row(db, "free")
    effective_plan = _plan_row(db, effective_code) or plan
    plan_name = plan.name if plan else "免费版"
    if effective_code != current_code and effective_plan:
        # Keep stored plan name; quota already reflects free fallback.
        pass

    usage = {
        "resumes": db.query(Resume).filter(Resume.user_id == uid, Resume.is_deleted == 0).count(),
        "jobs": db.query(JobPosition).filter(JobPosition.user_id == uid, JobPosition.is_deleted == 0).count(),
        "matches": db.query(JobMatchRecord).filter(JobMatchRecord.user_id == uid).count(),
        "applications": db.query(JobApplication)
        .filter(JobApplication.user_id == uid, JobApplication.is_deleted == 0)
        .count(),
        "interviews": db.query(MockInterview)
        .filter(MockInterview.user_id == uid, MockInterview.is_deleted == 0)
        .count(),
        "skills": db.query(UserSkill).filter(UserSkill.user_id == uid, UserSkill.is_deleted == 0).count(),
        "learning_paths": db.query(LearningPath)
        .filter(LearningPath.user_id == uid, LearningPath.is_deleted == 0)
        .count(),
        "study_minutes": int(
            db.query(func.coalesce(func.sum(LearningRecord.duration_minutes), 0))
            .filter(LearningRecord.user_id == uid)
            .scalar()
            or 0
        ),
        "ai_used": ai_used,
        "ai_used_month": ai_used,
        "ai_total": quota_total,
        "used": ai_used,
        "total": quota_total,
    }

    rows = (
        db.query(MembershipPlan)
        .filter(
            MembershipPlan.is_deleted == 0,
            MembershipPlan.status == "启用",
            MembershipPlan.code.in_(ALLOWED_PLAN_CODES),
        )
        .order_by(MembershipPlan.sort_order.asc(), MembershipPlan.id.asc())
        .all()
    )
    # Only free + VIP 专业版
    plans: list[MembershipPlanOut] = []
    for row in rows:
        features = _parse_features(row.features_json)
        plans.append(
            MembershipPlanOut(
                code=row.code,
                name=row.name,
                price_month=row.price_month,
                price_year=row.price_year,
                price_label=row.price_label,
                period_label=row.period_label,
                quota=row.quota,
                resume_limit=row.resume_limit,
                features=features,
                current=row.code == current_code,
                highlighted=row.code == "pro",
            )
        )

    if not plans:
        for spec in DEFAULT_PLANS:
            plans.append(
                MembershipPlanOut(
                    code=spec["code"],
                    name=spec["name"],
                    price_month=spec["price_month"],
                    price_year=spec["price_year"],
                    price_label=spec["price_label"],
                    period_label=spec["period_label"],
                    quota=spec["quota"],
                    resume_limit=spec["resume_limit"],
                    features=list(spec["features"]),
                    current=spec["code"] == current_code,
                    highlighted=spec["code"] == "pro",
                )
            )

    expires = sub.expires_at.isoformat() if sub.expires_at else None
    return MembershipOverview(
        plan_code=current_code,
        plan_name=plan_name,
        status=sub.status or "正常",
        cycle=sub.cycle or "month",
        expires_at=expires,
        usage=usage,
        plans=plans,
    )


@router.get("/overview", response_model=ApiResponse[MembershipOverview])
def membership_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return ApiResponse(data=_build_overview(db, current_user), message="ok")


@router.post("/subscribe", response_model=ApiResponse[MembershipOverview])
def membership_subscribe(
    payload: SubscribeIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _ensure_plans(db)
    cycle = payload.cycle if payload.cycle in {"month", "year"} else "month"
    if payload.plan_code not in ALLOWED_PLAN_CODES:
        raise HTTPException(status_code=400, detail="仅支持免费版与 VIP 专业版")
    plan = _plan_row(db, payload.plan_code)
    if not plan or plan.status != "启用" or plan.is_deleted:
        raise HTTPException(status_code=400, detail="套餐不存在或已停用")

    sub = _get_or_create_sub(db, current_user.id)
    sub.plan_code = plan.code
    sub.cycle = cycle
    sub.status = "正常"
    sub.started_at = _now()
    if plan.code == "free":
        sub.expires_at = None
    else:
        days = 365 if cycle == "year" else 30
        sub.expires_at = _now() + timedelta(days=days)
    db.add(sub)
    db.commit()

    return ApiResponse(
        data=_build_overview(db, current_user),
        message=f"已切换为 {plan.name}（演示开通，无真实扣费）",
    )
