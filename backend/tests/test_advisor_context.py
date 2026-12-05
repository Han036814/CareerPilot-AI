"""Advisor context enrichment: resume / skills / stats / related jobs."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.ai.career_advisor import CareerAdvisor
from app.core.database import SessionLocal
from app.models.interview import MockInterview
from app.models.job import JobPosition
from app.models.resume import Resume
from app.models.skill import UserSkill
from app.models.user import User
from app.services.advisor_service import AdvisorService

API = "/api/v1"


def _register(client: TestClient, tag: str) -> tuple[dict, int]:
    email = f"adv_ctx_{uuid.uuid4().hex[:8]}{tag}@example.com"
    phone = f"13{uuid.uuid4().int % 10**9:09d}"
    resp = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Passw0rd!",
            "nickname": f"顾问{tag}",
            "phone": phone,
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    return {"Authorization": f"Bearer {data['access_token']}"}, int(data["user"]["id"])


def _set_target_position(user_id: int, target: str) -> None:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        assert user is not None
        if user.profile is None:
            from app.models.user import UserProfile

            user.profile = UserProfile(user_id=user.id)
        user.profile.target_position = target
        db.add(user.profile)
        db.commit()
    finally:
        db.close()


def test_build_context_with_resume_skills_and_jobs(client: TestClient):
    h, uid = _register(client, "full")
    _set_target_position(uid, "Java 后端")

    r = client.post(
        f"{API}/resumes",
        headers=h,
        json={
            "title": "张三的简历",
            "content": {
                "basic": {"name": "张三", "email": "z@e.com", "target_position": "Java 后端"},
                "education": [],
                "work_experience": [
                    {
                        "company": "某云",
                        "title": "后端",
                        "start_date": "2022.01",
                        "end_date": "至今",
                        "description": "负责 Java Spring Boot 微服务",
                    }
                ],
                "projects": [],
                "skills": [{"name": "Java"}, {"name": "Spring Boot"}],
                "self_evaluation": "熟悉分布式",
            },
        },
    )
    assert r.status_code == 200, r.text
    rid = int(r.json()["data"]["id"])

    # Ensure raw_text exists for resume_text path.
    db = SessionLocal()
    try:
        resume = db.query(Resume).filter(Resume.id == rid).first()
        assert resume is not None
        resume.raw_text = "张三｜Java 后端｜Spring Boot｜某云工作经历｜熟悉分布式"
        db.add(resume)
        db.add(
            UserSkill(
                user_id=uid,
                skill_name="Java",
                skill_canonical="java",
                category="language",
                status="evidenced",
                source="user_manual",
            )
        )
        db.add(
            UserSkill(
                user_id=uid,
                skill_name="MySQL",
                skill_canonical="mysql",
                category="database",
                status="evidenced",
                source="user_manual",
            )
        )
        db.add(
            JobPosition(
                user_id=uid,
                title="Java 后端开发工程师",
                company_name="星河科技",
                location="杭州",
                salary_text="20-35K",
                description="负责 Java 后端服务开发与性能优化，要求熟悉 Spring Cloud。",
                requirements="精通 Java、Spring Boot、MySQL",
                required_skills_json=json.dumps(["Java", "Spring Boot", "MySQL"], ensure_ascii=False),
                source="demo",
                status="active",
                is_deleted=0,
            )
        )
        db.add(
            MockInterview(
                user_id=uid,
                resume_id=rid,
                title="Java 技术面",
                interview_type="技术面试",
                difficulty="中级",
                question_count=4,
                status="submitted",
                evaluation_status="completed",
                evaluation_json=json.dumps({"overall_score": 86.5}, ensure_ascii=False),
                resume_snapshot_json="{}",
                job_snapshot_json="{}",
                submitted_at=datetime.now(timezone.utc),
                is_deleted=0,
            )
        )
        db.commit()
    finally:
        db.close()

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == uid).first()
        assert user is not None
        ctx = AdvisorService(db).build_context(user)
    finally:
        db.close()

    assert ctx["resume_title"] == "张三的简历"
    assert ctx["resume_text"] and "Java 后端" in ctx["resume_text"]
    assert ctx["skill_names"]
    assert "Java" in ctx["skill_names"]
    assert "MySQL" in ctx["skill_names"]
    assert ctx["stats"]["interviews"] >= 1
    assert ctx["stats"]["latest_interview_score"] == 86.5
    assert isinstance(ctx["related_jobs"], list) and len(ctx["related_jobs"]) >= 1
    job0 = ctx["related_jobs"][0]
    assert job0["company_name"] == "星河科技"
    assert "Java" in job0["title"]

    prompt = CareerAdvisor._build_system_prompt(ctx)
    assert "【用户最新简历】" in prompt
    assert "张三的简历" in prompt or "Java 后端" in prompt
    assert "【相关岗位参考】" in prompt
    assert "星河科技" in prompt
    assert "最近面试得分=86.5" in prompt


def test_build_context_without_resume_does_not_fabricate(client: TestClient):
    _h, uid = _register(client, "empty")
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == uid).first()
        assert user is not None
        ctx = AdvisorService(db).build_context(user)
    finally:
        db.close()

    assert ctx["resume_title"] is None
    assert ctx["resume_text"] is None
    assert ctx["skill_names"] is None
    assert ctx["related_jobs"] == []
    assert ctx["stats"]["applications"] == 0
    assert ctx["stats"]["interviews"] == 0
    assert ctx["stats"]["matches"] == 0
    assert ctx["stats"]["latest_interview_score"] is None

    prompt = CareerAdvisor._build_system_prompt(ctx)
    assert "【用户最新简历】" not in prompt
    assert "【相关岗位参考】" not in prompt
    # Profile nickname block may still exist.
    assert "不得编造" in prompt or "不要虚构" in prompt


def test_related_jobs_fallback_by_skills(client: TestClient):
    h, uid = _register(client, "sk")
    # No target_position — rely on skill LIKE.
    db = SessionLocal()
    try:
        db.add(
            UserSkill(
                user_id=uid,
                skill_name="Python",
                skill_canonical="python",
                category="language",
                status="evidenced",
                source="user_manual",
            )
        )
        db.add(
            JobPosition(
                user_id=uid,
                title="高级 Python 工程师",
                company_name="深空数据",
                location="深圳",
                salary_min=25000,
                salary_max=40000,
                description="Python 数据平台与 API 研发",
                required_skills_json=json.dumps(["Python", "FastAPI"], ensure_ascii=False),
                source="seed",
                status="active",
                is_deleted=0,
            )
        )
        db.commit()
    finally:
        db.close()

    # Also create via API path not required; context uses DB rows.
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == uid).first()
        assert user is not None
        ctx = AdvisorService(db).build_context(user)
    finally:
        db.close()

    assert ctx["skill_names"] and "Python" in ctx["skill_names"]
    assert any(j.get("company_name") == "深空数据" for j in ctx["related_jobs"])
    assert any("25" in str(j.get("salary_text") or "") for j in ctx["related_jobs"])
