"""P5 intro-practice 100-point scoring tests."""

from __future__ import annotations

import json
import uuid
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.schemas.intro_practice_score import (
    DIM_MAX,
    SCORING_RULES_VERSION,
    IntroPracticeScore,
    IntroScoreDimension,
)
from app.services.intro_practice_scoring import (
    EvidenceRegistry,
    IntroPracticeScorer,
    assemble_score,
    claim_evidence,
    evidence_in_transcript,
    score_camera,
    score_fluency,
    score_time,
    _parse_llm_deduction_list,
)

API = "/api/v1"


def _register(client: TestClient, tag: str) -> dict:
    email = f"intro_sc_{uuid.uuid4().hex[:8]}{tag}@example.com"
    phone = f"11{uuid.uuid4().int % 10**9:09d}"
    resp = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Passw0rd!",
            "nickname": f"评分{tag}",
            "phone": phone,
        },
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _create_session(client: TestClient, h: dict) -> int:
    resp = client.post(f"{API}/intro-practices", headers=h, json={})
    assert resp.status_code == 200, resp.text
    return int(resp.json()["data"]["id"])


def _seed_transcript(
    client: TestClient,
    h: dict,
    sid: int,
    *,
    duration_ms: int = 90_000,
    with_pause: bool = True,
    rate: float = 160.0,
    fillers_pm: float = 1.0,
) -> None:
    pause = (
        {
            "available": True,
            "source": "word_timestamps",
            "count": 2,
            "avg_ms": 600,
            "max_ms": 700,
            "threshold_ms": 500,
        }
        if with_pause
        else {"available": False, "source": "none", "count": 0, "avg_ms": None, "max_ms": None}
    )
    expression = {
        "source": "asr",
        "duration_ms": duration_ms,
        "effective_char_count": 200,
        "speech_rate_cpm": rate,
        "speech_rate_label": "适中",
        "pause": pause,
        "fillers": {
            "total": 1,
            "per_minute": fillers_pm,
            "counts": {"然后": 1},
            "ranking": [{"word": "然后", "count": 1}],
        },
        "suggestions": [],
        "asr": {
            "text": "大家好我是测试候选人有Python项目经验并负责过后端系统开发",
            "sentences": [{"text": "大家好", "begin_time": 0, "end_time": 2000}],
            "words": [
                {"text": "大家", "begin_time": 0, "end_time": 400},
                {"text": "好", "begin_time": 400, "end_time": 600},
            ],
            "duration_ms": duration_ms,
            "model": "paraformer-realtime-v2",
            "request_id": "rid",
        },
    }
    # duration/status via allowed PUT; expression via server-side seed (P5.3.4).
    resp = client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={"status": "transcribed", "duration_ms": duration_ms},
    )
    assert resp.status_code == 200, resp.text
    from intro_practice_test_helpers import seed_server_expression

    seed_server_expression(
        sid,
        transcript="大家好我是测试候选人有Python项目经验并负责过后端系统开发",
        expression=expression,
        duration_ms=duration_ms,
        status="transcribed",
    )


def _seed_behavior(client: TestClient, h: dict, sid: int) -> None:
    payload = {
        "version": 1,
        "replace": True,
        "coverage": {
            "frames_total": 100,
            "valid_face_frames": 80,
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
                "signals": {"pitch_mean": -18.0},
                "evidence_level": "observed",
                "suggestion": "抬头",
            }
        ],
    }
    resp = client.put(f"{API}/intro-practices/{sid}/behavior-events", headers=h, json=payload)
    assert resp.status_code == 200, resp.text


def _empty_llm() -> dict:
    return {
        "content_deductions": [],
        "structure_deductions": [],
        "naturalness_deductions": [],
        "_provider": "test",
        "_model": "mock",
    }


SEED_TRANSCRIPT = "大家好我是测试候选人有Python项目经验并负责过后端系统开发"


