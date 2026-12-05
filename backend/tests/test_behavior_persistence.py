"""Phase 3.0 / 3.1: per-question behavior_json contract, persistence, re-evaluate."""

from __future__ import annotations

import json
import uuid
from copy import deepcopy
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.ai.interview_evaluator import InterviewEvaluator
from app.ai.rule_engines import apply_behavior_to_evaluation
from app.core.database import SessionLocal, engine
from app.services.behavior_analysis_service import (
    aggregate_behavior_reports,
    has_valid_metrics,
    merge_behavior_json,
    normalize_behavior_metric,
    parse_behavior_json,
    should_persist_behavior,
)

API = "/api/v1"


def _behavior_column_ready() -> bool:
    try:
        with engine.connect() as conn:
            n = conn.execute(
                text(
                    """
                    SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'mock_interview_questions'
                      AND COLUMN_NAME = 'behavior_json'
                    """
                )
            ).scalar()
        return int(n or 0) > 0
    except Exception:  # noqa: BLE001
        return False


pytestmark = pytest.mark.skipif(
    not _behavior_column_ready(),
    reason="MySQL unavailable or behavior_json missing — run database/upgrade_interview_behavior_json.sql",
)


def _register(client: TestClient, suffix: str = "") -> dict:
    email = f"beh_{uuid.uuid4().hex[:10]}{suffix}@example.com"
    phone = f"1{uuid.uuid4().int % 10**10:010d}"
    resp = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Career123",
            "nickname": f"行为用户{suffix or 'A'}",
            "phone": phone,
        },
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _create_interview(client: TestClient, h: dict, question_count: int = 2) -> dict:
    resume = client.post(
        f"{API}/resumes",
        headers=h,
        json={
            "title": "行为简历",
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
    assert resume.status_code == 200, resume.text
    job = client.post(
        f"{API}/jobs",
        headers=h,
        json={
            "title": "后端工程师",
            "company_name": "行为公司",
            "location": "上海",
            "education_requirement": "本科",
            "years_min": 1,
            "years_text": "1年",
            "required_skills": ["Python"],
            "responsibilities": "开发",
            "requirements": "Python",
        },
    )
    assert job.status_code == 200, job.text
    created = client.post(
        f"{API}/interviews",
        headers=h,
        json={
            "resume_id": resume.json()["data"]["id"],
            "job_id": job.json()["data"]["id"],
            "interview_type": "综合面试",
            "difficulty": "中级",
            "question_count": question_count,
        },
    )
    assert created.status_code == 200, created.text
    return created.json()["data"]


def _ok_behavior(**overrides):
    base = {
        "status": "ok",
        "camera_on": True,
        "frames": 120,
        "look_down_ratio": 0.4,
        "head_shake_count": 2,
        "hand_ratio": 0.1,
        "gesture_change_count": 1,
    }
    base.update(overrides)
    return base


def test_normalize_does_not_fake_zeros_for_camera_off():
    norm = normalize_behavior_metric({"status": "camera_off", "camera_on": False, "frames": 0})
    assert norm["status"] == "camera_off"
    assert norm["frames"] is None
    assert norm["look_down_ratio"] is None
    assert not has_valid_metrics(norm)


def test_empty_snapshot_does_not_overwrite_valid():
    existing = json.dumps(_ok_behavior(), ensure_ascii=False)
    empty = {"status": "unavailable", "camera_on": True, "frames": None}
    assert should_persist_behavior(existing, empty) is False
    assert merge_behavior_json(existing, empty) is None
    assert parse_behavior_json(existing)["frames"] == 120


def test_aggregate_skips_invalid_and_avoids_double_count():
    q1 = normalize_behavior_metric(_ok_behavior(look_down_ratio=0.6), index=1, question_id=11)
    q2 = normalize_behavior_metric({"status": "camera_off", "camera_on": False}, index=2, question_id=12)
    q3 = normalize_behavior_metric(_ok_behavior(look_down_ratio=0.2, frames=80), index=3, question_id=13)
    agg = aggregate_behavior_reports([q1, q2, q3])
    assert agg is not None
    assert agg["camera_on"] is True
    assert agg["has_behavior_metrics"] is True
    assert len(agg["questions"]) == 3

    scored = apply_behavior_to_evaluation(
        {"overall_score": 90.0, "level": "良好", "deductions": [], "items": [], "summary": ""},
        agg,
        apply_rule_deductions=True,
    )
    # Only two valid questions → avg look=0.4(-5), avg hand=0.1(-5), gesture=2(-3) => -13
    assert scored["overall_score"] == 77.0
    assert all(d.get("category") == "behavior" for d in scored["behavior_deductions"])


def test_behavior_json_save_and_read(client: TestClient):
    h = _register(client, "save")
    data = _create_interview(client, h)
    iid = data["id"]
    qid = data["questions"][0]["id"]
    client.post(f"{API}/interviews/{iid}/start", headers=h)

    save = client.post(
        f"{API}/interviews/{iid}/behaviors",
        headers=h,
        json={"question_id": qid, "behavior": _ok_behavior()},
    )
    assert save.status_code == 200, save.text
    q0 = next(q for q in save.json()["data"]["questions"] if q["id"] == qid)
    assert q0["behavior"] is not None
    assert q0["behavior"]["status"] == "ok"
    assert q0["behavior"]["frames"] == 120

    detail = client.get(f"{API}/interviews/{iid}", headers=h)
    assert detail.status_code == 200
    q0b = next(q for q in detail.json()["data"]["questions"] if q["id"] == qid)
    assert q0b["behavior"]["look_down_ratio"] == pytest.approx(0.4)


def test_null_history_compatible(client: TestClient):
    h = _register(client, "null")
    data = _create_interview(client, h)
    q = data["questions"][0]
    assert q.get("behavior") in (None, {})


def test_switch_like_save_and_submit_last_question(client: TestClient):
    h = _register(client, "sw")
    data = _create_interview(client, h, question_count=2)
    iid = data["id"]
    q1, q2 = data["questions"][0], data["questions"][1]
    client.post(f"{API}/interviews/{iid}/start", headers=h)

    # Q1 snapshot (切题保存)
    r1 = client.post(
        f"{API}/interviews/{iid}/behaviors",
        headers=h,
        json={"question_id": q1["id"], "behavior": _ok_behavior(look_down_ratio=0.55, frames=100)},
    )
    assert r1.status_code == 200

    # answer both
    client.post(
        f"{API}/interviews/{iid}/answers",
        headers=h,
        json={"question_id": q1["id"], "answer_text": "第一题回答内容足够长用于评分。"},
    )
    client.post(
        f"{API}/interviews/{iid}/answers",
        headers=h,
        json={"question_id": q2["id"], "answer_text": "第二题回答内容足够长用于评分。"},
    )

    # final submit with last question behavior
    submit = client.post(
        f"{API}/interviews/{iid}/submit",
        headers=h,
        json={
            "behavior": {
                "camera_on": True,
                "questions": [
                    {
                        "index": q2["sort_order"],
                        "question_id": q2["id"],
                        "status": "ok",
                        "camera_on": True,
                        "frames": 90,
                        "look_down_ratio": 0.1,
                        "head_shake_count": 0,
                        "hand_ratio": 0.5,
                        "gesture_change_count": 4,
                    }
                ],
            }
        },
    )
    assert submit.status_code == 200, submit.text
    qs = submit.json()["data"]["questions"]
    b1 = next(q for q in qs if q["id"] == q1["id"])["behavior"]
    b2 = next(q for q in qs if q["id"] == q2["id"])["behavior"]
    assert b1["frames"] == 100
    assert b2["frames"] == 90
    evaluation = submit.json()["data"]["evaluation"]
    assert evaluation["behavior"]["has_behavior_metrics"] is True
    assert evaluation["behavior"]["camera_on"] is True


def test_refresh_restores_behavior(client: TestClient):
    h = _register(client, "rf")
    data = _create_interview(client, h)
    iid = data["id"]
    qid = data["questions"][0]["id"]
    client.post(f"{API}/interviews/{iid}/start", headers=h)
    client.post(
        f"{API}/interviews/{iid}/behaviors",
        headers=h,
        json={"question_id": qid, "behavior": _ok_behavior(frames=77)},
    )
    again = client.get(f"{API}/interviews/{iid}", headers=h)
    q = next(x for x in again.json()["data"]["questions"] if x["id"] == qid)
    assert q["behavior"]["frames"] == 77


def test_empty_snapshot_api_does_not_overwrite(client: TestClient):
    h = _register(client, "ov")
    data = _create_interview(client, h)
    iid = data["id"]
    qid = data["questions"][0]["id"]
    client.post(f"{API}/interviews/{iid}/start", headers=h)
    client.post(
        f"{API}/interviews/{iid}/behaviors",
        headers=h,
        json={"question_id": qid, "behavior": _ok_behavior(frames=88)},
    )
    client.post(
        f"{API}/interviews/{iid}/behaviors",
        headers=h,
        json={
            "question_id": qid,
            "behavior": {
                "status": "unavailable",
                "camera_on": True,
                "frames": None,
                "look_down_ratio": None,
                "head_shake_count": None,
                "hand_ratio": None,
                "gesture_change_count": None,
            },
        },
    )
    detail = client.get(f"{API}/interviews/{iid}", headers=h)
    q = next(x for x in detail.json()["data"]["questions"] if x["id"] == qid)
    assert q["behavior"]["frames"] == 88


def test_reevaluate_restores_behavior_without_double_deduct(client: TestClient, monkeypatch):
    h = _register(client, "re")
    data = _create_interview(client, h, question_count=1)
    iid = data["id"]
    q = data["questions"][0]
    client.post(f"{API}/interviews/{iid}/start", headers=h)
    client.post(
        f"{API}/interviews/{iid}/answers",
        headers=h,
        json={
            "question_id": q["id"],
            "answer_text": "这是一段足够用于规则评分的回答，包含项目与量化结果。",
            "behavior": _ok_behavior(look_down_ratio=0.6, hand_ratio=0.05, gesture_change_count=0),
        },
    )
    # Force rule path for deterministic scoring
    monkeypatch.setattr(
        "app.ai.interview_evaluator.get_llm_provider",
        lambda: MagicMock(is_configured=lambda: False, provider_name="none", model="none"),
    )
    # Rebind evaluator on service path: submit uses InterviewEvaluator() which reads provider at init
    from app.ai import interview_evaluator as ie

    monkeypatch.setattr(ie, "get_llm_provider", lambda: MagicMock(is_configured=lambda: False, provider_name="none", model="none"))

    first = client.post(f"{API}/interviews/{iid}/submit", headers=h, json={})
    assert first.status_code == 200, first.text
    score1 = first.json()["data"]["evaluation"]["overall_score"]
    ded1 = first.json()["data"]["evaluation"].get("behavior_deductions") or []
    assert first.json()["data"]["evaluation"]["behavior"]["has_behavior_metrics"] is True

    second = client.post(f"{API}/interviews/{iid}/evaluate", headers=h)
    assert second.status_code == 200, second.text
    score2 = second.json()["data"]["evaluation"]["overall_score"]
    ded2 = second.json()["data"]["evaluation"].get("behavior_deductions") or []
    assert second.json()["data"]["evaluation"]["behavior"]["camera_on"] is True
    # Re-evaluate should not stack behavior deductions relative to a fresh content score
    assert score2 == score1
    assert len(ded2) == len(ded1)


def test_camera_off_no_fake_metrics_in_evaluation():
    agg = aggregate_behavior_reports(
        [normalize_behavior_metric({"status": "camera_off", "camera_on": False}, index=1)]
    )
    out = apply_behavior_to_evaluation(
        {"overall_score": 80.0, "level": "良好", "deductions": [], "items": [], "summary": "s"},
        agg,
        apply_rule_deductions=True,
    )
    assert out["overall_score"] == 80.0
    assert out["behavior_deductions"] == []
    assert out["behavior"]["camera_on"] is False


def test_old_evaluation_json_still_readable():
    legacy = {
        "camera_on": True,
        "questions": [
            {
                "index": 1,
                "look_down_ratio": 0.2,
                "head_shake_count": 1,
                "hand_ratio": 0.3,
                "gesture_change_count": 4,
                "frames": 50,
            }
        ],
    }
    out = apply_behavior_to_evaluation(
        {"overall_score": 88.0, "level": "良好", "deductions": [], "items": [], "summary": ""},
        legacy,
        apply_rule_deductions=True,
    )
    assert out["behavior"]["camera_on"] is True
    assert out["overall_score"] <= 88.0


def test_llm_behavior_rows_stripped_then_rules_once():
    polluted = {
        "overall_score": 70.0,
        "level": "一般",
        "deductions": [{"index": 0, "category": "behavior", "reason": "LLM低头", "points": 8}],
        "items": [],
        "summary": "s",
    }
    behavior = aggregate_behavior_reports(
        [
            normalize_behavior_metric(
                _ok_behavior(
                    look_down_ratio=0.6,
                    hand_ratio=0.5,
                    gesture_change_count=5,
                ),
                index=1,
            )
        ]
    )
    out = apply_behavior_to_evaluation(deepcopy(polluted), behavior, apply_rule_deductions=True)
    # restore 8 → 78, then rule look_down only 8 → 70
    assert out["overall_score"] == 70.0
    assert len(out["behavior_deductions"]) == 1
    assert "疑似照读" in out["behavior_deductions"][0]["reason"]
