"""Phase 3.2: Face Blendshapes facial metrics — formulas, normalize/merge, scoring isolation."""

from __future__ import annotations

import json
from copy import deepcopy
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.ai.rule_engines import apply_behavior_to_evaluation, apply_expression_to_evaluation
from app.core.database import engine
from app.services.behavior_analysis_service import (
    aggregate_behavior_reports,
    brow_activity,
    build_facial_summary,
    has_valid_facial,
    merge_behavior_json,
    mouth_activity,
    normalize_behavior_metric,
    normalize_facial_metric,
    parse_behavior_json,
    question_metric_for_rules,
    should_persist_behavior,
    smile_intensity,
    unavailable_facial,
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


def _ok_facial(**overrides):
    base = {
        "available": True,
        "sample_count": 40,
        "sample_ratio": 0.8,
        "smile_mean": 0.42,
        "smile_range": 0.25,
        "brow_activity_mean": 0.18,
        "brow_activity_range": 0.12,
        "mouth_activity_mean": 0.31,
        "mouth_activity_range": 0.2,
        "blendshape_keys": [
            "mouthSmileLeft",
            "mouthSmileRight",
            "browInnerUp",
            "browDownLeft",
            "browDownRight",
            "jawOpen",
        ],
    }
    base.update(overrides)
    return base


def _ok_behavior(**overrides):
    base = {
        "status": "ok",
        "camera_on": True,
        "frames": 100,
        "look_down_ratio": 0.1,
        "head_shake_count": 0,
        "hand_ratio": 0.5,
        "gesture_change_count": 5,
    }
    base.update(overrides)
    return base


# --- Formula unit tests (requirements 1–6) ---


def test_smile_intensity_formula():
    assert smile_intensity(0.4, 0.6) == pytest.approx(0.5)


def test_brow_activity_formula():
    # Fixed口径: mean of browInnerUp, browDownLeft, browDownRight
    assert brow_activity(0.3, 0.0, 0.6) == pytest.approx(0.3)


def test_mouth_activity_formula():
    assert mouth_activity(0.77) == pytest.approx(0.77)


def test_mean_and_range_via_accumulator_semantics():
    """mean = arithmetic avg; range = max - min over valid samples."""
    samples_smile = [0.1, 0.3, 0.5]
    mean = sum(samples_smile) / len(samples_smile)
    rng = max(samples_smile) - min(samples_smile)
    facial = normalize_facial_metric(
        {
            "available": True,
            "sample_count": 3,
            "sample_ratio": 1.0,
            "smile_mean": mean,
            "smile_range": rng,
            "brow_activity_mean": 0.2,
            "brow_activity_range": 0.1,
            "mouth_activity_mean": 0.15,
            "mouth_activity_range": 0.05,
        }
    )
    assert facial is not None
    assert facial["available"] is True
    assert facial["smile_mean"] == pytest.approx(0.3)
    assert facial["smile_range"] == pytest.approx(0.4)


def test_no_face_does_not_fake_zeros():
    facial = normalize_facial_metric({"available": False})
    assert facial["available"] is False
    assert facial["sample_count"] is None
    assert facial["smile_mean"] is None
    assert facial["brow_activity_mean"] is None
    assert facial["mouth_activity_mean"] is None


def test_no_blendshapes_available_false():
    facial = normalize_facial_metric(unavailable_facial())
    assert facial["available"] is False
    assert not has_valid_facial(facial)


def test_normalize_preserves_facial():
    raw = _ok_behavior(facial=_ok_facial())
    norm = normalize_behavior_metric(raw)
    assert "facial" in norm
    assert norm["facial"]["available"] is True
    assert norm["facial"]["smile_mean"] == pytest.approx(0.42)
    assert has_valid_facial(norm["facial"])


def test_merge_empty_snapshot_does_not_overwrite_facial():
    existing = json.dumps(_ok_behavior(facial=_ok_facial(sample_count=55)), ensure_ascii=False)
    empty = {"status": "unavailable", "camera_on": True, "frames": None}
    assert should_persist_behavior(existing, empty) is False
    assert merge_behavior_json(existing, empty) is None
    parsed = parse_behavior_json(existing)
    assert parsed["facial"]["sample_count"] == 55


def test_merge_posture_only_preserves_existing_facial():
    existing = json.dumps(
        _ok_behavior(frames=80, facial=_ok_facial(smile_mean=0.55)),
        ensure_ascii=False,
    )
    incoming = _ok_behavior(frames=90, look_down_ratio=0.2)  # no facial key
    merged = merge_behavior_json(existing, incoming)
    assert merged is not None
    data = json.loads(merged)
    assert data["frames"] == 90
    assert data["facial"]["smile_mean"] == pytest.approx(0.55)


def test_legacy_behavior_json_without_facial():
    legacy = _ok_behavior()
    norm = normalize_behavior_metric(legacy)
    assert "facial" not in norm
    agg = aggregate_behavior_reports([norm])
    assert agg["has_facial_metrics"] is False
    assert agg["facial_summary"]["available"] is False


def test_facial_summary_only_from_valid_questions():
    q1 = normalize_behavior_metric(_ok_behavior(facial=_ok_facial(smile_mean=0.4)), index=1)
    q2 = normalize_behavior_metric(
        {"status": "camera_off", "camera_on": False, "facial": unavailable_facial()},
        index=2,
    )
    q3 = normalize_behavior_metric(_ok_behavior(facial=_ok_facial(smile_mean=0.6)), index=3)
    summary = build_facial_summary([q1, q2, q3])
    assert summary["available"] is True
    assert summary["question_count"] == 2
    assert summary["smile_mean"] == pytest.approx(0.5)


def test_question_metric_for_rules_excludes_facial():
    q = normalize_behavior_metric(_ok_behavior(look_down_ratio=0.6, facial=_ok_facial()))
    projected = question_metric_for_rules(q)
    assert projected is not None
    assert "facial" not in projected


def test_facial_does_not_affect_behavior_deduction():
    base = {
        "overall_score": 90.0,
        "level": "良好",
        "deductions": [],
        "items": [],
        "summary": "",
    }
    without = aggregate_behavior_reports(
        [normalize_behavior_metric(_ok_behavior(look_down_ratio=0.6, hand_ratio=0.5, gesture_change_count=5))]
    )
    with_facial = aggregate_behavior_reports(
        [
            normalize_behavior_metric(
                _ok_behavior(
                    look_down_ratio=0.6,
                    hand_ratio=0.5,
                    gesture_change_count=5,
                    facial=_ok_facial(),
                )
            )
        ]
    )
    s1 = apply_behavior_to_evaluation(deepcopy(base), without, apply_rule_deductions=True)
    s2 = apply_behavior_to_evaluation(deepcopy(base), with_facial, apply_rule_deductions=True)
    assert s1["overall_score"] == s2["overall_score"]
    assert len(s1["behavior_deductions"]) == len(s2["behavior_deductions"])
    assert with_facial["facial_summary"]["available"] is True
    assert s2["behavior"]["facial_summary"]["available"] is True


def test_facial_does_not_affect_expression_deduction():
    expression = {
        "has_voice_metrics": True,
        "avg_speech_rate_cpm": 90,
        "speech_rate_label": "偏慢",
        "pause_count_total": 0,
        "pause_avg_ms": None,
        "pause_max_ms": None,
        "filler_total": 0,
        "filler_per_minute": 0,
        "filler_ranking": [],
        "questions": [],
    }
    base = {
        "overall_score": 85.0,
        "level": "良好",
        "deductions": [],
        "items": [],
        "summary": "",
    }
    beh_plain = aggregate_behavior_reports([normalize_behavior_metric(_ok_behavior())])
    beh_facial = aggregate_behavior_reports(
        [normalize_behavior_metric(_ok_behavior(facial=_ok_facial()))]
    )
    out_plain = apply_expression_to_evaluation(
        apply_behavior_to_evaluation(deepcopy(base), beh_plain, apply_rule_deductions=True),
        expression,
        apply_rule_deductions=True,
    )
    out_facial = apply_expression_to_evaluation(
        apply_behavior_to_evaluation(deepcopy(base), beh_facial, apply_rule_deductions=True),
        expression,
        apply_rule_deductions=True,
    )
    assert out_plain["overall_score"] == out_facial["overall_score"]
    assert len(out_plain.get("expression_deductions") or []) == len(
        out_facial.get("expression_deductions") or []
    )
    assert all(d.get("category") != "facial" for d in (out_facial.get("deductions") or []))


def test_llm_facial_rows_stripped_no_rescore():
    polluted = {
        "overall_score": 70.0,
        "level": "一般",
        "deductions": [
            {"index": 0, "category": "facial", "reason": "微笑不足", "points": 5},
            {"index": 0, "category": "behavior", "reason": "LLM低头", "points": 8},
        ],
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
                    facial=_ok_facial(),
                ),
                index=1,
            )
        ]
    )
    out = apply_behavior_to_evaluation(deepcopy(polluted), behavior, apply_rule_deductions=True)
    # restore facial 5 + behavior 8 → 83; rule look_down 8 → 75
    assert out["overall_score"] == 75.0
    assert all(d.get("category") != "facial" for d in (out.get("deductions") or []))
    assert len(out["behavior_deductions"]) == 1


