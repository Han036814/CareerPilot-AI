"""Phase 5 fix regressions: confirmed gate, cycles, MySQL uniqueness/FK."""

from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal, engine
from app.models.learning import LearningPath, LearningTask, LearningTaskDependency
from app.models.skill import UserSkill
from app.services.skill_dependency_service import (
    DependencyCycleError,
    SkillDependencyService,
)


API = "/api/v1"


def _register(client: TestClient, suffix: str = "") -> dict:
    email = f"p5fix_{uuid.uuid4().hex[:10]}{suffix}@example.com"
    resp = client.post(
        f"{API}/auth/register",
        json={"email": email, "password": "Career123", "nickname": f"P5F{suffix}"},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _resume_job(client: TestClient, h: dict) -> tuple[int, int]:
    rid = client.post(
        f"{API}/resumes",
        headers=h,
        json={
            "title": "Fix简历",
            "content": {
                "basic": {"name": "测", "email": "t@e.com", "target_position": "后端"},
                "education": [],
                "work_experience": [],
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
            "title": "后端工程师",
            "company_name": "FixCo",
            "required_skills": ["Python", "FastAPI", "MySQL"],
            "nice_to_have_skills": ["Docker"],
        },
    ).json()["data"]["id"]
    return rid, jid


# ---------- confirmed gate ----------


def test_create_default_status(client: TestClient):
    h = _register(client, "cd")
    r = client.post(f"{API}/skills", headers=h, json={"skill_name": "Nginx"})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["status"] == "to_learn"
    assert r.json()["data"]["source"] == "user_manual"


def test_create_evidenced_ok(client: TestClient):
    h = _register(client, "ce")
    r = client.post(
        f"{API}/skills",
        headers=h,
        json={"skill_name": "Kafka", "status": "evidenced"},
    )
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "evidenced"
    assert r.json()["data"]["source"] == "user_manual"


def test_create_confirmed_rejected(client: TestClient):
    h = _register(client, "cc")
    r = client.post(
        f"{API}/skills",
        headers=h,
        json={"skill_name": "Spark", "status": "confirmed"},
    )
    assert r.status_code in (400, 422), r.text
    listed = client.get(f"{API}/skills", headers=h).json()["data"]
    assert all(s["skill_canonical"] != "spark" or s["status"] != "confirmed" for s in listed)


def test_confirm_is_only_path_and_writes_history(client: TestClient):
    h = _register(client, "cf")
    sid = client.post(
        f"{API}/skills", headers=h, json={"skill_name": "Celery", "status": "to_learn"}
    ).json()["data"]["id"]
    out = client.post(f"{API}/skills/{sid}/confirm", headers=h, json={"note": "已掌握"}).json()["data"]
    assert out["status"] == "confirmed"
    assert out["source"] == "user_confirmed"
    hist = client.get(f"{API}/skills/history", headers=h, params={"skill_id": sid}).json()["data"]
    assert any(x["to_status"] == "confirmed" and x["to_source"] == "user_confirmed" for x in hist)


def test_confirm_idempotent_no_duplicate_history(client: TestClient):
    h = _register(client, "ci")
    sid = client.post(
        f"{API}/skills", headers=h, json={"skill_name": "Grafana", "status": "to_learn"}
    ).json()["data"]["id"]
    assert client.post(f"{API}/skills/{sid}/confirm", headers=h, json={}).status_code == 200
    assert client.post(f"{API}/skills/{sid}/confirm", headers=h, json={}).status_code == 200
    hist = client.get(f"{API}/skills/history", headers=h, params={"skill_id": sid}).json()["data"]
    confirmed_rows = [x for x in hist if x["to_status"] == "confirmed"]
    assert len(confirmed_rows) == 1


def test_confirm_other_user_forbidden(client: TestClient):
    h1 = _register(client, "c1")
    h2 = _register(client, "c2")
    sid = client.post(
        f"{API}/skills", headers=h1, json={"skill_name": "Prometheus", "status": "to_learn"}
    ).json()["data"]["id"]
    assert client.post(f"{API}/skills/{sid}/confirm", headers=h2, json={}).status_code == 404


def test_complete_task_does_not_confirm(client: TestClient):
    h = _register(client, "ct")
    rid, jid = _resume_job(client, h)
    client.post(f"{API}/skills/sync-from-resume", headers=h, json={"resume_id": rid})
    path = client.post(
        f"{API}/learning/paths",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "name": "完成不确认"},
    ).json()["data"]
    tasks = path["tasks"]
    assert tasks
    tid = tasks[0]["id"]
    client.post(f"{API}/learning/tasks/{tid}/start", headers=h)
    client.post(f"{API}/learning/tasks/{tid}/complete", headers=h)
    skills = client.get(f"{API}/skills", headers=h).json()["data"]
    for s in skills:
        if s["status"] == "confirmed":
            assert s["source"] == "user_confirmed"


def test_sync_cannot_set_confirmed(client: TestClient):
    h = _register(client, "sy")
    rid, _ = _resume_job(client, h)
    sync = client.post(f"{API}/skills/sync-from-resume", headers=h, json={"resume_id": rid})
    assert sync.status_code == 200
    for s in sync.json()["data"]["skills"]:
        assert s["status"] != "confirmed"
        assert s["source"] == "resume_extracted"


# ---------- cycle detection ----------


def test_cycle_direct_rejected():
    edges: list[tuple[int, int]] = []
    assert not SkillDependencyService.would_create_cycle(edges, (1, 2))
    edges.append((1, 2))
    assert SkillDependencyService.would_create_cycle(edges, (2, 1))
    with pytest.raises(DependencyCycleError):
        SkillDependencyService.assert_no_cycle_in_batch([(1, 2), (2, 1)])


def test_cycle_indirect_rejected():
    with pytest.raises(DependencyCycleError):
        SkillDependencyService.assert_no_cycle_in_batch([(1, 2), (2, 3), (3, 1)])


def test_multi_prereq_and_chain_ok():
    # A depends on B and C; B depends on C
    SkillDependencyService.assert_no_cycle_in_batch([(1, 2), (1, 3), (2, 3)])


def test_batch_one_cycle_fails_all():
    with pytest.raises(DependencyCycleError):
        SkillDependencyService.assert_no_cycle_in_batch([(10, 11), (11, 12), (12, 10), (20, 21)])


# ---------- real MySQL integrity ----------


def _is_mysql() -> bool:
    url = str(engine.url)
    return "mysql" in url


@pytest.mark.skipif(not _is_mysql(), reason="requires real MySQL")
def test_mysql_unique_active_skill_soft_delete_recreate(client: TestClient):
    h = _register(client, "uq")
    a = client.post(f"{API}/skills", headers=h, json={"skill_name": "UniqueSkillX", "status": "to_learn"})
    assert a.status_code == 200
    sid = a.json()["data"]["id"]
    assert client.post(f"{API}/skills", headers=h, json={"skill_name": "UniqueSkillX"}).status_code == 400
    assert client.delete(f"{API}/skills/{sid}", headers=h).status_code == 200
    b = client.post(f"{API}/skills", headers=h, json={"skill_name": "UniqueSkillX", "status": "to_learn"})
    assert b.status_code == 200
    sid2 = b.json()["data"]["id"]
    assert sid2 != sid
    assert client.delete(f"{API}/skills/{sid2}", headers=h).status_code == 200
    c = client.post(f"{API}/skills", headers=h, json={"skill_name": "UniqueSkillX"})
    assert c.status_code == 200


@pytest.mark.skipif(not _is_mysql(), reason="requires real MySQL")
def test_mysql_different_users_same_skill(client: TestClient):
    h1 = _register(client, "u1")
    h2 = _register(client, "u2")
    assert client.post(f"{API}/skills", headers=h1, json={"skill_name": "SharedSkill"}).status_code == 200
    assert client.post(f"{API}/skills", headers=h2, json={"skill_name": "SharedSkill"}).status_code == 200


@pytest.mark.skipif(not _is_mysql(), reason="requires real MySQL")
def test_mysql_concurrent_create_same_skill(client: TestClient):
    """At most one active row succeeds under concurrent inserts."""
    h = _register(client, "race")
    # resolve user id via creating then reading DB
    created = client.post(f"{API}/skills", headers=h, json={"skill_name": "RaceSeed", "status": "to_learn"})
    assert created.status_code == 200
    seed_id = created.json()["data"]["id"]
    with SessionLocal() as db:
        user_id = db.query(UserSkill).filter(UserSkill.id == seed_id).one().user_id
        db.query(UserSkill).filter(UserSkill.id == seed_id).update({"is_deleted": 1})
        db.commit()

    name = f"RaceSkill_{uuid.uuid4().hex[:8]}"
    canonical = name.lower()
    results: list[str] = []
    lock = threading.Lock()

    def worker() -> str:
        db = SessionLocal()
        try:
            row = UserSkill(
                user_id=user_id,
                skill_name=name,
                skill_canonical=canonical,
                category="other",
                status="to_learn",
                source="user_manual",
                is_deleted=0,
            )
            db.add(row)
            db.commit()
            return "ok"
        except IntegrityError:
            db.rollback()
            return "dup"
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(worker) for _ in range(8)]
        for f in as_completed(futs):
            with lock:
                results.append(f.result())

    assert results.count("ok") == 1, results
    assert results.count("dup") == 7, results
    with SessionLocal() as db:
        active = (
            db.query(UserSkill)
            .filter(
                UserSkill.user_id == user_id,
                UserSkill.skill_canonical == canonical,
                UserSkill.is_deleted == 0,
            )
            .count()
        )
        assert active == 1


