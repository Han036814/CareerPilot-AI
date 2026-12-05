"""P4 intro-practice: comprehensive AI report analyze endpoint (mocked LLM)."""

from __future__ import annotations

import json
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.ai.intro_practice_reporter import (
    collect_allowed_timestamps,
    sanitize_issue_timestamps,
)
from app.ai.provider import LLMCallError
from app.core.config import settings
from app.schemas.intro_practice_report import IntroReportIssue


API = "/api/v1"


def _register(client: TestClient, suffix: str = "") -> dict:
    email = f"intro_rep_{uuid.uuid4().hex[:10]}{suffix}@example.com"
    phone = f"1{uuid.uuid4().int % 10**10:010d}"
    resp = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Career123",
            "nickname": f"自介报告{suffix}",
            "phone": phone,
        },
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _create_session(client: TestClient, h: dict, **extra) -> int:
    resp = client.post(f"{API}/intro-practices", headers=h, json=extra or {})
    assert resp.status_code == 200, resp.text
    return int(resp.json()["data"]["id"])


def _seed_transcript(client: TestClient, h: dict, sid: int, text: str = "大家好我是测试候选人然后有Python项目经验并负责过后端系统开发") -> None:
    expr = {
        "source": "asr",
        "duration_ms": 5000,
        "effective_char_count": 20,
        "speech_rate_cpm": 240.0,
        "speech_rate_label": "偏快",
        "pause": {"available": True, "source": "word_timestamps", "count": 1, "avg_ms": 600, "max_ms": 600, "threshold_ms": 500},
        "fillers": {"total": 1, "per_minute": 12.0, "counts": {"然后": 1}, "ranking": [{"word": "然后", "count": 1}]},
        "suggestions": [],
        "asr": {
            "text": text,
            "sentences": [{"text": text, "begin_time": 0, "end_time": 4800, "words": []}],
            "words": [
                {"text": "大家", "begin_time": 0, "end_time": 400},
                {"text": "好", "begin_time": 400, "end_time": 600},
                {"text": "然后", "begin_time": 2000, "end_time": 2300},
            ],
            "duration_ms": 5000,
            "model": "paraformer-realtime-v2",
            "request_id": "rid",
        },
    }
    resp = client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={"duration_ms": 5000, "status": "transcribed"},
    )
    assert resp.status_code == 200, resp.text
    from intro_practice_test_helpers import seed_server_expression

    seed_server_expression(
        sid,
        transcript=text,
        expression=expr,
        duration_ms=5000,
        status="transcribed",
    )


def _seed_behavior(client: TestClient, h: dict, sid: int) -> None:
    payload = {
        "version": 1,
        "replace": True,
        "coverage": {
            "frames_total": 50,
            "valid_face_frames": 40,
            "coverage_ratio": 0.8,
            "gaze": {"available": False, "reason": "no_reliable_iris_gaze"},
        },
        "events": [
            {
                "type": "looking_down",
                "start_ms": 12000,
                "end_ms": 16500,
                "duration_ms": 4500,
                "count": 1,
                "severity": "medium",
                "signals": {"pitch_mean": -18.0, "valid_frames": 30},
                "evidence_level": "observed",
                "suggestion": "抬头",
            }
        ],
    }
    resp = client.put(f"{API}/intro-practices/{sid}/behavior-events", headers=h, json=payload)
    assert resp.status_code == 200, resp.text


def _llm_ok_json() -> str:
    return json.dumps(
        {
            "version": "1.0",
            "overall_summary": "整体表达完整，但语速偏快，存在低头。",
            "content_analysis": {
                "strengths": ["提到了项目经验"],
                "problems": [
                    {
                        "title": "岗位关联不足",
                        "description": "未说明与目标岗位的匹配点",
                        "evidence": "转写中未出现岗位关键词",
                        "start_ms": None,
                        "end_ms": None,
                        "severity": "medium",
                        "suggestion": "补充与岗位相关的能力",
                    }
                ],
                "missing_points": ["量化成果"],
                "suggestions": ["补充一个量化结果"],
            },
            "expression_analysis": {
                "summary": "语速偏快，有口头禅",
                "problems": [
                    {
                        "title": "口头禅",
                        "description": "出现「然后」",
                        "evidence": "expression_metrics.fillers",
                        "start_ms": 2000,
                        "end_ms": 2300,
                        "severity": "low",
                        "suggestion": "减少口头禅",
                    }
                ],
                "suggestions": ["放慢语速"],
            },
            "behavior_analysis": {
                "available": True,
                "summary": "存在持续低头",
                "suggestions": ["抬头看镜头"],
            },
            "resume_match": {"available": False, "strengths": [], "gaps": [], "suggestions": []},
            "job_match": {"available": False, "strengths": [], "gaps": [], "suggestions": []},
            "action_plan": ["下次补充量化成果", "控制口头禅"],
        },
        ensure_ascii=False,
    )


def test_analyze_requires_auth(client: TestClient):
    resp = client.post(f"{API}/intro-practices/1/analyze")
    assert resp.status_code in (401, 403)