# --- API persistence (requires MySQL + behavior_json) ---


@pytest.mark.skipif(
    not _behavior_column_ready(),
    reason="MySQL unavailable or behavior_json missing",
)
def test_facial_persisted_and_restored(client: TestClient, monkeypatch):
    import uuid

    email = f"fac_{uuid.uuid4().hex[:10]}@example.com"
    phone = f"1{uuid.uuid4().int % 10**10:010d}"
    reg = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Career123",
            "nickname": "面部用户",
            "phone": phone,
        },
    )
    assert reg.status_code == 200, reg.text
    h = {"Authorization": f"Bearer {reg.json()['data']['access_token']}"}

    resume = client.post(
        f"{API}/resumes",
        headers=h,
        json={
            "title": "面部简历",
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
    job = client.post(
        f"{API}/jobs",
        headers=h,
        json={
            "title": "后端工程师",
            "company_name": "面部公司",
            "location": "上海",
            "education_requirement": "本科",
            "years_min": 1,
            "years_text": "1年",
            "required_skills": ["Python"],
            "responsibilities": "开发",
            "requirements": "Python",
        },
    )
    created = client.post(
        f"{API}/interviews",
        headers=h,
        json={
            "resume_id": resume.json()["data"]["id"],
            "job_id": job.json()["data"]["id"],
            "interview_type": "综合面试",
            "difficulty": "中级",
            "question_count": 1,
        },
    )
    assert created.status_code == 200, created.text
    data = created.json()["data"]
    iid = data["id"]
    qid = data["questions"][0]["id"]
    client.post(f"{API}/interviews/{iid}/start", headers=h)

    save = client.post(
        f"{API}/interviews/{iid}/behaviors",
        headers=h,
        json={"question_id": qid, "behavior": _ok_behavior(facial=_ok_facial(sample_count=66))},
    )
    assert save.status_code == 200, save.text
    q0 = next(q for q in save.json()["data"]["questions"] if q["id"] == qid)
    assert q0["behavior"]["facial"]["sample_count"] == 66
    assert q0["behavior"]["facial"]["smile_mean"] == pytest.approx(0.42)

    # refresh restore
    again = client.get(f"{API}/interviews/{iid}", headers=h)
    q = next(x for x in again.json()["data"]["questions"] if x["id"] == qid)
    assert q["behavior"]["facial"]["sample_count"] == 66

    # empty overwrite blocked
    client.post(
        f"{API}/interviews/{iid}/behaviors",
        headers=h,
        json={
            "question_id": qid,
            "behavior": {
                "status": "unavailable",
                "camera_on": True,
                "frames": None,
                "facial": {"available": False},
            },
        },
    )
    detail = client.get(f"{API}/interviews/{iid}", headers=h)
    q2 = next(x for x in detail.json()["data"]["questions"] if x["id"] == qid)
    assert q2["behavior"]["facial"]["sample_count"] == 66

    # answer + submit + re-evaluate keeps facial
    client.post(
        f"{API}/interviews/{iid}/answers",
        headers=h,
        json={
            "question_id": qid,
            "answer_text": "这是一段足够用于规则评分的回答，包含项目与量化结果。",
        },
    )
    from app.ai import interview_evaluator as ie

    monkeypatch.setattr(
        ie,
        "get_llm_provider",
        lambda: MagicMock(is_configured=lambda: False, provider_name="none", model="none"),
    )

    first = client.post(f"{API}/interviews/{iid}/submit", headers=h, json={})
    assert first.status_code == 200, first.text
    ev1 = first.json()["data"]["evaluation"]
    assert ev1["behavior"]["has_facial_metrics"] is True
    assert ev1["behavior"]["facial_summary"]["available"] is True
    assert ev1["behavior"]["questions"][0]["facial"]["sample_count"] == 66

    second = client.post(f"{API}/interviews/{iid}/evaluate", headers=h)
    assert second.status_code == 200, second.text
    ev2 = second.json()["data"]["evaluation"]
    assert ev2["behavior"]["facial_summary"]["available"] is True
    assert ev2["behavior"]["questions"][0]["facial"]["sample_count"] == 66
    assert ev2["overall_score"] == ev1["overall_score"]
