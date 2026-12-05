"""P0 intro-practice module: CRUD + auth isolation."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

API = "/api/v1"


def _register(client: TestClient, suffix: str = "") -> dict:
    email = f"intro_{uuid.uuid4().hex[:10]}{suffix}@example.com"
    phone = f"1{uuid.uuid4().int % 10**10:010d}"
    resp = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Career123",
            "nickname": f"自介用户{suffix or 'A'}",
            "phone": phone,
        },
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _create_resume(client: TestClient, h: dict, title: str = "自介简历") -> int:
    resp = client.post(
        f"{API}/resumes",
        headers=h,
        json={
            "title": title,
            "content": {
                "basic": {"name": "测", "email": "t@e.com", "target_position": "后端"},
                "education": [],
                "work_experience": [],
                "projects": [],
                "skills": [{"name": "Python"}],
                "self_evaluation": "",
            },
        },
    )
    assert resp.status_code == 200, resp.text
    return int(resp.json()["data"]["id"])


def _create_job(client: TestClient, h: dict, title: str = "后端工程师") -> int:
    resp = client.post(
        f"{API}/jobs",
        headers=h,
        json={
            "title": title,
            "company_name": "自介公司",
            "location": "上海",
            "education_requirement": "本科",
            "years_min": 1,
            "years_text": "1年",
            "required_skills": ["Python"],
            "responsibilities": "开发",
            "requirements": "Python",
        },
    )
    assert resp.status_code == 200, resp.text
    return int(resp.json()["data"]["id"])


def test_create_and_list_own_sessions(client: TestClient):
    h = _register(client, "c")
    resume_id = _create_resume(client, h)
    job_id = _create_job(client, h)

    created = client.post(
        f"{API}/intro-practices",
        headers=h,
        json={"resume_id": resume_id, "job_id": job_id},
    )
    assert created.status_code == 200, created.text
    data = created.json()["data"]
    assert data["status"] == "ready"
    assert data["resume_id"] == resume_id
    assert data["job_id"] == job_id
    assert data["analysis_ready"] is False
    assert data["overall_score"] is None
    assert "自我介绍训练" in data["title"]

    listed = client.get(f"{API}/intro-practices", headers=h)
    assert listed.status_code == 200
    body = listed.json()["data"]
    assert body["total"] >= 1
    assert any(x["id"] == data["id"] for x in body["items"])


def test_get_detail(client: TestClient):
    h = _register(client, "g")
    created = client.post(f"{API}/intro-practices", headers=h, json={})
    assert created.status_code == 200
    sid = created.json()["data"]["id"]

    detail = client.get(f"{API}/intro-practices/{sid}", headers=h)
    assert detail.status_code == 200
    assert detail.json()["data"]["id"] == sid
    assert detail.json()["data"]["status"] == "ready"


def test_update_session(client: TestClient):
    h = _register(client, "u")
    sid = client.post(f"{API}/intro-practices", headers=h, json={}).json()["data"]["id"]

    updated = client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={"title": "更新后的训练", "duration_ms": 90000, "status": "completed"},
    )
    assert updated.status_code == 200, updated.text
    data = updated.json()["data"]
    assert data["title"] == "更新后的训练"
    assert data["duration_ms"] == 90000
    assert data["status"] == "completed"


def test_delete_session(client: TestClient):
    h = _register(client, "d")
    sid = client.post(f"{API}/intro-practices", headers=h, json={}).json()["data"]["id"]

    deleted = client.delete(f"{API}/intro-practices/{sid}", headers=h)
    assert deleted.status_code == 200

    again = client.get(f"{API}/intro-practices/{sid}", headers=h)
    assert again.status_code == 404


def test_unauthenticated_rejected(client: TestClient):
    resp = client.get(f"{API}/intro-practices")
    assert resp.status_code in (401, 403)


def test_user_b_cannot_read_user_a(client: TestClient):
    ha = _register(client, "a")
    hb = _register(client, "b")
    sid = client.post(f"{API}/intro-practices", headers=ha, json={}).json()["data"]["id"]

    resp = client.get(f"{API}/intro-practices/{sid}", headers=hb)
    assert resp.status_code == 404


def test_user_b_cannot_update_user_a(client: TestClient):
    ha = _register(client, "ua")
    hb = _register(client, "ub")
    sid = client.post(f"{API}/intro-practices", headers=ha, json={}).json()["data"]["id"]

    resp = client.put(
        f"{API}/intro-practices/{sid}",
        headers=hb,
        json={"title": "恶意修改"},
    )
    assert resp.status_code == 404


def test_user_b_cannot_delete_user_a(client: TestClient):
    ha = _register(client, "da")
    hb = _register(client, "db")
    sid = client.post(f"{API}/intro-practices", headers=ha, json={}).json()["data"]["id"]

    resp = client.delete(f"{API}/intro-practices/{sid}", headers=hb)
    assert resp.status_code == 404

    still = client.get(f"{API}/intro-practices/{sid}", headers=ha)
    assert still.status_code == 200


def test_resume_and_job_ownership_validation(client: TestClient):
    ha = _register(client, "oa")
    hb = _register(client, "ob")
    resume_b = _create_resume(client, hb, "B的简历")
    job_b = _create_job(client, hb, "B的岗位")

    bad_resume = client.post(
        f"{API}/intro-practices",
        headers=ha,
        json={"resume_id": resume_b},
    )
    assert bad_resume.status_code == 404

    bad_job = client.post(
        f"{API}/intro-practices",
        headers=ha,
        json={"job_id": job_b},
    )
    assert bad_job.status_code == 404

    free = client.post(f"{API}/intro-practices", headers=ha, json={})
    assert free.status_code == 200
    assert free.json()["data"]["resume_id"] is None
    assert free.json()["data"]["job_id"] is None
