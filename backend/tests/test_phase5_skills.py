"""Phase 5 Stage 1 — skill profile tests."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient


API = "/api/v1"


def _register(client: TestClient, suffix: str = "") -> dict:
    email = f"p5s_{uuid.uuid4().hex[:10]}{suffix}@example.com"
    resp = client.post(
        f"{API}/auth/register",
        json={"email": email, "password": "Career123", "nickname": f"P5S{suffix}"},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _resume(client: TestClient, h: dict) -> int:
    resp = client.post(
        f"{API}/resumes",
        headers=h,
        json={
            "title": "P5简历",
            "content": {
                "basic": {"name": "测", "email": "t@e.com", "target_position": "后端"},
                "education": [],
                "work_experience": [
                    {
                        "company": "C",
                        "title": "Dev",
                        "start_date": "2022.07",
                        "end_date": "至今",
                        "description": "Python FastAPI MySQL",
                    }
                ],
                "projects": [{"name": "P", "role": "Dev", "description": "Vue Redis"}],
                "skills": [
                    {"name": "Python", "level": ""},
                    {"name": "FastAPI", "level": ""},
                    {"name": "MySQL", "level": ""},
                ],
                "certificates": [],
                "self_evaluation": "",
                "extraction_notes": [],
            },
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["id"]


def test_skill_crud_and_history(client: TestClient):
    h = _register(client, "crud")
    created = client.post(
        f"{API}/skills",
        headers=h,
        json={"skill_name": "Docker", "category": "devops", "status": "to_learn"},
    )
    assert created.status_code == 200, created.text
    skill = created.json()["data"]
    assert skill["status"] == "to_learn"
    assert skill["source"] == "user_manual"
    sid = skill["id"]

    listed = client.get(f"{API}/skills", headers=h)
    assert listed.status_code == 200
    assert any(x["id"] == sid for x in listed.json()["data"])

    updated = client.put(
        f"{API}/skills/{sid}",
        headers=h,
        json={"note": "准备容器化", "category": "devops"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["note"] == "准备容器化"

    # cannot set confirmed via PUT
    bad = client.put(f"{API}/skills/{sid}", headers=h, json={"status": "confirmed"})
    assert bad.status_code == 400

    confirmed = client.post(f"{API}/skills/{sid}/confirm", headers=h, json={"note": "我确认会用"})
    assert confirmed.status_code == 200
    assert confirmed.json()["data"]["status"] == "confirmed"
    assert confirmed.json()["data"]["source"] == "user_confirmed"

    hist = client.get(f"{API}/skills/history", headers=h, params={"skill_id": sid})
    assert hist.status_code == 200
    statuses = [x["to_status"] for x in hist.json()["data"]]
    assert "confirmed" in statuses

    deleted = client.delete(f"{API}/skills/{sid}", headers=h)
    assert deleted.status_code == 200
    assert client.get(f"{API}/skills/{sid}", headers=h).status_code == 404

    # soft-delete then re-add same skill must work (unique key uses generated active key)
    again = client.post(
        f"{API}/skills",
        headers=h,
        json={"skill_name": "Docker", "category": "devops", "status": "to_learn"},
    )
    assert again.status_code == 200, again.text


def test_skill_isolation(client: TestClient):
    h1 = _register(client, "a")
    h2 = _register(client, "b")
    sid = client.post(
        f"{API}/skills", headers=h1, json={"skill_name": "Kubernetes", "status": "to_learn"}
    ).json()["data"]["id"]
    assert client.get(f"{API}/skills/{sid}", headers=h2).status_code == 404
    assert client.delete(f"{API}/skills/{sid}", headers=h2).status_code == 404


def test_sync_from_resume_evidenced_not_confirmed(client: TestClient):
    h = _register(client, "sync")
    rid = _resume(client, h)
    sync = client.post(f"{API}/skills/sync-from-resume", headers=h, json={"resume_id": rid})
    assert sync.status_code == 200, sync.text
    data = sync.json()["data"]
    assert data["created"] >= 3
    for s in data["skills"]:
        assert s["status"] == "evidenced"
        assert s["source"] == "resume_extracted"
        assert s["status"] != "confirmed"

    overview = client.get(f"{API}/skills/overview", headers=h)
    assert overview.status_code == 200
    ov = overview.json()["data"]
    assert ov["total"] >= 3
    assert ov["evidenced_count"] >= 3
    assert ov["confirmed_count"] == 0


def test_skills_require_auth(client: TestClient):
    assert client.get(f"{API}/skills").status_code == 401
    assert client.get(f"{API}/skills/overview").status_code == 401

def test_gap_analysis_reuses_phase3_and_isolates(client: TestClient):
    h1 = _register(client, "g1")
    h2 = _register(client, "g2")
    rid = _resume(client, h1)
    job = client.post(
        f"{API}/jobs",
        headers=h1,
        json={
            "title": "后端工程师",
            "company_name": "GapCo",
            "required_skills": ["Python", "FastAPI", "MySQL", "Redis", "Docker"],
            "nice_to_have_skills": ["Kubernetes"],
            "responsibilities": "开发 API",
            "requirements": "熟悉 Python",
        },
    )
    assert job.status_code == 200, job.text
    jid = job.json()["data"]["id"]

    before = client.get(f"{API}/matching", headers=h1).json()["data"]["total"]
    gap = client.post(
        f"{API}/skills/gap-analysis",
        headers=h1,
        json={"resume_id": rid, "job_id": jid},
    )
    assert gap.status_code == 200, gap.text
    data = gap.json()["data"]
    assert data["match_id"] is not None
    assert data["result"]["match_algorithm_version"] == "rule-match-v1"
    assert data["result"]["phase3_skill_gap"]["required_total"] >= 1
    # Redis/Docker should appear in to_improve (missing on resume)
    missing_names = {x["skill"] for x in data["result"]["to_improve"]}
    assert "Redis" in missing_names or "Docker" in missing_names
    # evidenced should include Python-like skills
    assert len(data["result"]["evidenced"]) >= 1
    after = client.get(f"{API}/matching", headers=h1).json()["data"]["total"]
    assert after == before + 1  # new match, no overwrite

    # isolation
    assert client.get(f"{API}/skills/gap-analysis/{data['id']}", headers=h2).status_code == 404

    # fetch again
    got = client.get(f"{API}/skills/gap-analysis/{data['id']}", headers=h1)
    assert got.status_code == 200
    assert got.json()["data"]["id"] == data["id"]


def test_gap_analysis_with_confirmed_skill(client: TestClient):
    """Confirmed skill not in job gap must land in user_confirmed without ValidationError."""
    h = _register(client, "gcf")
    rid = _resume(client, h)
    job = client.post(
        f"{API}/jobs",
        headers=h,
        json={
            "title": "后端工程师",
            "company_name": "ConfirmGapCo",
            "required_skills": ["Python", "FastAPI"],
            "nice_to_have_skills": [],
            "responsibilities": "开发 API",
            "requirements": "熟悉 Python",
        },
    )
    assert job.status_code == 200, job.text
    jid = job.json()["data"]["id"]

    created = client.post(
        f"{API}/skills",
        headers=h,
        json={"skill_name": "Java", "category": "programming_language", "status": "to_learn"},
    )
    assert created.status_code == 200, created.text
    sid = created.json()["data"]["id"]
    confirmed = client.post(f"{API}/skills/{sid}/confirm", headers=h, json={"note": "会用"})
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["data"]["status"] == "confirmed"

    gap = client.post(
        f"{API}/skills/gap-analysis",
        headers=h,
        json={"resume_id": rid, "job_id": jid},
    )
    assert gap.status_code == 200, gap.text
    confirmed_skills = gap.json()["data"]["result"]["user_confirmed"]
    java = next((x for x in confirmed_skills if x["skill"] == "Java" or x["canonical"] == "java"), None)
    assert java is not None, confirmed_skills
    assert java["priority_reason"] == "用户确认掌握，但不在本岗位差距清单中"
    assert java["why_learn"] == "可按需写入简历"
    assert java["source_jobs"] == []