@pytest.mark.skipif(not _is_mysql(), reason="requires real MySQL")
def test_mysql_fk_rejects_invalid_user_skill():
    with engine.connect() as conn:
        with pytest.raises(Exception):
            conn.execute(
                text(
                    "INSERT INTO user_skills "
                    "(user_id, skill_name, skill_canonical, category, status, source, is_deleted) "
                    "VALUES (999999999, 'Bad', 'bad', 'other', 'to_learn', 'user_manual', 0)"
                )
            )
            conn.commit()


@pytest.mark.skipif(not _is_mysql(), reason="requires real MySQL")
def test_mysql_uk_ltd_prevents_duplicate_task_dep(client: TestClient):
    h = _register(client, "ltd")
    rid, jid = _resume_job(client, h)
    path = client.post(
        f"{API}/learning/paths",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "name": "多前置"},
    ).json()["data"]
    tasks = path["tasks"]
    if len(tasks) < 2:
        pytest.skip("need at least 2 tasks for dependency duplicate test")
    t0, t1 = tasks[0]["id"], tasks[1]["id"]
    with SessionLocal() as db:
        path_id = path["id"]
        # ensure a known edge exists once
        exists = (
            db.query(LearningTaskDependency)
            .filter(
                LearningTaskDependency.task_id == t0,
                LearningTaskDependency.depends_on_task_id == t1,
            )
            .first()
        )
        if not exists:
            db.add(
                LearningTaskDependency(
                    path_id=path_id, task_id=t0, depends_on_task_id=t1
                )
            )
            db.commit()
        with pytest.raises(IntegrityError):
            db.add(
                LearningTaskDependency(
                    path_id=path_id, task_id=t0, depends_on_task_id=t1
                )
            )
            db.commit()
        db.rollback()


