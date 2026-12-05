"""AI monthly quota gate + usage logging."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.v1.membership import _ensure_plans
from app.core.database import SessionLocal
from app.models.admin import AiUsageLog, MembershipPlan, UserSubscription
from app.models.user import User
from app.schemas.resume import (
    EducationItem,
    ProjectItem,
    ResumeBasicInfo,
    ResumeStructuredContent,
    SkillItem,
    WorkItem,
)
from app.services.usage import (
    count_monthly_ai_usage,
    record_ai_usage,
    resolve_effective_plan_code,
    resolve_user_quota,
)

API = "/api/v1"


def _register(client: TestClient, tag: str) -> tuple[dict, int]:
    email = f"quota_{uuid.uuid4().hex[:8]}{tag}@example.com"
    phone = f"13{uuid.uuid4().int % 10**9:09d}"
    resp = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Passw0rd!",
            "nickname": f"quota{tag}",
            "phone": phone,
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    token = data["access_token"]
    user_id = int(data["user"]["id"])
    return {"Authorization": f"Bearer {token}"}, user_id


def _resume_content() -> dict:
    return ResumeStructuredContent(
        basic=ResumeBasicInfo(name="测", email="t@e.com", target_position="后端"),
        education=[
            EducationItem(
                school="U",
                degree="本科",
                major="CS",
                start_date="2018.09",
                end_date="2022.06",
            )
        ],
        work_experience=[
            WorkItem(
                company="C",
                title="Dev",
                start_date="2022.07",
                end_date="至今",
                description="Python FastAPI MySQL",
            )
        ],
        projects=[ProjectItem(name="P", role="Dev", description="FastAPI Vue MySQL")],
        skills=[SkillItem(name="Python"), SkillItem(name="FastAPI")],
        self_evaluation="负责",
    ).model_dump()


def _seed_resume_job(client: TestClient, h: dict) -> tuple[int, int]:
    r = client.post(
        f"{API}/resumes",
        headers=h,
        json={"title": "简历", "content": _resume_content()},
    )
    assert r.status_code == 200, r.text
    rid = int(r.json()["data"]["id"])
    j = client.post(
        f"{API}/jobs",
        headers=h,
        json={
            "title": "后端工程师",
            "company_name": "Demo",
            "description": "Python FastAPI",
            "requirements": "Python",
            "required_skills": ["Python"],
        },
    )
    assert j.status_code == 200, j.text
    return rid, int(j.json()["data"]["id"])


def _seed_usage(user_id: int, n: int, *, feature: str = "resume_analyze") -> None:
    db = SessionLocal()
    try:
        for i in range(n):
            db.add(
                AiUsageLog(
                    user_id=user_id,
                    user_label="",
                    feature=feature,
                    model="test-model",
                    tokens=10,
                    latency_ms=5,
                    cost=Decimal("0"),
                    status="成功",
                )
            )
        db.commit()
    finally:
        db.close()


def _ensure_plan_rows() -> None:
    db = SessionLocal()
    try:
        _ensure_plans(db)
        # Force known quotas if rows already exist from other seeds.
        for code, quota in (("free", 60), ("pro", 1200)):
            row = (
                db.query(MembershipPlan)
                .filter(MembershipPlan.code == code, MembershipPlan.is_deleted == 0)
                .first()
            )
            if row:
                row.quota = quota
                row.status = "启用"
                db.add(row)
        db.commit()
    finally:
        db.close()


def _set_subscription(
    user_id: int,
    *,
    plan_code: str,
    expires_at: datetime | None,
) -> None:
    db = SessionLocal()
    try:
        sub = db.query(UserSubscription).filter(UserSubscription.user_id == user_id).first()
        if not sub:
            sub = UserSubscription(user_id=user_id)
        sub.plan_code = plan_code
        sub.status = "正常"
        sub.cycle = "month"
        sub.started_at = datetime.now(timezone.utc)
        sub.expires_at = expires_at
        db.add(sub)
        db.commit()
    finally:
        db.close()


def _promote_admin(user_id: int) -> None:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        assert user is not None
        user.role = "admin"
        db.add(user)
        db.commit()
    finally:
        db.close()


@pytest.fixture(autouse=True)
def _plans():
    _ensure_plan_rows()
    yield


def test_record_ai_usage_success_and_failure_persist(client: TestClient):
    _h, uid = _register(client, "log")
    db = SessionLocal()
    try:
        before = db.query(AiUsageLog).filter(AiUsageLog.user_id == uid).count()
    finally:
        db.close()

    record_ai_usage(uid, "advisor_chat", "qwen-plus", 123, 45, "成功")
    record_ai_usage(uid, "advisor_chat", "qwen-plus", 0, 12, "失败")

    db = SessionLocal()
    try:
        rows = (
            db.query(AiUsageLog)
            .filter(AiUsageLog.user_id == uid)
            .order_by(AiUsageLog.id.desc())
            .limit(2)
            .all()
        )
        assert len(rows) >= 2
        statuses = {r.status for r in rows[:2]}
        assert "成功" in statuses
        assert "失败" in statuses
        after = db.query(AiUsageLog).filter(AiUsageLog.user_id == uid).count()
        assert after == before + 2
        ok = next(r for r in rows if r.status == "成功")
        assert ok.tokens == 123
        assert ok.latency_ms == 45
        assert ok.feature == "advisor_chat"
    finally:
        db.close()


def test_record_ai_usage_db_fault_does_not_raise(monkeypatch):
    boom = MagicMock(side_effect=RuntimeError("db down"))
    monkeypatch.setattr("app.services.usage.SessionLocal", boom)
    record_ai_usage(1, "asr", "paraformer", 0, 1, "失败")  # must not raise


def test_free_user_under_quota_can_call_ai_endpoint(client: TestClient):
    h, uid = _register(client, "ok")
    _set_subscription(uid, plan_code="free", expires_at=None)
    _seed_usage(uid, 10)
    rid, _jid = _seed_resume_job(client, h)
    resp = client.post(f"{API}/resumes/{rid}/analyze", headers=h)
    assert resp.status_code == 200, resp.text


def test_free_user_over_quota_gets_403(client: TestClient):
    h, uid = _register(client, "full")
    _set_subscription(uid, plan_code="free", expires_at=None)
    _seed_usage(uid, 60)
    rid, _jid = _seed_resume_job(client, h)
    resp = client.post(f"{API}/resumes/{rid}/analyze", headers=h)
    assert resp.status_code == 403, resp.text
    assert "本月 AI 额度已用完" in resp.text
    assert "60/60" in resp.text


def test_admin_exempt_from_quota(client: TestClient):
    h, uid = _register(client, "adm")
    _promote_admin(uid)
    _set_subscription(uid, plan_code="free", expires_at=None)
    _seed_usage(uid, 60)
    rid, _jid = _seed_resume_job(client, h)
    resp = client.post(f"{API}/resumes/{rid}/analyze", headers=h)
    assert resp.status_code == 200, resp.text


def test_pro_active_uses_1200_quota(client: TestClient):
    h, uid = _register(client, "pro")
    _set_subscription(
        uid,
        plan_code="pro",
        expires_at=datetime.now(timezone.utc) + timedelta(days=10),
    )
    db = SessionLocal()
    try:
        assert resolve_effective_plan_code(db, uid) == "pro"
        assert resolve_user_quota(db, uid) == 1200
        used = count_monthly_ai_usage(db, uid)
    finally:
        db.close()
    _seed_usage(uid, 60)
    rid, _jid = _seed_resume_job(client, h)
    resp = client.post(f"{API}/resumes/{rid}/analyze", headers=h)
    assert resp.status_code == 200, resp.text
    ov = client.get(f"{API}/membership/overview", headers=h)
    assert ov.status_code == 200, ov.text
    usage = ov.json()["data"]["usage"]
    assert usage["ai_used"] == used + 60
    assert usage["ai_used_month"] == usage["ai_used"]
    assert usage["ai_total"] == 1200


def test_pro_expired_falls_back_to_free_60(client: TestClient):
    h, uid = _register(client, "exp")
    _set_subscription(
        uid,
        plan_code="pro",
        expires_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    db = SessionLocal()
    try:
        assert resolve_effective_plan_code(db, uid) == "free"
        assert resolve_user_quota(db, uid) == 60
    finally:
        db.close()
    _seed_usage(uid, 60)
    rid, _jid = _seed_resume_job(client, h)
    resp = client.post(f"{API}/resumes/{rid}/analyze", headers=h)
    assert resp.status_code == 403, resp.text
    assert "本月 AI 额度已用完" in resp.text


def test_membership_overview_monthly_口径(client: TestClient):
    h, uid = _register(client, "ov")
    _set_subscription(uid, plan_code="free", expires_at=None)
    _seed_usage(uid, 3)
    # Old logs outside month should not count — insert with forced created_at if column writable.
    db = SessionLocal()
    try:
        old = AiUsageLog(
            user_id=uid,
            user_label="",
            feature="old",
            model="m",
            tokens=1,
            latency_ms=1,
            cost=Decimal("0"),
            status="成功",
        )
        db.add(old)
        db.flush()
        # Best-effort: set created_at to previous month.
        old.created_at = datetime.now(timezone.utc).replace(day=1) - timedelta(days=5)
        db.add(old)
        db.commit()
        monthly = count_monthly_ai_usage(db, uid)
    finally:
        db.close()

    ov = client.get(f"{API}/membership/overview", headers=h)
    assert ov.status_code == 200, ov.text
    usage = ov.json()["data"]["usage"]
    assert usage["ai_used"] == monthly
    assert usage["ai_used_month"] == monthly
    assert usage["ai_total"] == 60
