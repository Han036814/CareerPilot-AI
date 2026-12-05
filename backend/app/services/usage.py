"""AI usage logging and monthly quota helpers."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.admin import AiUsageLog, MembershipPlan, UserSubscription
from app.models.user import User

logger = logging.getLogger(__name__)

DEFAULT_FREE_QUOTA = 60


def month_start_utc(now: datetime | None = None) -> datetime:
    ref = now or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)
    else:
        ref = ref.astimezone(timezone.utc)
    return datetime(ref.year, ref.month, 1, tzinfo=timezone.utc)


def count_monthly_ai_usage(db: Session, user_id: int, *, now: datetime | None = None) -> int:
    start = month_start_utc(now)
    return (
        db.query(AiUsageLog)
        .filter(AiUsageLog.user_id == user_id, AiUsageLog.created_at >= start)
        .count()
    )


def _aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def resolve_effective_plan_code(db: Session, user_id: int) -> str:
    """Return active plan code for quota: pro only when not expired; else free."""
    sub = db.query(UserSubscription).filter(UserSubscription.user_id == user_id).first()
    if not sub:
        return "free"
    code = (sub.plan_code or "free").strip().lower()
    if code in {"max", "campus"} or (code and code != "free" and code != "pro"):
        code = "pro"
    if code != "pro":
        return "free"
    if sub.expires_at is None:
        return "free"
    if _aware(sub.expires_at) > datetime.now(timezone.utc):
        return "pro"
    return "free"


def resolve_user_quota(db: Session, user_id: int) -> int:
    code = resolve_effective_plan_code(db, user_id)
    plan = (
        db.query(MembershipPlan)
        .filter(MembershipPlan.code == code, MembershipPlan.is_deleted == 0)
        .first()
    )
    if plan and plan.quota is not None:
        return int(plan.quota)
    return DEFAULT_FREE_QUOTA


def make_usage_meta(user_id: int, feature: str) -> dict[str, Any]:
    return {"user_id": int(user_id), "feature": str(feature)}


def record_ai_usage(
    user_id: int | None,
    feature: str,
    model: str,
    tokens: int,
    latency_ms: int,
    status: str,
) -> None:
    """Write one AiUsageLog row in an isolated session. Never raises to callers."""
    if user_id is None:
        return
    db: Session | None = None
    try:
        db = SessionLocal()
        row = AiUsageLog(
            user_id=int(user_id),
            user_label="",
            feature=(feature or "unknown")[:64],
            model=(model or "unknown")[:128],
            tokens=max(0, int(tokens or 0)),
            latency_ms=max(0, int(latency_ms or 0)),
            cost=Decimal("0"),
            status=(status or "成功")[:32],
            request_id=None,
        )
        db.add(row)
        db.commit()
    except Exception:  # noqa: BLE001
        logger.warning("record_ai_usage failed", exc_info=True)
        if db is not None:
            try:
                db.rollback()
            except Exception:  # noqa: BLE001
                pass
    finally:
        if db is not None:
            try:
                db.close()
            except Exception:  # noqa: BLE001
                pass