@pytest.mark.skipif(not _is_mysql(), reason="requires real MySQL")
def test_mysql_schema_post_repair():
    with engine.connect() as conn:
        for t in [
            "user_skills",
            "skill_history",
            "skill_gap_analyses",
            "skill_dependencies",
            "learning_paths",
            "learning_tasks",
            "learning_task_dependencies",
            "learning_records",
            "learning_resources",
        ]:
            eng = conn.execute(
                text(
                    "SELECT ENGINE FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=:t"
                ),
                {"t": t},
            ).scalar()
            assert eng == "InnoDB", t
            uid = conn.execute(
                text(
                    "SELECT COLUMN_TYPE FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=:t AND COLUMN_NAME='user_id'"
                ),
                {"t": t},
            ).scalar()
            if uid is not None:
                assert "unsigned" in uid, (t, uid)

        for table, idx in [
            ("user_skills", "uk_user_skills_active"),
            ("skill_dependencies", "uk_skill_dep"),
            ("learning_task_dependencies", "uk_ltd"),
        ]:
            n = conn.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.STATISTICS "
                    "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=:t AND INDEX_NAME=:i"
                ),
                {"t": table, "i": idx},
            ).scalar()
            assert n >= 1, idx

        fk_n = conn.execute(
            text(
                """
                SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS
                WHERE TABLE_SCHEMA=DATABASE() AND CONSTRAINT_TYPE='FOREIGN KEY'
                  AND TABLE_NAME IN (
                    'user_skills','skill_history','skill_gap_analyses',
                    'learning_paths','learning_tasks','learning_task_dependencies',
                    'learning_records','learning_resources'
                  )
                """
            )
        ).scalar()
        assert fk_n >= 20
