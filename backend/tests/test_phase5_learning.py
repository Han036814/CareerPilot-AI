"""Phase 5 learning path / tasks / analytics tests."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.services.skill_dependency_service import SkillDependencyService


API = "/api/v1"


def _register(client: TestClient, suffix: str = "") -> dict:
    email = f"p5l_{uuid.uuid4().hex[:10]}{suffix}@example.com"
    resp = client.post(
        f"{API}/auth/register",
        json={"email": email, "password": "Career123", "nickname": f"P5L{suffix}"},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _resume_job(client: TestClient, h: dict) -> tuple[int, int]:
    rid = client.post(
        f"{API}/resumes",
        headers=h,
        json={
            "title": "L简历",
            "content": {
                "basic": {"name": "测", "email": "t@e.com", "target_position": "后端"},
                "education": [],
                "work_experience": [
                    {
                        "company": "C",
                        "title": "Dev",
                        "start_date": "2022",
                        "end_date": "至今",
                        "description": "Python",
                    }
                ],
                "projects": [],
                "skills": [{"name": "Python", "level": ""}],
                "certificates": [],
                "self_evaluation": "",
                "extraction_notes": [],
            },
        },
    ).json()["data"]["id"]
    jid = client.post(
        f"{API}/jobs",
        headers=h,
        json={
            "title": "后端",
            "company_name": "LearnCo",
            "required_skills": ["Python", "FastAPI", "MySQL", "Redis"],
            "nice_to_have_skills": ["Docker"],
            "responsibilities": "API",
            "requirements": "Python",
        },
    ).json()["data"]["id"]
    return rid, jid


def test_dependency_cycle_detection():
    assert SkillDependencyService.would_create_cycle([(1, 2), (2, 3)], (3, 1)) is True
    assert SkillDependencyService.would_create_cycle([(1, 2), (2, 3)], (3, 4)) is False


def test_create_path_rule_generated_and_progress(client: TestClient):
    h = _register(client, "path")
    rid, jid = _resume_job(client, h)
    created = client.post(
        f"{API}/learning/paths",
        headers=h,
        json={
            "resume_id": rid,
            "job_id": jid,
            "daily_minutes": 60,
            "intensity": "medium",
            "name": "后端补齐",
        },
    )
    assert created.status_code == 200, created.text
    data = created.json()["data"]
    assert data["plan_source"] == "rule_generated"
    assert "规则算法" in data["disclaimer"]
    assert data["total_tasks"] >= 1
    assert data["completed_tasks"] == 0
    assert data["progress_percent"] == 0
    assert len(data["tasks"]) == data["total_tasks"]
    pid = data["id"]

    # pick a task with no deps
    task = next(t for t in data["tasks"] if not t["depends_on_task_ids"])
    tid = task["id"]
    started = client.post(f"{API}/learning/tasks/{tid}/start", headers=h)
    assert started.status_code == 200
    assert started.json()["data"]["status"] == "learning"

    # completing does NOT auto-confirm skill
    done = client.post(f"{API}/learning/tasks/{tid}/complete", headers=h)
    assert done.status_code == 200
    assert "不会自动" in done.json()["data"]["confirm_skill_hint"]
    path_after = done.json()["data"]["path"]
    assert path_after["completed_tasks"] == 1
    assert path_after["total_tasks"] == data["total_tasks"]
    assert path_after["progress_percent"] > 0

    skills = client.get(f"{API}/skills", headers=h).json()["data"]
    # if skill row exists for completed task, it must not be confirmed unless user confirmed
    for s in skills:
        if s["skill_canonical"] == task["skill_canonical"]:
            assert s["status"] != "confirmed" or s["source"] == "user_confirmed"

    # skip another task — not counted completed
    other = next((t for t in data["tasks"] if t["id"] != tid), None)
    if other:
        client.post(f"{API}/learning/tasks/{other['id']}/start", headers=h)
        skipped = client.post(f"{API}/learning/tasks/{other['id']}/skip", headers=h)
        assert skipped.status_code == 200
        p = skipped.json()["data"]["path"]
        assert p["completed_tasks"] == 1  # skip does not increase

    # pause / resume
    assert client.post(f"{API}/learning/paths/{pid}/pause", headers=h).status_code == 200
    assert client.post(f"{API}/learning/paths/{pid}/resume", headers=h).status_code == 200

    # record
    rec = client.post(
        f"{API}/learning/tasks/{tid}/records",
        headers=h,
        json={"duration_minutes": 45, "notes": "练习 CRUD", "practice_url": "https://example.com/repo"},
    )
    assert rec.status_code == 200, rec.text
    assert rec.json()["data"]["duration_minutes"] == 45

    # analytics
    ov = client.get(f"{API}/learning/analytics/overview", headers=h)
    assert ov.status_code == 200
    assert ov.json()["data"]["total_minutes"] >= 45
    assert ov.json()["data"]["completed_tasks"] >= 1


def test_learning_isolation_and_resource(client: TestClient):
    h1 = _register(client, "i1")
    h2 = _register(client, "i2")
    rid, jid = _resume_job(client, h1)
    pid = client.post(
        f"{API}/learning/paths",
        headers=h1,
        json={"resume_id": rid, "job_id": jid, "daily_minutes": 60, "intensity": "light"},
    ).json()["data"]["id"]
    assert client.get(f"{API}/learning/paths/{pid}", headers=h2).status_code == 404

    res = client.post(
        f"{API}/learning/resources",
        headers=h1,
        json={"name": "FastAPI 文档", "url": "https://fastapi.tiangolo.com/", "category": "backend"},
    )
    assert res.status_code == 200
    rid_res = res.json()["data"]["id"]
    assert client.delete(f"{API}/learning/resources/{rid_res}", headers=h2).status_code == 404
    assert client.delete(f"{API}/learning/resources/{rid_res}", headers=h1).status_code == 200


def test_replan_recalculates_progress(client: TestClient):
    h = _register(client, "re")
    rid, jid = _resume_job(client, h)
    path = client.post(
        f"{API}/learning/paths",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "daily_minutes": 90, "intensity": "intense"},
    ).json()["data"]
    pid = path["id"]
    if path["tasks"]:
        tid = path["tasks"][0]["id"]
        # force complete without start if no deps else start
        client.post(f"{API}/learning/tasks/{tid}/start", headers=h)
        client.post(f"{API}/learning/tasks/{tid}/complete", headers=h)
    replanned = client.post(f"{API}/learning/paths/{pid}/replan", headers=h)
    assert replanned.status_code == 200, replanned.text
    data = replanned.json()["data"]
    assert data["completed_tasks"] == 0
    assert data["progress_percent"] == 0
    assert data["total_tasks"] == len(data["tasks"])


def test_invalid_resource_url(client: TestClient):
    h = _register(client, "url")
    bad = client.post(
        f"{API}/learning/resources",
        headers=h,
        json={"name": "坏链接", "url": "javascript:alert(1)"},
    )
    assert bad.status_code == 422


def test_task_resources_include_linked_resource(client: TestClient):
    """Linked LearningResource rows must appear in GET /learning/tasks/:id resources."""
    h = _register(client, "tres")
    rid, jid = _resume_job(client, h)
    path = client.post(
        f"{API}/learning/paths",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "daily_minutes": 60, "intensity": "light"},
    ).json()["data"]
    assert path["tasks"], "expected at least one task"
    tid = path["tasks"][0]["id"]

    created = client.post(
        f"{API}/learning/resources",
        headers=h,
        json={
            "name": "K8s 官方文档 · Deployments",
            "url": "https://kubernetes.io/docs/",
            "category": "工程",
            "resource_type": "doc",
            "task_id": tid,
        },
    )
    assert created.status_code == 200, created.text
    res_id = created.json()["data"]["id"]

    got = client.get(f"{API}/learning/tasks/{tid}", headers=h)
    assert got.status_code == 200, got.text
    resources = got.json()["data"]["resources"]
    matched = next((x for x in resources if x.get("id") == res_id), None)
    assert matched is not None, resources
    assert matched["name"] == "K8s 官方文档 · Deployments"
    assert matched["url"] == "https://kubernetes.io/docs/"
    assert matched["task_id"] == tid


def test_learning_require_auth(client: TestClient):
    assert client.get(f"{API}/learning/paths").status_code == 401
    assert client.get(f"{API}/learning/analytics/overview").status_code == 401