def _harsh_llm(transcript: str = SEED_TRANSCRIPT) -> dict:
    """Evidence snippets must be real substrings of transcript (P5.1 hard check)."""
    # Distinct substrings so text-fingerprint dedupe does not collapse them.
    parts = [
        transcript[0:3] if len(transcript) >= 3 else transcript,  # 大家 / 嗯
        transcript[3:6] if len(transcript) >= 6 else transcript[:1],
        transcript[6:9] if len(transcript) >= 9 else transcript[:1],
        transcript[9:12] if len(transcript) >= 12 else transcript[:1],
        transcript[12:15] if len(transcript) >= 15 else transcript[:1],
        transcript[15:18] if len(transcript) >= 18 else transcript[:1],
        transcript[18:21] if len(transcript) >= 21 else transcript[:1],
        transcript[-4:] if len(transcript) >= 4 else transcript,
        transcript[-6:-2] if len(transcript) >= 6 else transcript[:1],
        transcript[2:5] if len(transcript) >= 5 else transcript[:1],
        transcript[5:8] if len(transcript) >= 8 else transcript[:1],
        transcript[8:11] if len(transcript) >= 11 else transcript[:1],
        transcript[11:14] if len(transcript) >= 14 else transcript[:1],
        transcript[1:4] if len(transcript) >= 4 else transcript[:1],
    ]
    # Ensure non-empty unique-ish list
    parts = [p for p in parts if p]
    def ev(i: int) -> str:
        return parts[i % len(parts)]

    return {
        "content_deductions": [
            {
                "code": "content_background",
                "title": "缺少背景",
                "points": 4,
                "evidence": ev(0),
                "evidence_id": "llm:content:background",
                "start_ms": None,
                "end_ms": None,
                "suggestion": "补充背景",
            },
            {
                "code": "content_skills",
                "title": "能力不足",
                "points": 4,
                "evidence": ev(1),
                "evidence_id": "llm:content:skills",
                "suggestion": "补充技能",
            },
            {
                "code": "content_project",
                "title": "无项目",
                "points": 4,
                "evidence": ev(2),
                "evidence_id": "llm:content:project",
                "suggestion": "补充项目",
            },
            {
                "code": "content_contribution",
                "title": "无贡献",
                "points": 4,
                "evidence": ev(3),
                "evidence_id": "llm:content:contrib",
                "suggestion": "说明贡献",
            },
            {
                "code": "content_outcome",
                "title": "无成果",
                "points": 4,
                "evidence": ev(4),
                "evidence_id": "llm:content:outcome",
                "suggestion": "补充成果",
            },
        ],
        "structure_deductions": [
            {
                "code": "structure_opening",
                "title": "开场弱",
                "points": 3,
                "evidence": ev(5),
                "evidence_id": "llm:s:o",
            },
            {
                "code": "structure_order",
                "title": "顺序乱",
                "points": 3,
                "evidence": ev(6),
                "evidence_id": "llm:s:ord",
            },
            {
                "code": "structure_project_layers",
                "title": "层次弱",
                "points": 3,
                "evidence": ev(7),
                "evidence_id": "llm:s:p",
            },
            {
                "code": "structure_transitions",
                "title": "衔接弱",
                "points": 3,
                "evidence": ev(8),
                "evidence_id": "llm:s:t",
            },
            {
                "code": "structure_closing",
                "title": "无收尾",
                "points": 3,
                "evidence": ev(9),
                "evidence_id": "llm:s:c",
            },
        ],
        "naturalness_deductions": [
            {
                "code": "natural_mechanical",
                "title": "机械表达",
                "points": 6,
                "evidence": ev(10),
                "evidence_id": "llm:n:m",
            },
            {
                "code": "natural_repetition",
                "title": "重复句式",
                "points": 6,
                "evidence": ev(11),
                "evidence_id": "llm:n:r",
            },
            {
                "code": "natural_stiff_transition",
                "title": "生硬衔接",
                "points": 6,
                "evidence": ev(12),
                "evidence_id": "llm:n:s",
            },
            {
                "code": "natural_template",
                "title": "模板化",
                "points": 6,
                "evidence": ev(13),
                "evidence_id": "llm:n:t",
            },
        ],
        "_provider": "test",
        "_model": "mock",
    }


# ----- unit: rules -----


def test_fluency_full_and_pause_unavailable():
    reg = EvidenceRegistry()
    expr = {
        "speech_rate_cpm": 160,
        "pause": {"available": False},
        "fillers": {"per_minute": 1.0, "ranking": []},
        "audio_duration_ms": 60_000,
        "duration_ms": 60_000,
        "effective_char_count": 160,
    }
    dim = score_fluency(expr, registry=reg)
    assert dim.assessable is True
    assert dim.score == DIM_MAX["fluency"]
    assert dim.deductions == []


def test_fluency_no_expression_unassessable():
    dim = score_fluency(None, registry=EvidenceRegistry())
    assert dim.assessable is False
    assert dim.score == 0


def test_camera_no_data_unassessable():
    dim = score_camera(None, registry=EvidenceRegistry())
    assert dim.assessable is False


def test_camera_looking_down_deducts_once():
    reg = EvidenceRegistry()
    bundle = {
        "coverage": {"frames_total": 100, "valid_face_frames": 80, "coverage_ratio": 0.8},
        "events": [
            {
                "type": "looking_down",
                "start_ms": 1000,
                "end_ms": 6000,
                "duration_ms": 5000,
                "count": 1,
            },
            {
                "type": "looking_down",
                "start_ms": 7000,
                "end_ms": 9000,
                "duration_ms": 2000,
                "count": 1,
            },
        ],
    }
    dim = score_camera(bundle, registry=reg, duration_ms=90_000)
    assert dim.assessable is True
    assert len(dim.deductions) == 1
    assert dim.deductions[0].code == "camera_looking_down"
    assert dim.score == DIM_MAX["camera"] - dim.deductions[0].points


def test_time_defaults_and_bounds():
    ok = score_time(90_000, 90_000, registry=EvidenceRegistry())
    assert ok.score == DIM_MAX["time"]
    short = score_time(20_000, 90_000, registry=EvidenceRegistry())
    assert short.score < DIM_MAX["time"]
    none = score_time(None, 90_000, registry=EvidenceRegistry())
    assert none.assessable is False


def test_evidence_id_not_reused_across_dims():
    used: set[str] = set()
    assert claim_evidence(used, "same", evidence="证据片段甲") is True
    assert claim_evidence(used, "same", evidence="证据片段甲") is False
    assert claim_evidence(used, None) is False
    assert claim_evidence(used, "") is False
    assert claim_evidence(used, "   ") is False


def test_assemble_pro_rata_and_full():
    dims = {
        k: IntroScoreDimension(score=float(DIM_MAX[k]), max_score=float(DIM_MAX[k]), assessable=True)
        for k in DIM_MAX
    }
    full = assemble_score(dims)
    assert full.score_mode == "full"
    assert full.overall_score == 100

    dims2 = dict(dims)
    dims2["camera"] = IntroScoreDimension(
        score=0, max_score=15, assessable=False, unavailable_reason="x"
    )
    # raw 85 / 85 * 100
    pro = assemble_score(dims2)
    assert pro.score_mode == "pro_rata"
    assert pro.overall_score == 100
    assert pro.raw_max == 85

    dims3 = dict(dims2)
    dims3["content"] = IntroScoreDimension(score=10, max_score=20, assessable=True)
    pro2 = assemble_score(dims3)
    assert pro2.score_mode == "pro_rata"
    assert pro2.raw_score == 75  # 10+15+20+20+10 (no camera)
    assert abs(pro2.overall_score - round(75 / 85 * 100, 2)) < 0.01


