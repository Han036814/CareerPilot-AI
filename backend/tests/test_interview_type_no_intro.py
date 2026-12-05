"""正式模拟面试不再接受「自我介绍」类型；独立 intro-practice 不受影响。"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.schemas.interview import INTERVIEW_TYPES
from app.schemas.resume import (
    EducationItem,
    ProjectItem,
    ResumeBasicInfo,
    ResumeStructuredContent,
    SkillItem,
    WorkItem,
)

API = "/api/v1"


def _register(client: TestClient, tag: str) -> dict:
    email = f"iv_nointro_{uuid.uuid4().hex[:8]}{tag}@example.com"
    phone = f"13{uuid.uuid4().int % 10**9:09d}"
    resp = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Passw0rd!",
            "nickname": f"nointro{tag}",
            "phone": phone,
        },
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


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


def _seed(client: TestClient, h: dict) -> tuple[int, int]:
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
    jid = int(j.json()["data"]["id"])
    return rid, jid


def test_interview_types_exclude_self_intro():
    assert "自我介绍" not in INTERVIEW_TYPES
    for t in ("技术面试", "行为面试", "综合面试", "项目经验面试"):
        assert t in INTERVIEW_TYPES


def test_create_interview_rejects_self_intro_type(client: TestClient):
    h = _register(client, "rej")
    rid, jid = _seed(client, h)
    resp = client.post(
        f"{API}/interviews",
        headers=h,
        json={
            "resume_id": rid,
            "job_id": jid,
            "interview_type": "自我介绍",
            "difficulty": "中级",
            "question_count": 3,
        },
    )
    assert resp.status_code == 400, resp.text
    assert "面试类型" in resp.text


def test_create_other_interview_types_still_ok(client: TestClient):
    h = _register(client, "ok")
    rid, jid = _seed(client, h)
    for t in ("技术面试", "行为面试", "综合面试", "项目经验面试"):
        resp = client.post(
            f"{API}/interviews",
            headers=h,
            json={
                "resume_id": rid,
                "job_id": jid,
                "interview_type": t,
                "difficulty": "中级",
                "question_count": 4,
            },
        )
        assert resp.status_code == 200, f"{t}: {resp.text}"
        assert resp.json()["data"]["interview_type"] == t


def test_intro_practice_module_still_creates(client: TestClient):
    """独立自我介绍训练模块不受正式面试类型移除影响。"""
    h = _register(client, "ip")
    resp = client.post(f"{API}/intro-practices", headers=h, json={})
    assert resp.status_code == 200, resp.text
    assert "自我介绍训练" in resp.json()["data"]["title"]
