"""P6.1.1: PUT must not accept client-written score_json / report_json."""

from __future__ import annotations

import json
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import settings
from app.services.intro_practice_scoring import IntroPracticeScorer

API = "/api/v1"


def _register(client: TestClient, tag: str) -> dict:
    email = f"intro_put_{uuid.uuid4().hex[:8]}{tag}@example.com"
    phone = f"12{uuid.uuid4().int % 10**9:09d}"
    resp = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Passw0rd!",
            "nickname": f"PUT守卫{tag}",
            "phone": phone,
        },
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _create(client: TestClient, h: dict) -> int:
    resp = client.post(f"{API}/intro-practices", headers=h, json={})
    assert resp.status_code == 200, resp.text
    return int(resp.json()["data"]["id"])


def _seed_transcript(client: TestClient, h: dict, sid: int) -> None:
    expression = {
        "source": "asr",
        "duration_ms": 90_000,
        "speech_rate_cpm": 150.0,
        "speech_rate_label": "适中",
        "pause": {"available": False},
        "fillers": {"total": 0, "per_minute": 0.0, "ranking": []},
        "asr": {
            "text": "大家好我是测试候选人有Python项目经验并负责过后端系统开发",
            "sentences": [],
            "words": [{"text": "大家", "begin_time": 0, "end_time": 400}],
            "duration_ms": 90_000,
        },
    }
    resp = client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={"status": "transcribed", "duration_ms": 90_000},
    )
    assert resp.status_code == 200, resp.text
    from intro_practice_test_helpers import seed_server_expression

    seed_server_expression(
        sid,
        transcript="大家好我是测试候选人有Python项目经验并负责过后端系统开发",
        expression=expression,
        duration_ms=90_000,
        status="transcribed",
    )


def _empty_llm() -> dict:
    return {
        "content_deductions": [],
        "structure_deductions": [],
        "naturalness_deductions": [],
        "_provider": "test",
        "_model": "mock",
    }


def test_put_allowed_fields_ok(client: TestClient):
    h = _register(client, "ok")
    sid = _create(client, h)
    resp = client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={
            "title": "自我介绍训练 · 权限测试",
            "status": "completed",
            "duration_ms": 45_000,
            "local_video_kept": True,
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["title"] == "自我介绍训练 · 权限测试"
    assert data["status"] == "completed"
    assert data["duration_ms"] == 45_000
    assert data["local_video_kept"] is True


def test_put_score_json_rejected(client: TestClient):
    h = _register(client, "sc")
    sid = _create(client, h)
    resp = client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={"score_json": json.dumps({"overall_score": 99, "version": "hack"})},
    )
    assert resp.status_code in (400, 422), resp.text
    body = resp.text
    assert "score_json" in body
    got = client.get(f"{API}/intro-practices/{sid}", headers=h)
    assert got.status_code == 200
    assert got.json()["data"]["score_json"] is None


def test_put_report_json_rejected(client: TestClient):
    h = _register(client, "rp")
    sid = _create(client, h)
    resp = client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={"report_json": json.dumps({"overall_summary": "伪造报告"})},
    )
    assert resp.status_code in (400, 422), resp.text
    assert "report_json" in resp.text
    got = client.get(f"{API}/intro-practices/{sid}", headers=h)
    assert got.status_code == 200
    assert got.json()["data"]["report_json"] is None


def test_put_both_forbidden_fields_rejected(client: TestClient):
    h = _register(client, "both")
    sid = _create(client, h)
    resp = client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={
            "title": "应失败",
            "score_json": "{}",
            "report_json": "{}",
        },
    )
    assert resp.status_code in (400, 422), resp.text
    got = client.get(f"{API}/intro-practices/{sid}", headers=h)
    assert got.json()["data"]["title"] != "应失败"
    assert got.json()["data"]["score_json"] is None
    assert got.json()["data"]["report_json"] is None


def test_put_expression_json_rejected(client: TestClient):
    h = _register(client, "expr")
    sid = _create(client, h)
    resp = client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={"expression_json": json.dumps({"speech_rate_cpm": 999})},
    )
    assert resp.status_code in (400, 422), resp.text
    assert "expression_json" in resp.text
    got = client.get(f"{API}/intro-practices/{sid}", headers=h)
    assert got.json()["data"]["expression_json"] is None