def test_deduction_cannot_exceed_dim_max():
    from app.schemas.intro_practice_score import IntroScoreDeduction
    from app.services.intro_practice_scoring import _dim_from_deductions

    used: set[str] = set()
    deds = [
        IntroScoreDeduction(code="content_background", title="a", points=10, evidence="e", evidence_id="a"),
        IntroScoreDeduction(code="content_skills", title="b", points=10, evidence="e", evidence_id="b"),
        IntroScoreDeduction(code="content_project", title="c", points=10, evidence="e", evidence_id="c"),
    ]
    for d in deds:
        claim_evidence(used, d.evidence_id, evidence=d.evidence or d.code)
    dim = _dim_from_deductions(max_score=20, deductions=deds)
    assert dim.score == 0
    assert sum(x.points for x in dim.deductions) == 20


def test_scorer_full_marks_with_injected_llm():
    """P5.3: empty LLM + solid intro → mid/high, not automatic 100 (camera/naturalness caps)."""
    scorer = IntroPracticeScorer()
    score = scorer.score(
        transcript="大家好我是候选人，有三年 Python 经验，负责过电商推荐项目并提升 CTR 12%。",
        expression={
            "speech_rate_cpm": 150,
            "pause": {"available": True, "count": 1, "max_ms": 600, "threshold_ms": 500},
            "fillers": {"per_minute": 1.0, "ranking": []},
            "audio_duration_ms": 90_000,
            "duration_ms": 90_000,
            "effective_char_count": 80,
        },
        asr={"words": [{"text": "大家", "begin_time": 0, "end_time": 100}], "duration_ms": 90_000},
        behavior_bundle={
            "coverage": {"frames_total": 100, "valid_face_frames": 80, "coverage_ratio": 0.85},
            "events": [],
        },
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=90_000,
        target_duration_ms=90_000,
        llm_semantic=_empty_llm(),
    )
    assert score.rules_version == SCORING_RULES_VERSION
    assert score.score_mode in {"full", "pro_rata"}
    assert 60 <= score.overall_score <= 100
    assert score.coverage.assessable_dimensions >= 5


def test_scorer_min_scores():
    """P5.3: tiny nonsense transcript is invalid — no normal percentage path."""
    scorer = IntroPracticeScorer()
    score = scorer.score(
        transcript="嗯。",
        expression={
            "speech_rate_cpm": 80,
            "pause": {"available": True, "count": 12, "max_ms": 5000, "threshold_ms": 500},
            "fillers": {"per_minute": 20.0, "ranking": [{"word": "嗯", "count": 5}]},
        },
        asr=None,
        behavior_bundle={
            "coverage": {"frames_total": 100, "valid_face_frames": 90, "coverage_ratio": 0.9},
            "events": [
                {
                    "type": "repeated_looking_down",
                    "start_ms": 0,
                    "end_ms": 8000,
                    "duration_ms": 8000,
                    "count": 3,
                },
            ],
        },
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=15_000,
        target_duration_ms=90_000,
        llm_semantic=_harsh_llm("嗯。"),
    )
    assert score.score_mode == "invalid"
    assert score.overall_score == 0
    assert score.meta["validity"]["status"] == "invalid"


# ----- API -----


def test_score_requires_auth(client: TestClient):
    resp = client.post(f"{API}/intro-practices/1/score", json={})
    assert resp.status_code in (401, 403)


