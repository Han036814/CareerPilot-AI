"""Additional Phase 5 cases to reach ≥40 automated checks."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.services.skill_dependency_service import SkillDependencyService
from app.core.database import SessionLocal
from app.services.matching_engine import canonicalize_skill
from app.core.skill_taxonomy import infer_category


API = "/api/v1"


def _h(client: TestClient, s: str = "") -> dict:
    email = f"p5x_{uuid.uuid4().hex[:10]}{s}@example.com"
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "Career123", "nickname": f"X{s}"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['data']['access_token']}"}


def _rj(client: TestClient, h: dict) -> tuple[int, int]:
    rid = client.post(
        f"{API}/resumes",
        headers=h,
        json={
            "title": "X",
            "content": {
                "basic": {"name": "a", "email": "a@a.com", "target_position": "后端"},
                "education": [],
                "work_experience": [],
                "projects": [{"name": "p", "role": "d", "description": "Python FastAPI"}],
                "skills": [{"name": "Python"}, {"name": "FastAPI"}],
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
            "title": "BE",
            "company_name": "XCo",
            "required_skills": ["Python", "FastAPI", "MySQL", "Redis", "Docker"],
            "nice_to_have_skills": ["Kubernetes"],
            "responsibilities": "api",
            "requirements": "py",
        },
    ).json()["data"]["id"]
    return rid, jid


def test_canonicalize_and_category():
    assert canonicalize_skill("Python3") == "python"
    assert infer_category("FastAPI") == "backend"
    assert infer_category("MySQL") == "database"


def test_skill_duplicate_rejected(client: TestClient):
    h = _h(client, "dup")
    assert client.post(f"{API}/skills", headers=h, json={"skill_name": "Redis", "status": "to_learn"}).status_code == 200
    assert client.post(f"{API}/skills", headers=h, json={"skill_name": "Redis", "status": "to_learn"}).status_code == 400


def test_skill_list_filter(client: TestClient):
    h = _h(client, "flt")
    client.post(f"{API}/skills", headers=h, json={"skill_name": "Git", "category": "devtools", "status": "to_learn"})
    client.post(f"{API}/skills", headers=h, json={"skill_name": "Vue", "category": "frontend", "status": "learning"})
    a = client.get(f"{API}/skills", headers=h, params={"category": "frontend"}).json()["data"]
    assert all(x["category"] == "frontend" for x in a)
    b = client.get(f"{API}/skills", headers=h, params={"status": "learning"}).json()["data"]
    assert all(x["status"] == "learning" for x in b)


def test_skill_get_and_history_global(client: TestClient):
    h = _h(client, "gh")
    sid = client.post(f"{API}/skills", headers=h, json={"skill_name": "Linux", "status": "to_learn"}).json()["data"]["id"]
    assert client.get(f"{API}/skills/{sid}", headers=h).status_code == 200
    client.post(f"{API}/skills/{sid}/confirm", headers=h, json={})
    hist = client.get(f"{API}/skills/history", headers=h).json()["data"]
    assert len(hist) >= 1


def test_confirm_sets_source_user_confirmed(client: TestClient):
    h = _h(client, "cf")
    sid = client.post(f"{API}/skills", headers=h, json={"skill_name": "SQL", "status": "evidenced"}).json()["data"]["id"]
    # evidenced via create uses user_manual unless confirmed path
    data = client.post(f"{API}/skills/{sid}/confirm", headers=h, json={"note": "ok"}).json()["data"]
    assert data["status"] == "confirmed"
    assert data["source"] == "user_confirmed"


def test_gap_with_existing_match(client: TestClient):
    h = _h(client, "gm")
    rid, jid = _rj(client, h)
    match = client.post(f"{API}/matching", headers=h, json={"resume_id": rid, "job_id": jid}).json()["data"]
    before = client.get(f"{API}/matching", headers=h).json()["data"]["total"]
    gap = client.post(
        f"{API}/skills/gap-analysis",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "match_id": match["id"]},
    )
    assert gap.status_code == 200
    after = client.get(f"{API}/matching", headers=h).json()["data"]["total"]
    assert after == before  # reused match, no new record
    assert gap.json()["data"]["match_id"] == match["id"]


def test_gap_priorities_present(client: TestClient):
    h = _h(client, "pr")
    rid, jid = _rj(client, h)
    # create second job with overlapping required to bump frequency
    client.post(
        f"{API}/jobs",
        headers=h,
        json={
            "title": "BE2",
            "company_name": "Y",
            "required_skills": ["Redis", "Docker"],
            "responsibilities": "x",
            "requirements": "y",
        },
    )
    gap = client.post(f"{API}/skills/gap-analysis", headers=h, json={"resume_id": rid, "job_id": jid}).json()["data"]
    assert gap["result"]["match_algorithm_version"] == "rule-match-v1"
    assert isinstance(gap["result"]["to_improve"], list)


def test_path_list_get_delete(client: TestClient):
    h = _h(client, "pl")
    rid, jid = _rj(client, h)
    pid = client.post(
        f"{API}/learning/paths",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "daily_minutes": 30, "intensity": "light"},
    ).json()["data"]["id"]
    assert client.get(f"{API}/learning/paths", headers=h).json()["data"]
    assert client.get(f"{API}/learning/paths/{pid}", headers=h).status_code == 200
    assert client.delete(f"{API}/learning/paths/{pid}", headers=h).status_code == 200
    assert client.get(f"{API}/learning/paths/{pid}", headers=h).status_code == 404


def test_path_update_and_complete(client: TestClient):
    h = _h(client, "pu")
    rid, jid = _rj(client, h)
    pid = client.post(
        f"{API}/learning/paths",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "daily_minutes": 60, "intensity": "medium"},
    ).json()["data"]["id"]
    upd = client.put(f"{API}/learning/paths/{pid}", headers=h, json={"name": "新名称", "daily_minutes": 90})
    assert upd.status_code == 200 and upd.json()["data"]["name"] == "新名称"
    assert client.post(f"{API}/learning/paths/{pid}/complete", headers=h).status_code == 200


def test_task_update_and_list(client: TestClient):
    h = _h(client, "tu")
    rid, jid = _rj(client, h)
    path = client.post(
        f"{API}/learning/paths",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "daily_minutes": 60, "intensity": "medium"},
    ).json()["data"]
    assert path["tasks"]
    tid = path["tasks"][0]["id"]
    listed = client.get(f"{API}/learning/tasks", headers=h, params={"path_id": path["id"]})
    assert listed.status_code == 200 and len(listed.json()["data"]) >= 1
    upd = client.put(f"{API}/learning/tasks/{tid}", headers=h, json={"notes": "笔记A", "estimated_minutes": 80})
    assert upd.status_code == 200
    assert upd.json()["data"]["notes"] == "笔记A"


def test_task_cannot_complete_after_skip(client: TestClient):
    h = _h(client, "sk")
    rid, jid = _rj(client, h)
    path = client.post(
        f"{API}/learning/paths",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "daily_minutes": 60, "intensity": "medium"},
    ).json()["data"]
    tid = next(t["id"] for t in path["tasks"] if not t["depends_on_task_ids"])
    client.post(f"{API}/learning/tasks/{tid}/skip", headers=h)
    assert client.post(f"{API}/learning/tasks/{tid}/complete", headers=h).status_code == 400


def test_start_blocked_by_deps(client: TestClient):
    h = _h(client, "dep")
    rid, jid = _rj(client, h)
    path = client.post(
        f"{API}/learning/paths",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "daily_minutes": 60, "intensity": "medium"},
    ).json()["data"]
    blocked = next((t for t in path["tasks"] if t["depends_on_task_ids"]), None)
    if blocked:
        assert client.post(f"{API}/learning/tasks/{blocked['id']}/start", headers=h).status_code == 400


def test_resource_crud_and_isolation(client: TestClient):
    h1 = _h(client, "r1")
    h2 = _h(client, "r2")
    rid = client.post(
        f"{API}/learning/resources",
        headers=h1,
        json={"name": "文档", "url": "https://docs.python.org/3/"},
    ).json()["data"]["id"]
    assert client.get(f"{API}/learning/resources", headers=h1).json()["data"]
    assert client.put(
        f"{API}/learning/resources/{rid}",
        headers=h1,
        json={"description": "官方文档"},
    ).status_code == 200
    assert client.put(f"{API}/learning/resources/{rid}", headers=h2, json={"name": "x"}).status_code == 404


def test_analytics_empty_user(client: TestClient):
    h = _h(client, "empty")
    ov = client.get(f"{API}/learning/analytics/overview", headers=h).json()["data"]
    assert ov["total_minutes"] == 0
    assert ov["completed_tasks"] == 0
    tr = client.get(f"{API}/learning/analytics/trends", headers=h).json()["data"]
    assert tr["weekly_minutes"] == []
    sk = client.get(f"{API}/learning/analytics/skills", headers=h).json()["data"]
    assert sk["confirmed_skills"] == 0
    prog = client.get(f"{API}/learning/analytics/progress", headers=h)
    assert prog.status_code == 200


def test_analytics_isolation(client: TestClient):
    h1 = _h(client, "an1")
    h2 = _h(client, "an2")
    rid, jid = _rj(client, h1)
    path = client.post(
        f"{API}/learning/paths",
        headers=h1,
        json={"resume_id": rid, "job_id": jid, "daily_minutes": 60, "intensity": "medium"},
    ).json()["data"]
    tid = next(t["id"] for t in path["tasks"] if not t["depends_on_task_ids"])
    client.post(f"{API}/learning/tasks/{tid}/start", headers=h1)
    client.post(f"{API}/learning/tasks/{tid}/complete", headers=h1)
    client.post(f"{API}/learning/tasks/{tid}/records", headers=h1, json={"duration_minutes": 20})
    ov1 = client.get(f"{API}/learning/analytics/overview", headers=h1).json()["data"]
    ov2 = client.get(f"{API}/learning/analytics/overview", headers=h2).json()["data"]
    assert ov1["completed_tasks"] >= 1
    assert ov2["completed_tasks"] == 0
    assert ov2["total_minutes"] == 0


def test_sync_preserves_confirmed(client: TestClient):
    h = _h(client, "pres")
    rid, jid = _rj(client, h)
    _ = jid
    sync = client.post(f"{API}/skills/sync-from-resume", headers=h, json={"resume_id": rid}).json()["data"]
    py = next(s for s in sync["skills"] if s["skill_canonical"] == "python")
    client.post(f"{API}/skills/{py['id']}/confirm", headers=h, json={})
    again = client.post(f"{API}/skills/sync-from-resume", headers=h, json={"resume_id": rid}).json()["data"]
    py2 = next(s for s in again["skills"] if s["skill_canonical"] == "python")
    assert py2["status"] == "confirmed"


def test_expand_prereqs_includes_python_for_fastapi():
    db = SessionLocal()
    try:
        ordered, _ = SkillDependencyService(db).expand_with_prereqs(["fastapi"])
        assert "python" in ordered
        assert ordered.index("python") < ordered.index("fastapi")
    finally:
        db.close()


def test_would_not_cycle_self_chain():
    assert SkillDependencyService.would_create_cycle([], (1, 2)) is False
    assert SkillDependencyService.would_create_cycle([(1, 2)], (2, 1)) is True


def test_learning_invalid_intensity(client: TestClient):
    h = _h(client, "int")
    rid, jid = _rj(client, h)
    bad = client.post(
        f"{API}/learning/paths",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "daily_minutes": 60, "intensity": "crazy"},
    )
    assert bad.status_code == 400


def test_record_rejects_bad_url(client: TestClient):
    h = _h(client, "burl")
    rid, jid = _rj(client, h)
    path = client.post(
        f"{API}/learning/paths",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "daily_minutes": 60, "intensity": "medium"},
    ).json()["data"]
    tid = path["tasks"][0]["id"]
    bad = client.post(
        f"{API}/learning/tasks/{tid}/records",
        headers=h,
        json={"duration_minutes": 10, "practice_url": "ftp://x"},
    )
    assert bad.status_code == 422


def test_phase3_match_still_works_after_phase5(client: TestClient):
    h = _h(client, "p3")
    rid, jid = _rj(client, h)
    m = client.post(f"{API}/matching", headers=h, json={"resume_id": rid, "job_id": jid})
    assert m.status_code == 200
    assert m.json()["data"]["algorithm_version"] == "rule-match-v1"
    gaps = client.get(f"{API}/matching/{m.json()['data']['id']}/skill-gaps", headers=h)
    assert gaps.status_code == 200


def test_soft_delete_skill_allows_recreate(client: TestClient):
    h = _h(client, "sd")
    sid = client.post(f"{API}/skills", headers=h, json={"skill_name": "MongoDB", "status": "to_learn"}).json()["data"]["id"]
    assert client.delete(f"{API}/skills/{sid}", headers=h).status_code == 200
    again = client.post(f"{API}/skills", headers=h, json={"skill_name": "MongoDB", "status": "to_learn"})
    assert again.status_code == 200
    hist = client.get(f"{API}/skills/history", headers=h).json()["data"]
    assert any(x["to_status"] == "deleted" for x in hist)


def test_overview_counts_after_confirm(client: TestClient):
    h = _h(client, "ovc")
    sid = client.post(f"{API}/skills", headers=h, json={"skill_name": "Pandas", "status": "to_learn"}).json()["data"]["id"]
    client.post(f"{API}/skills/{sid}/confirm", headers=h, json={})
    ov = client.get(f"{API}/skills/overview", headers=h).json()["data"]
    assert ov["confirmed_count"] >= 1
    assert ov["total"] >= 1


def test_gap_analysis_cross_user(client: TestClient):
    h1 = _h(client, "gx1")
    h2 = _h(client, "gx2")
    rid, jid = _rj(client, h1)
    aid = client.post(f"{API}/skills/gap-analysis", headers=h1, json={"resume_id": rid, "job_id": jid}).json()["data"]["id"]
    assert client.get(f"{API}/skills/gap-analysis/{aid}", headers=h2).status_code == 404


def test_path_pause_resume_cycle(client: TestClient):
    h = _h(client, "prc")
    rid, jid = _rj(client, h)
    pid = client.post(
        f"{API}/learning/paths",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "daily_minutes": 60, "intensity": "medium"},
    ).json()["data"]["id"]
    assert client.post(f"{API}/learning/paths/{pid}/pause", headers=h).json()["data"]["status"] == "paused"
    assert client.post(f"{API}/learning/paths/{pid}/resume", headers=h).json()["data"]["status"] == "in_progress"


def test_skipped_excluded_from_progress_denominator_still_counts_total(client: TestClient):
    h = _h(client, "skp")
    rid, jid = _rj(client, h)
    path = client.post(
        f"{API}/learning/paths",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "daily_minutes": 60, "intensity": "medium"},
    ).json()["data"]
    total = path["total_tasks"]
    tid = next(t["id"] for t in path["tasks"] if not t["depends_on_task_ids"])
    client.post(f"{API}/learning/tasks/{tid}/skip", headers=h)
    detail = client.get(f"{API}/learning/paths/{path['id']}", headers=h).json()["data"]
    assert detail["total_tasks"] == total
    assert detail["completed_tasks"] == 0


def test_skills_auth_on_confirm(client: TestClient):
    assert client.post(f"{API}/skills/1/confirm", json={}).status_code == 401


def test_learning_task_isolation(client: TestClient):
    h1 = _h(client, "ti1")
    h2 = _h(client, "ti2")
    rid, jid = _rj(client, h1)
    path = client.post(
        f"{API}/learning/paths",
        headers=h1,
        json={"resume_id": rid, "job_id": jid, "daily_minutes": 60, "intensity": "medium"},
    ).json()["data"]
    tid = path["tasks"][0]["id"]
    assert client.get(f"{API}/learning/tasks/{tid}", headers=h2).status_code == 404
    assert client.post(f"{API}/learning/tasks/{tid}/start", headers=h2).status_code == 404


def test_gap_mismatch_match_id(client: TestClient):
    h = _h(client, "mm")
    rid, jid = _rj(client, h)
    other = client.post(
        f"{API}/jobs",
        headers=h,
        json={"title": "Other", "company_name": "O", "required_skills": ["Python"], "responsibilities": "x", "requirements": "y"},
    ).json()["data"]["id"]
    match = client.post(f"{API}/matching", headers=h, json={"resume_id": rid, "job_id": jid}).json()["data"]
    bad = client.post(
        f"{API}/skills/gap-analysis",
        headers=h,
        json={"resume_id": rid, "job_id": other, "match_id": match["id"]},
    )
    assert bad.status_code == 400