def test_analyze_cross_user_denied(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    ha = _register(client, "a")
    hb = _register(client, "b")
    sid = _create_session(client, ha)
    _seed_transcript(client, ha, sid)
    resp = client.post(f"{API}/intro-practices/{sid}/analyze", headers=hb)
    assert resp.status_code == 404


def test_analyze_requires_transcript(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "noasr")
    sid = _create_session(client, h)
    resp = client.post(f"{API}/intro-practices/{sid}/analyze", headers=h)
    assert resp.status_code == 400
    assert "转写" in resp.json()["detail"]


def test_analyze_without_behavior_still_works(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "nobeh")
    sid = _create_session(client, h)
    _seed_transcript(client, h, sid)

    with patch(
        "app.ai.provider.EnvLLMProvider.chat",
        return_value={
            "content": _llm_ok_json(),
            "model": "qwen-plus",
            "provider": "dashscope",
            "token_usage": 10,
        },
    ):
        resp = client.post(f"{API}/intro-practices/{sid}/analyze", headers=h)
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["status"] == "analyzed"
    assert data["analysis_ready"] is True
    assert data["report"]["behavior_analysis"]["available"] is False
    assert data["report"]["meta"]["has_scoring"] is False
    assert data["overall_score"] is None


def test_analyze_with_behavior_events_cited(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "beh")
    sid = _create_session(client, h)
    _seed_transcript(client, h, sid)
    _seed_behavior(client, h, sid)

    with patch(
        "app.ai.provider.EnvLLMProvider.chat",
        return_value={
            "content": _llm_ok_json(),
            "model": "qwen-plus",
            "provider": "dashscope",
            "token_usage": 10,
        },
    ):
        resp = client.post(f"{API}/intro-practices/{sid}/analyze", headers=h)
    assert resp.status_code == 200, resp.text
    report = resp.json()["data"]["report"]
    assert report["behavior_analysis"]["available"] is True
    assert report["behavior_analysis"]["events"][0]["type"] == "looking_down"
    assert report["behavior_analysis"]["events"][0]["start_ms"] == 12000
    # expression issue timestamp from ASR word kept
    expr_probs = report["expression_analysis"]["problems"]
    assert expr_probs[0]["start_ms"] == 2000


def test_analyze_hallucinated_timestamp_cleared(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "hall")
    sid = _create_session(client, h)
    _seed_transcript(client, h, sid)

    bad = json.loads(_llm_ok_json())
    bad["content_analysis"]["problems"][0]["start_ms"] = 999999
    bad["content_analysis"]["problems"][0]["end_ms"] = 1000000

    with patch(
        "app.ai.provider.EnvLLMProvider.chat",
        return_value={
            "content": json.dumps(bad, ensure_ascii=False),
            "model": "qwen-plus",
            "provider": "dashscope",
            "token_usage": 10,
        },
    ):
        resp = client.post(f"{API}/intro-practices/{sid}/analyze", headers=h)
    assert resp.status_code == 200
    prob = resp.json()["data"]["report"]["content_analysis"]["problems"][0]
    assert prob["start_ms"] is None
    assert prob["end_ms"] is None


def test_analyze_llm_bad_json_keeps_old_report(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "badjson")
    sid = _create_session(client, h)
    _seed_transcript(client, h, sid)

    with patch(
        "app.ai.provider.EnvLLMProvider.chat",
        return_value={
            "content": _llm_ok_json(),
            "model": "qwen-plus",
            "provider": "dashscope",
            "token_usage": 10,
        },
    ):
        ok = client.post(f"{API}/intro-practices/{sid}/analyze", headers=h)
    assert ok.status_code == 200
    old_summary = ok.json()["data"]["report"]["overall_summary"]

    with patch(
        "app.ai.provider.EnvLLMProvider.chat",
        return_value={"content": "not-json", "model": "qwen-plus", "provider": "dashscope", "token_usage": 1},
    ):
        bad = client.post(f"{API}/intro-practices/{sid}/analyze", headers=h)
    assert bad.status_code == 502

    got = client.get(f"{API}/intro-practices/{sid}", headers=h)
    assert got.json()["data"]["report"]["overall_summary"] == old_summary
    assert got.json()["data"]["status"] == "analyzed"


def test_analyze_llm_call_failure(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "fail")
    sid = _create_session(client, h)
    _seed_transcript(client, h, sid)

    with patch(
        "app.ai.provider.EnvLLMProvider.chat",
        side_effect=LLMCallError("模拟失败"),
    ):
        resp = client.post(f"{API}/intro-practices/{sid}/analyze", headers=h)
    assert resp.status_code == 502
    got = client.get(f"{API}/intro-practices/{sid}", headers=h)
    assert got.json()["data"]["status"] == "failed"
    assert got.json()["data"]["report"] is None


def test_analyze_unconfigured(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "")
    h = _register(client, "nocfg")
    sid = _create_session(client, h)
    _seed_transcript(client, h, sid)
    resp = client.post(f"{API}/intro-practices/{sid}/analyze", headers=h)
    assert resp.status_code == 503


def test_sanitize_helpers_unit():
    allowed = collect_allowed_timestamps(
        asr={"words": [{"begin_time": 100, "end_time": 200}]},
        behavior_events=[{"start_ms": 1000, "end_ms": 2000}],
    )
    assert 100 in allowed and 1000 in allowed
    issue = IntroReportIssue(
        title="x",
        description="",
        evidence="",
        start_ms=99999,
        end_ms=100000,
        severity="low",
        suggestion="",
    )
    cleaned = sanitize_issue_timestamps(issue, allowed)
    assert cleaned.start_ms is None and cleaned.end_ms is None