def test_score_cross_user_denied(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    ha = _register(client, "a")
    hb = _register(client, "b")
    sid = _create_session(client, ha)
    _seed_transcript(client, ha, sid)
    with patch.object(IntroPracticeScorer, "_call_llm_semantic", return_value=_empty_llm()):
        resp = client.post(f"{API}/intro-practices/{sid}/score", headers=hb, json={})
    assert resp.status_code == 404


def test_score_requires_transcript(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "noasr")
    sid = _create_session(client, h)
    resp = client.post(f"{API}/intro-practices/{sid}/score", headers=h, json={})
    assert resp.status_code == 400


def test_score_six_dims_ok(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "ok")
    sid = _create_session(client, h)
    _seed_transcript(client, h, sid)
    _seed_behavior(client, h, sid)
    with patch.object(IntroPracticeScorer, "_call_llm_semantic", return_value=_empty_llm()):
        resp = client.post(
            f"{API}/intro-practices/{sid}/score",
            headers=h,
            json={"target_duration_ms": 90_000},
        )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["overall_score"] is not None
    assert 0 <= data["overall_score"] <= 100
    score = data["score"]
    assert score["rules_version"] == SCORING_RULES_VERSION
    assert set(score["dimensions"].keys()) == set(DIM_MAX.keys())
    assert data["score"]["coverage"]["total_dimensions"] == 6
    assert 0 <= float(score["overall_score"]) <= 100


def test_score_no_camera_pro_rata(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "nocam")
    sid = _create_session(client, h)
    _seed_transcript(client, h, sid)
    with patch.object(IntroPracticeScorer, "_call_llm_semantic", return_value=_empty_llm()):
        resp = client.post(f"{API}/intro-practices/{sid}/score", headers=h, json={})
    assert resp.status_code == 200, resp.text
    score = resp.json()["data"]["score"]
    assert score["dimensions"]["camera"]["assessable"] is False
    assert score["score_mode"] == "pro_rata"
    assert score["coverage"]["assessable_dimensions"] == 5


def test_score_no_asr_timestamps_still_fluency(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "nopause")
    sid = _create_session(client, h)
    _seed_transcript(client, h, sid, with_pause=False, rate=250.0, fillers_pm=12.0)
    with patch.object(IntroPracticeScorer, "_call_llm_semantic", return_value=_empty_llm()):
        resp = client.post(f"{API}/intro-practices/{sid}/score", headers=h, json={})
    assert resp.status_code == 200
    flu = resp.json()["data"]["score"]["dimensions"]["fluency"]
    assert flu["assessable"] is True
    codes = {d["code"] for d in flu["deductions"]}
    assert "fluency_pause_count" not in codes
    assert "fluency_speech_rate" in codes or "fluency_fillers" in codes


def test_score_failure_keeps_old(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "keep")
    sid = _create_session(client, h)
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
    assert got.status_code == 200
    assert got.json()["data"]["score_json"] == old


def test_score_history_and_compare(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "hist")
    s1 = _create_session(client, h)
    _seed_transcript(client, h, s1, duration_ms=90_000)
    with patch.object(IntroPracticeScorer, "_call_llm_semantic", return_value=_harsh_llm()):
        r1 = client.post(f"{API}/intro-practices/{s1}/score", headers=h, json={})
    assert r1.status_code == 200

    s2 = _create_session(client, h)
    _seed_transcript(client, h, s2, duration_ms=90_000)
    with patch.object(IntroPracticeScorer, "_call_llm_semantic", return_value=_empty_llm()):
        r2 = client.post(f"{API}/intro-practices/{s2}/score", headers=h, json={})
    assert r2.status_code == 200

    hist = client.get(f"{API}/intro-practices/score-history", headers=h)
    assert hist.status_code == 200
    items = hist.json()["data"]["items"]
    assert len(items) >= 2

    cmp_resp = client.get(f"{API}/intro-practices/{s2}/score-compare", headers=h)
    assert cmp_resp.status_code == 200
    body = cmp_resp.json()["data"]
    assert body["comparable"] is True
    assert body["previous_id"] == s1
    assert body["score_delta"] is not None
    assert isinstance(body["improved_codes"], list)
    assert isinstance(body["new_codes"], list)
    assert isinstance(body["repeated_codes"], list)


def test_score_compare_different_coverage_flagged(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _register(client, "cov")
    s1 = _create_session(client, h)
    _seed_transcript(client, h, s1)
    _seed_behavior(client, h, s1)
    with patch.object(IntroPracticeScorer, "_call_llm_semantic", return_value=_empty_llm()):
        assert client.post(f"{API}/intro-practices/{s1}/score", headers=h, json={}).status_code == 200

    s2 = _create_session(client, h)
    _seed_transcript(client, h, s2)
    # no behavior → camera unassessable → pro_rata
    with patch.object(IntroPracticeScorer, "_call_llm_semantic", return_value=_empty_llm()):
        assert client.post(f"{API}/intro-practices/{s2}/score", headers=h, json={}).status_code == 200

    cmp_resp = client.get(f"{API}/intro-practices/{s2}/score-compare", headers=h)
    body = cmp_resp.json()["data"]
    assert body["comparable"] is True
    assert body["score_mode_current"] == "pro_rata"
    assert body["reason"]  # coverage note
    assert body["dimension_deltas"]["camera"] is None


def test_score_unconfigured(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "")
    h = _register(client, "nocfg")
    sid = _create_session(client, h)
    _seed_transcript(client, h, sid)
    resp = client.post(f"{API}/intro-practices/{sid}/score", headers=h, json={})
    assert resp.status_code == 503


# ----- P5.1 reliability -----


def test_p51_empty_evidence_id_rejected_or_stabilized():
    reg = EvidenceRegistry()
    assert reg.try_claim(evidence_id=None, evidence="", code="c", dim="content") is None
    assert reg.try_claim(evidence_id="", evidence="  ", code="c", dim="content") is None
    assert reg.try_claim(evidence_id="   ", evidence="", code="c", dim="content") is None
    # Empty id + non-empty evidence → stable auto id
    eid = reg.try_claim(evidence_id=None, evidence="真实证据甲", code="content_background", dim="content")
    assert eid and eid.startswith("auto:")
    # Same text different id → blocked
    assert (
        reg.try_claim(
            evidence_id="other-id",
            evidence="真实证据甲",
            code="structure_opening",
            dim="structure",
        )
        is None
    )


def test_p51_same_evidence_id_cross_dim_blocked():
    reg = EvidenceRegistry()
    assert reg.try_claim(evidence_id="eid-1", evidence="片段一", code="a", dim="content") is not None
    assert reg.try_claim(evidence_id="eid-1", evidence="片段二", code="b", dim="structure") is None


def test_p51_same_evidence_text_different_id_blocked():
    reg = EvidenceRegistry()
    assert reg.try_claim(evidence_id="id-a", evidence="同一句话", code="a", dim="content") is not None
    assert reg.try_claim(evidence_id="id-b", evidence="同一  句话", code="b", dim="naturalness") is None


def test_p51_different_evidence_both_claimed():
    reg = EvidenceRegistry()
    a = reg.try_claim(evidence_id="id-a", evidence="证据甲", code="a", dim="content")
    b = reg.try_claim(evidence_id="id-b", evidence="证据乙", code="b", dim="structure")
    assert a and b and a != b


def test_p51_llm_evidence_must_be_transcript_substring():
    reg = EvidenceRegistry()
    transcript = "大家好我是测试候选人有Python项目经验并负责过后端系统开发"
    ok = _parse_llm_deduction_list(
        [
            {
                "code": "content_background",
                "title": "ok",
                "points": 2,
                "evidence": "测试候选人",
                "evidence_id": "e1",
            }
        ],
        dim="content",
        registry=reg,
        allowed_codes={"content_background"},
        transcript=transcript,
        asr_timestamps=set(),
    )
    assert len(ok) == 1
    assert ok[0].evidence == "测试候选人"

    bad = _parse_llm_deduction_list(
        [
            {
                "code": "content_skills",
                "title": "hallucination",
                "points": 2,
                "evidence": "哈佛大学博士",
                "evidence_id": "e2",
            }
        ],
        dim="content",
        registry=reg,
        allowed_codes={"content_skills"},
        transcript=transcript,
        asr_timestamps=set(),
    )
    assert bad == []
    assert any(r["reason"] == "evidence_not_in_transcript" for r in reg.rejections)


def test_p51_llm_empty_and_partial_evidence_rejected():
    reg = EvidenceRegistry()
    transcript = "大家好我是测试候选人"
    empty = _parse_llm_deduction_list(
        [{"code": "content_background", "title": "x", "points": 2, "evidence": "", "evidence_id": "e"}],
        dim="content",
        registry=reg,
        allowed_codes={"content_background"},
        transcript=transcript,
        asr_timestamps=set(),
    )
    assert empty == []
    # Partial / rewritten — not contiguous substring after normalize
    partial = _parse_llm_deduction_list(
        [
            {
                "code": "content_skills",
                "title": "x",
                "points": 2,
                "evidence": "大家好候选人",  # missing 我是测试
                "evidence_id": "e2",
            }
        ],
        dim="content",
        registry=reg,
        allowed_codes={"content_skills"},
        transcript=transcript,
        asr_timestamps=set(),
    )
    assert partial == []
    assert evidence_in_transcript("大家好 我是", transcript) is True


def test_p51_llm_timestamp_sanitized():
    reg = EvidenceRegistry()
    transcript = "大家好我是测试候选人有Python项目经验并负责过后端系统开发"
    asr_ts = {0, 400, 600, 2000}
    out = _parse_llm_deduction_list(
        [
            {
                "code": "content_background",
                "title": "t",
                "points": 2,
                "evidence": "大家好",
                "evidence_id": "t1",
                "start_ms": 999999,
                "end_ms": 1000000,
            },
            {
                "code": "content_skills",
                "title": "t2",
                "points": 2,
                "evidence": "测试候选人",
                "evidence_id": "t2",
                "start_ms": 0,
                "end_ms": 400,
            },
            {
                "code": "content_project",
                "title": "t3",
                "points": 2,
                "evidence": "Python",
                "evidence_id": "t3",
                "start_ms": 10,
                "end_ms": None,
            },
        ],
        dim="content",
        registry=reg,
        allowed_codes={"content_background", "content_skills", "content_project"},
        transcript=transcript,
        asr_timestamps=asr_ts,
    )
    by_code = {d.code: d for d in out}
    assert by_code["content_background"].start_ms is None
    assert by_code["content_background"].end_ms is None
    assert by_code["content_skills"].start_ms == 0
    assert by_code["content_skills"].end_ms == 400
    assert by_code["content_project"].start_ms is None
    assert by_code["content_project"].end_ms is None


def test_p51_no_asr_timestamps_cleared():
    reg = EvidenceRegistry()
    out = _parse_llm_deduction_list(
        [
            {
                "code": "content_background",
                "title": "t",
                "points": 2,
                "evidence": "大家好",
                "evidence_id": "t1",
                "start_ms": 0,
                "end_ms": 100,
            }
        ],
        dim="content",
        registry=reg,
        allowed_codes={"content_background"},
        transcript="大家好我是测试",
        asr_timestamps=set(),
    )
    assert len(out) == 1
    assert out[0].start_ms is None and out[0].end_ms is None


def test_p51_empty_transcript_no_semantic_deductions():
    scorer = IntroPracticeScorer()
    score = scorer.score(
        transcript="   ",
        expression={"speech_rate_cpm": 150, "pause": {"available": False}, "fillers": {"per_minute": 1}},
        asr=None,
        behavior_bundle=None,
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=90_000,
        llm_semantic=_harsh_llm(SEED_TRANSCRIPT),
    )
    # API layer usually blocks empty transcript; scorer itself marks semantic dims unassessable
    assert score.dimensions["content"].assessable is False
    assert score.dimensions["structure"].assessable is False
    assert score.dimensions["naturalness"].assessable is False


def test_p51_naturalness_cannot_reuse_fluency_evidence_or_topics():
    scorer = IntroPracticeScorer()
    transcript = "大家好然后我继续介绍项目经验以及Python与FastAPI相关实践"
    score = scorer.score(
        transcript=transcript,
        expression={
            "speech_rate_cpm": 150,
            "pause": {"available": False},
            "fillers": {"per_minute": 12.0, "ranking": [{"word": "然后", "count": 2}]},
            "audio_duration_ms": 90_000,
            "duration_ms": 90_000,
            "effective_char_count": 40,
        },
        asr={"words": [{"text": "然后", "begin_time": 200, "end_time": 400}], "duration_ms": 90_000},
        behavior_bundle=None,
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=90_000,
        llm_semantic={
            "content_deductions": [],
            "structure_deductions": [],
            "naturalness_deductions": [
                {
                    "code": "natural_mechanical",
                    "title": "口头禅偏多",
                    "points": 4,
                    "evidence": "然后",
                    "evidence_id": "nat-filler",
                },
                {
                    "code": "natural_template",
                    "title": "语速过快",
                    "points": 4,
                    "evidence": "大家好",
                    "evidence_id": "nat-rate",
                },
                {
                    "code": "natural_repetition",
                    "title": "背诵式表达",
                    "points": 4,
                    "evidence": "介绍项目经验",
                    "evidence_id": "nat-mech",
                },
            ],
            "_provider": "test",
            "_model": "mock",
        },
    )
    flu_codes = {d.code for d in score.dimensions["fluency"].deductions}
    assert "fluency_fillers" in flu_codes
    nat_codes = {d.code for d in score.dimensions["naturalness"].deductions}
    # filler / rate topics blocked; mechanical/recital with distinct text kept
    assert "natural_mechanical" not in nat_codes
    assert "natural_template" not in nat_codes
    assert "natural_repetition" in nat_codes


def test_p51_mechanical_expression_still_scores():
    scorer = IntroPracticeScorer()
    transcript = "首先第一点其次第二点再次第三点综上所述我负责过完整交付"
    score = scorer.score(
        transcript=transcript,
        expression={
            "speech_rate_cpm": 150,
            "pause": {"available": False},
            "fillers": {"per_minute": 0.5, "ranking": []},
            "audio_duration_ms": 90_000,
            "duration_ms": 90_000,
            "effective_char_count": 40,
        },
        asr=None,
        behavior_bundle=None,
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=90_000,
        llm_semantic={
            "content_deductions": [],
            "structure_deductions": [],
            "naturalness_deductions": [
                {
                    "code": "natural_mechanical",
                    "title": "机械化表达",
                    "points": 5,
                    "evidence": "首先第一点其次第二点",
                    "evidence_id": "m1",
                },
                {
                    "code": "natural_template",
                    "title": "模板化收尾",
                    "points": 4,
                    "evidence": "综上所述",
                    "evidence_id": "m2",
                },
            ],
            "_provider": "test",
            "_model": "mock",
        },
    )
    codes = {d.code for d in score.dimensions["naturalness"].deductions}
    assert "natural_mechanical" in codes
    assert "natural_template" in codes


def test_p51_looking_down_and_repeated_mutex():
    reg = EvidenceRegistry()
    bundle = {
        "coverage": {"frames_total": 100, "valid_face_frames": 80, "coverage_ratio": 0.8},
        "events": [
            {
                "type": "looking_down",
                "start_ms": 1000,
                "end_ms": 4000,
                "duration_ms": 3000,
                "count": 1,
            },
            {
                "type": "repeated_looking_down",
                "start_ms": 5000,
                "end_ms": 9000,
                "duration_ms": 4000,
                "count": 3,
            },
            {
                "type": "looking_down",
                "start_ms": 10000,
                "end_ms": 12000,
                "duration_ms": 2000,
                "count": 1,
            },
        ],
    }
    dim = score_camera(bundle, registry=reg)
    assert len(dim.deductions) == 1
    assert dim.deductions[0].code == "camera_repeated_looking_down"


def test_p51_duplicate_camera_event_submission_once():
    reg = EvidenceRegistry()
    bundle = {
        "coverage": {"frames_total": 80, "valid_face_frames": 60, "coverage_ratio": 0.75},
        "events": [
            {
                "type": "lateral_scan",
                "start_ms": 100,
                "end_ms": 800,
                "duration_ms": 700,
                "count": 2,
            },
            {
                "type": "lateral_scan",
                "start_ms": 100,
                "end_ms": 800,
                "duration_ms": 700,
                "count": 2,
            },
        ],
    }
    dim = score_camera(bundle, registry=reg)
    assert len(dim.deductions) == 1
    assert dim.deductions[0].code == "camera_lateral_scan"


def test_p51_invalid_llm_deduction_does_not_fail_whole_score():
    scorer = IntroPracticeScorer()
    score = scorer.score(
        transcript=SEED_TRANSCRIPT,
        expression={
            "speech_rate_cpm": 150,
            "pause": {"available": False},
            "fillers": {"per_minute": 1.0, "ranking": []},
            "audio_duration_ms": 90_000,
            "duration_ms": 90_000,
            "effective_char_count": 40,
        },
        asr={"words": [{"text": "大家", "begin_time": 0, "end_time": 100}], "duration_ms": 90_000},
        behavior_bundle=None,
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=90_000,
        llm_semantic={
            "content_deductions": [
                {
                    "code": "content_background",
                    "title": "bad",
                    "points": 4,
                    "evidence": "完全不存在的证据",
                    "evidence_id": "bad",
                },
                {
                    "code": "content_skills",
                    "title": "ok",
                    "points": 2,
                    "evidence": "Python",
                    "evidence_id": "ok",
                },
            ],
            "structure_deductions": [],
            "naturalness_deductions": [],
            "_provider": "test",
            "_model": "mock",
        },
    )
    assert score.dimensions["content"].assessable is True
    codes = {d.code for d in score.dimensions["content"].deductions}
    # P5.3: presence quality hit on skills kept; forged background evidence still rejected.
    # Missing facets may also appear as rule absence codes.
    assert "content_skills" in codes
    assert any(r["reason"] == "evidence_not_in_transcript" for r in score.meta.get("rejected_deductions", []))
    # Forged presence evidence must not become a presence deduction; absence may still exist via rules.
    presence_bg = [
        d for d in score.dimensions["content"].deductions
        if d.code == "content_background" and d.evidence_kind == "presence"
    ]
    assert presence_bg == []


# ----- P5.1 reliability -----


def test_p51_empty_evidence_id_rejected_or_stabilized():
    reg = EvidenceRegistry()
    assert reg.try_claim(evidence_id=None, evidence="", code="c", dim="content") is None
    assert reg.try_claim(evidence_id="", evidence="  ", code="c", dim="content") is None
    assert reg.try_claim(evidence_id="   ", evidence="", code="c", dim="content") is None
    # Empty id + non-empty evidence → stable auto id
    eid = reg.try_claim(evidence_id=None, evidence="真实证据甲", code="content_background", dim="content")
    assert eid and eid.startswith("auto:")
    # Same text different id → blocked
    assert (
        reg.try_claim(
            evidence_id="other-id",
            evidence="真实证据甲",
            code="structure_opening",
            dim="structure",
        )
        is None
    )


def test_p51_same_evidence_id_cross_dim_blocked():
    reg = EvidenceRegistry()
    assert reg.try_claim(evidence_id="eid-1", evidence="片段一", code="a", dim="content") is not None
    assert reg.try_claim(evidence_id="eid-1", evidence="片段二", code="b", dim="structure") is None


def test_p51_same_evidence_text_different_id_blocked():
    reg = EvidenceRegistry()
    assert reg.try_claim(evidence_id="id-a", evidence="同一句话", code="a", dim="content") is not None
    assert reg.try_claim(evidence_id="id-b", evidence="同一  句话", code="b", dim="naturalness") is None


def test_p51_different_evidence_both_claimed():
    reg = EvidenceRegistry()
    a = reg.try_claim(evidence_id="id-a", evidence="证据甲", code="a", dim="content")
    b = reg.try_claim(evidence_id="id-b", evidence="证据乙", code="b", dim="structure")
    assert a and b and a != b


def test_p51_llm_evidence_must_be_transcript_substring():
    reg = EvidenceRegistry()
    transcript = "大家好我是测试候选人有Python项目经验并负责过后端系统开发"
    ok = _parse_llm_deduction_list(
        [
            {
                "code": "content_background",
                "title": "ok",
                "points": 2,
                "evidence": "测试候选人",
                "evidence_id": "e1",
            }
        ],
        dim="content",
        registry=reg,
        allowed_codes={"content_background"},
        transcript=transcript,
        asr_timestamps=set(),
    )
    assert len(ok) == 1
    assert ok[0].evidence == "测试候选人"

    bad = _parse_llm_deduction_list(
        [
            {
                "code": "content_skills",
                "title": "hallucination",
                "points": 2,
                "evidence": "哈佛大学博士",
                "evidence_id": "e2",
            }
        ],
        dim="content",
        registry=reg,
        allowed_codes={"content_skills"},
        transcript=transcript,
        asr_timestamps=set(),
    )
    assert bad == []
    assert any(r["reason"] == "evidence_not_in_transcript" for r in reg.rejections)


def test_p51_llm_empty_and_partial_evidence_rejected():
    reg = EvidenceRegistry()
    transcript = "大家好我是测试候选人"
    empty = _parse_llm_deduction_list(
        [{"code": "content_background", "title": "x", "points": 2, "evidence": "", "evidence_id": "e"}],
        dim="content",
        registry=reg,
        allowed_codes={"content_background"},
        transcript=transcript,
        asr_timestamps=set(),
    )
    assert empty == []
    # Partial / rewritten — not contiguous substring after normalize
    partial = _parse_llm_deduction_list(
        [
            {
                "code": "content_skills",
                "title": "x",
                "points": 2,
                "evidence": "大家好候选人",  # missing 我是测试
                "evidence_id": "e2",
            }
        ],
        dim="content",
        registry=reg,
        allowed_codes={"content_skills"},
        transcript=transcript,
        asr_timestamps=set(),
    )
    assert partial == []
    assert evidence_in_transcript("大家好 我是", transcript) is True


def test_p51_llm_timestamp_sanitized():
    reg = EvidenceRegistry()
    transcript = "大家好我是测试候选人有Python项目经验并负责过后端系统开发"
    asr_ts = {0, 400, 600, 2000}
    out = _parse_llm_deduction_list(
        [
            {
                "code": "content_background",
                "title": "t",
                "points": 2,
                "evidence": "大家好",
                "evidence_id": "t1",
                "start_ms": 999999,
                "end_ms": 1000000,
            },
            {
                "code": "content_skills",
                "title": "t2",
                "points": 2,
                "evidence": "测试候选人",
                "evidence_id": "t2",
                "start_ms": 0,
                "end_ms": 400,
            },
            {
                "code": "content_project",
                "title": "t3",
                "points": 2,
                "evidence": "Python",
                "evidence_id": "t3",
                "start_ms": 10,
                "end_ms": None,
            },
        ],
        dim="content",
        registry=reg,
        allowed_codes={"content_background", "content_skills", "content_project"},
        transcript=transcript,
        asr_timestamps=asr_ts,
    )
    by_code = {d.code: d for d in out}
    assert by_code["content_background"].start_ms is None
    assert by_code["content_background"].end_ms is None
    assert by_code["content_skills"].start_ms == 0
    assert by_code["content_skills"].end_ms == 400
    assert by_code["content_project"].start_ms is None
    assert by_code["content_project"].end_ms is None


def test_p51_no_asr_timestamps_cleared():
    reg = EvidenceRegistry()
    out = _parse_llm_deduction_list(
        [
            {
                "code": "content_background",
                "title": "t",
                "points": 2,
                "evidence": "大家好",
                "evidence_id": "t1",
                "start_ms": 0,
                "end_ms": 100,
            }
        ],
        dim="content",
        registry=reg,
        allowed_codes={"content_background"},
        transcript="大家好我是测试",
        asr_timestamps=set(),
    )
    assert len(out) == 1
    assert out[0].start_ms is None and out[0].end_ms is None


def test_p51_empty_transcript_no_semantic_deductions():
    scorer = IntroPracticeScorer()
    score = scorer.score(
        transcript="   ",
        expression={"speech_rate_cpm": 150, "pause": {"available": False}, "fillers": {"per_minute": 1}},
        asr=None,
        behavior_bundle=None,
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=90_000,
        llm_semantic=_harsh_llm(SEED_TRANSCRIPT),
    )
    # API layer usually blocks empty transcript; scorer itself marks semantic dims unassessable
    assert score.dimensions["content"].assessable is False
    assert score.dimensions["structure"].assessable is False
    assert score.dimensions["naturalness"].assessable is False


def test_p51_naturalness_cannot_reuse_fluency_evidence_or_topics():
    scorer = IntroPracticeScorer()
    transcript = "大家好然后我继续介绍项目经验以及Python与FastAPI相关实践"
    score = scorer.score(
        transcript=transcript,
        expression={
            "speech_rate_cpm": 150,
            "pause": {"available": False},
            "fillers": {"per_minute": 12.0, "ranking": [{"word": "然后", "count": 2}]},
            "audio_duration_ms": 90_000,
            "duration_ms": 90_000,
            "effective_char_count": 40,
        },
        asr={"words": [{"text": "然后", "begin_time": 200, "end_time": 400}], "duration_ms": 90_000},
        behavior_bundle=None,
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=90_000,
        llm_semantic={
            "content_deductions": [],
            "structure_deductions": [],
            "naturalness_deductions": [
                {
                    "code": "natural_mechanical",
                    "title": "口头禅偏多",
                    "points": 4,
                    "evidence": "然后",
                    "evidence_id": "nat-filler",
                },
                {
                    "code": "natural_template",
                    "title": "语速过快",
                    "points": 4,
                    "evidence": "大家好",
                    "evidence_id": "nat-rate",
                },
                {
                    "code": "natural_repetition",
                    "title": "背诵式表达",
                    "points": 4,
                    "evidence": "介绍项目经验",
                    "evidence_id": "nat-mech",
                },
            ],
            "_provider": "test",
            "_model": "mock",
        },
    )
    flu_codes = {d.code for d in score.dimensions["fluency"].deductions}
    assert "fluency_fillers" in flu_codes
    nat_codes = {d.code for d in score.dimensions["naturalness"].deductions}
    # filler / rate topics blocked; mechanical/recital with distinct text kept
    assert "natural_mechanical" not in nat_codes
    assert "natural_template" not in nat_codes
    assert "natural_repetition" in nat_codes


def test_p51_mechanical_expression_still_scores():
    scorer = IntroPracticeScorer()
    transcript = "首先第一点其次第二点再次第三点综上所述我负责过完整交付"
    score = scorer.score(
        transcript=transcript,
        expression={
            "speech_rate_cpm": 150,
            "pause": {"available": False},
            "fillers": {"per_minute": 0.5, "ranking": []},
            "audio_duration_ms": 90_000,
            "duration_ms": 90_000,
            "effective_char_count": 40,
        },
        asr=None,
        behavior_bundle=None,
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=90_000,
        llm_semantic={
            "content_deductions": [],
            "structure_deductions": [],
            "naturalness_deductions": [
                {
                    "code": "natural_mechanical",
                    "title": "机械化表达",
                    "points": 5,
                    "evidence": "首先第一点其次第二点",
                    "evidence_id": "m1",
                },
                {
                    "code": "natural_template",
                    "title": "模板化收尾",
                    "points": 4,
                    "evidence": "综上所述",
                    "evidence_id": "m2",
                },
            ],
            "_provider": "test",
            "_model": "mock",
        },
    )
    codes = {d.code for d in score.dimensions["naturalness"].deductions}
    assert "natural_mechanical" in codes
    assert "natural_template" in codes


def test_p51_looking_down_and_repeated_mutex():
    reg = EvidenceRegistry()
    bundle = {
        "coverage": {"frames_total": 100, "valid_face_frames": 80, "coverage_ratio": 0.8},
        "events": [
            {
                "type": "looking_down",
                "start_ms": 1000,
                "end_ms": 4000,
                "duration_ms": 3000,
                "count": 1,
            },
            {
                "type": "repeated_looking_down",
                "start_ms": 5000,
                "end_ms": 9000,
                "duration_ms": 4000,
                "count": 3,
            },
            {
                "type": "looking_down",
                "start_ms": 10000,
                "end_ms": 12000,
                "duration_ms": 2000,
                "count": 1,
            },
        ],
    }
    dim = score_camera(bundle, registry=reg)
    assert len(dim.deductions) == 1
    assert dim.deductions[0].code == "camera_repeated_looking_down"


def test_p51_duplicate_camera_event_submission_once():
    reg = EvidenceRegistry()
    bundle = {
        "coverage": {"frames_total": 80, "valid_face_frames": 60, "coverage_ratio": 0.75},
        "events": [
            {
                "type": "lateral_scan",
                "start_ms": 100,
                "end_ms": 800,
                "duration_ms": 700,
                "count": 2,
            },
            {
                "type": "lateral_scan",
                "start_ms": 100,
                "end_ms": 800,
                "duration_ms": 700,
                "count": 2,
            },
        ],
    }
    dim = score_camera(bundle, registry=reg)
    assert len(dim.deductions) == 1
    assert dim.deductions[0].code == "camera_lateral_scan"


def test_p51_invalid_llm_deduction_does_not_fail_whole_score():
    scorer = IntroPracticeScorer()
    score = scorer.score(
        transcript=SEED_TRANSCRIPT,
        expression={
            "speech_rate_cpm": 150,
            "pause": {"available": False},
            "fillers": {"per_minute": 1.0, "ranking": []},
            "audio_duration_ms": 90_000,
            "duration_ms": 90_000,
            "effective_char_count": 40,
        },
        asr={"words": [{"text": "大家", "begin_time": 0, "end_time": 100}], "duration_ms": 90_000},
        behavior_bundle=None,
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=90_000,
        llm_semantic={
            "content_deductions": [
                {
                    "code": "content_background",
                    "title": "bad",
                    "points": 4,
                    "evidence": "完全不存在的证据",
                    "evidence_id": "bad",
                },
                {
                    "code": "content_skills",
                    "title": "ok",
                    "points": 2,
                    "evidence": "Python",
                    "evidence_id": "ok",
                },
            ],
            "structure_deductions": [],
            "naturalness_deductions": [],
            "_provider": "test",
            "_model": "mock",
        },
    )
    assert score.dimensions["content"].assessable is True
    codes = {d.code for d in score.dimensions["content"].deductions}
    assert "content_skills" in codes
    presence_bg = [
        d for d in score.dimensions["content"].deductions
        if d.code == "content_background" and d.evidence_kind == "presence"
    ]
    assert presence_bg == []
    assert any(r["reason"] == "evidence_not_in_transcript" for r in score.meta.get("rejected_deductions", []))