def test_score_api_still_writes_score_json(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "scoreapi")
    sid = _create(client, h)
    _seed_transcript(client, h, sid)
    with patch.object(IntroPracticeScorer, "_call_llm_semantic", return_value=_empty_llm()):
        resp = client.post(f"{API}/intro-practices/{sid}/score", headers=h, json={})
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["score_json"]
    assert resp.json()["data"]["overall_score"] is not None


def test_report_api_still_writes_report_json(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "reportapi")
    sid = _create(client, h)
    _seed_transcript(client, h, sid)

    report_payload = {
        "version": "1.0",
        "overall_summary": "测试综合报告",
        "content_analysis": {
            "strengths": [],
            "problems": [],
            "missing_points": [],
            "suggestions": [],
        },
        "expression_analysis": {"summary": "ok", "problems": [], "suggestions": []},
        "behavior_analysis": {
            "available": False,
            "summary": "",
            "events": [],
            "suggestions": [],
            "unavailable_reason": "no_behavior_events_json",
        },
        "resume_match": {"available": False, "strengths": [], "gaps": [], "suggestions": []},
        "job_match": {"available": False, "strengths": [], "gaps": [], "suggestions": []},
        "action_plan": [],
        "meta": {"has_scoring": False},
    }

    with patch(
        "app.ai.provider.EnvLLMProvider.chat",
        return_value={
            "content": json.dumps(report_payload, ensure_ascii=False),
            "model": "qwen-plus",
            "provider": "dashscope",
            "token_usage": 1,
        },
    ):
        resp = client.post(f"{API}/intro-practices/{sid}/analyze", headers=h)
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["report_json"]
    assert resp.json()["data"]["report"]["overall_summary"] == "测试综合报告"


def test_score_failure_keeps_old_score(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "keepsc")
    sid = _create(client, h)
    _seed_transcript(client, h, sid)
    with patch.object(IntroPracticeScorer, "_call_llm_semantic", return_value=_empty_llm()):
        ok = client.post(f"{API}/intro-practices/{sid}/score", headers=h, json={})
    assert ok.status_code == 200
    old = ok.json()["data"]["score_json"]

    def _boom(*_a, **_k):
        raise RuntimeError("boom")

    with patch.object(IntroPracticeScorer, "score", side_effect=_boom):
        bad = client.post(f"{API}/intro-practices/{sid}/score", headers=h, json={})
    assert bad.status_code == 502
    got = client.get(f"{API}/intro-practices/{sid}", headers=h)
    assert got.json()["data"]["score_json"] == old


def test_report_failure_keeps_old_report(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "keeprp")
    sid = _create(client, h)
    _seed_transcript(client, h, sid)

    good = {
        "version": "1.0",
        "overall_summary": "保留这份报告",
        "content_analysis": {
            "strengths": [],
            "problems": [],
            "missing_points": [],
            "suggestions": [],
        },
        "expression_analysis": {"summary": "ok", "problems": [], "suggestions": []},
        "behavior_analysis": {
            "available": False,
            "summary": "",
            "events": [],
            "suggestions": [],
            "unavailable_reason": "x",
        },
        "resume_match": {"available": False, "strengths": [], "gaps": [], "suggestions": []},
        "job_match": {"available": False, "strengths": [], "gaps": [], "suggestions": []},
        "action_plan": [],
        "meta": {},
    }
    with patch(
        "app.ai.provider.EnvLLMProvider.chat",
        return_value={
            "content": json.dumps(good, ensure_ascii=False),
            "model": "qwen-plus",
            "provider": "dashscope",
            "token_usage": 1,
        },
    ):
        ok = client.post(f"{API}/intro-practices/{sid}/analyze", headers=h)
    assert ok.status_code == 200
    old = ok.json()["data"]["report_json"]

    with patch(
        "app.ai.provider.EnvLLMProvider.chat",
        return_value={
            "content": "not-json{{{",
            "model": "qwen-plus",
            "provider": "dashscope",
            "token_usage": 1,
        },
    ):
        bad = client.post(f"{API}/intro-practices/{sid}/analyze", headers=h)
    assert bad.status_code == 502
    got = client.get(f"{API}/intro-practices/{sid}", headers=h)
    assert got.json()["data"]["report_json"] == old


def test_put_cross_user_404(client: TestClient):
    ha = _register(client, "a")
    hb = _register(client, "b")
    sid = _create(client, ha)
    resp = client.put(
        f"{API}/intro-practices/{sid}",
        headers=hb,
        json={"title": "入侵"},
    )
    assert resp.status_code == 404
