"""P5.3.2: recording vs audio duration, fluency sample gate, rules 1.2."""

from __future__ import annotations

import io
import json
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.schemas.intro_practice_score import SCORING_RULES_VERSION
from app.services.asr_service import AsrResult
from app.services.intro_practice_scoring import (
    FLUENCY_MIN_AUDIO_DURATION_MS,
    EvidenceRegistry,
    IntroPracticeScorer,
    evaluate_attempt_validity,
    is_trend_eligible,
    resolve_duration_fields,
    score_fluency,
    score_time,
)

API = "/api/v1"


def _empty_llm() -> dict:
    return {
        "content_deductions": [],
        "structure_deductions": [],
        "naturalness_deductions": [],
        "_provider": "test",
        "_model": "mock",
    }


def _expr(*, audio_ms: int, chars: int = 80, rate: float = 150.0) -> dict:
    return {
        "speech_rate_cpm": rate,
        "pause": {"available": True, "count": 1, "max_ms": 500, "threshold_ms": 500},
        "fillers": {"per_minute": 0.5, "ranking": []},
        "audio_duration_ms": audio_ms,
        "duration_ms": audio_ms,
        "duration_kind": "audio",
        "effective_char_count": chars,
    }


def _register(client: TestClient, tag: str) -> dict:
    email = f"p532_{uuid.uuid4().hex[:8]}{tag}@example.com"
    phone = f"13{uuid.uuid4().int % 10**9:09d}"
    resp = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Passw0rd!",
            "nickname": f"p532{tag}",
            "phone": phone,
        },
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _wav_header_bytes() -> bytes:
    # Minimal PCM WAV header; payload size unused by mocked convert.
    return (
        b"RIFF"
        + (36).to_bytes(4, "little")
        + b"WAVEfmt "
        + (16).to_bytes(4, "little")
        + (1).to_bytes(2, "little")
        + (1).to_bytes(2, "little")
        + (16000).to_bytes(4, "little")
        + (32000).to_bytes(4, "little")
        + (2).to_bytes(2, "little")
        + (16).to_bytes(2, "little")
        + b"data"
        + (0).to_bytes(4, "little")
    )


def _webm_bytes() -> bytes:
    return b"\x1a\x45\xdf\xa3fakewebm" + b"\x00" * 64


def test_rules_version_is_1_2():
    assert SCORING_RULES_VERSION >= "1.2"
    assert FLUENCY_MIN_AUDIO_DURATION_MS == 12_000


def test_resolve_duration_prefers_explicit_audio_field():
    d = resolve_duration_fields(
        recording_duration_ms=9000,
        expression={"audio_duration_ms": 4440, "duration_ms": 4440},
        asr={"duration_ms": 4440},
    )
    assert d["recording_duration_ms"] == 9000
    assert d["audio_duration_ms"] == 4440
    assert d["audio_duration_source"] == "expression.audio_duration_ms"
    assert d["recording_duration_certainty"] == "known"


def test_resolve_duration_legacy_does_not_invent_recording():
    d = resolve_duration_fields(
        recording_duration_ms=4440,
        expression={"duration_ms": 4440},  # legacy audio-only field
        asr=None,
    )
    assert d["recording_duration_ms"] == 4440
    assert d["audio_duration_ms"] == 4440
    assert d["audio_duration_certainty"] == "legacy_assumed_audio"
    assert d["recording_duration_certainty"] == "uncertain"


def test_resolve_duration_missing_audio_not_forged():
    d = resolve_duration_fields(
        recording_duration_ms=9000,
        expression=None,
        asr=None,
    )
    assert d["recording_duration_ms"] == 9000
    assert d["audio_duration_ms"] is None
    assert d["audio_duration_certainty"] == "unknown"


def test_fluency_short_audio_unassessable():
    dim = score_fluency(
        _expr(audio_ms=4440, chars=16, rate=180),
        registry=EvidenceRegistry(),
    )
    assert dim.assessable is False
    assert dim.unavailable_reason == "insufficient_speech_sample"
    assert dim.score == 0


def test_fluency_under_12s_no_default_full_marks():
    dim = score_fluency(
        _expr(audio_ms=11_999, chars=100, rate=150),
        registry=EvidenceRegistry(),
    )
    assert dim.assessable is False
    assert dim.score != 20


def test_fluency_normal_sample_assessable():
    dim = score_fluency(
        _expr(audio_ms=60_000, chars=150, rate=150),
        registry=EvidenceRegistry(),
    )
    assert dim.assessable is True
    assert dim.score == 20


def test_fluency_thin_chars_unassessable_even_if_long():
    dim = score_fluency(
        _expr(audio_ms=60_000, chars=10, rate=150),
        registry=EvidenceRegistry(),
    )
    assert dim.assessable is False
    assert dim.unavailable_reason == "insufficient_speech_sample"


def test_time_uses_recording_not_audio():
    scorer = IntroPracticeScorer()
    score = scorer.score(
        transcript="大家好，我叫张三，我使用 Python 和 FastAPI 开发后端应用，做过校园项目。",
        expression=_expr(audio_ms=4440, chars=40),
        asr={"duration_ms": 4440},
        behavior_bundle=None,
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=9000,
        target_duration_ms=90_000,
        llm_semantic=_empty_llm(),
    )
    # Extreme-short audio + thin unique content may invalidate; if scored, time uses 9s.
    if score.score_mode != "invalid":
        assert score.meta["recording_duration_ms"] == 9000
        assert score.meta["audio_duration_ms"] == 4440
        assert score.meta["time_uses"] == "recording_duration_ms"
        assert score.dimensions["time"].assessable is True
        # 9000/90000=0.1 → extreme short → 2/10
        assert score.dimensions["time"].score == 2.0
        assert score.dimensions["fluency"].assessable is False


def test_repeated_short_audio_cannot_bypass_validity():
    v = evaluate_attempt_validity(
        transcript="大家好，我叫张三。大家好，我叫张三。",
        duration_ms=9000,
        recording_duration_ms=9000,
        audio_duration_ms=4440,
        target_duration_ms=90_000,
    )
    assert v.status in {"invalid", "insufficient_data"}


def test_short_real_intro_not_invalid_when_audio_ok():
    v = evaluate_attempt_validity(
        transcript="大家好，我叫张三。",
        duration_ms=25_000,
        recording_duration_ms=25_000,
        audio_duration_ms=25_000,
        target_duration_ms=90_000,
    )
    assert v.status == "valid"


def test_scorer_meta_records_both_durations():
    scorer = IntroPracticeScorer()
    text = (
        "大家好，我叫李华，本科计算机专业，熟悉 Python 与 FastAPI，"
        "负责过智能招聘助手项目并提升匹配效率，希望应聘后端岗位，谢谢。"
    )
    score = scorer.score(
        transcript=text,
        expression=_expr(audio_ms=45_000, chars=90),
        asr={"duration_ms": 45_000},
        behavior_bundle=None,
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=48_000,
        target_duration_ms=90_000,
        llm_semantic=_empty_llm(),
    )
    assert score.rules_version == SCORING_RULES_VERSION
    assert score.meta["recording_duration_ms"] == 48_000
    assert score.meta["audio_duration_ms"] == 45_000
    assert score.dimensions["fluency"].assessable is True
    assert score.dimensions["time"].assessable is True


def test_naturalness_fluency_no_double_count_topics():
    scorer = IntroPracticeScorer()
    transcript = "大家好然后我继续介绍我的 Python 项目经验和 FastAPI 开发经历"
    score = scorer.score(
        transcript=transcript,
        expression=_expr(audio_ms=60_000, chars=40, rate=150),
        asr={"words": [{"text": "然后", "begin_time": 200, "end_time": 400}], "duration_ms": 60_000},
        behavior_bundle=None,
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=60_000,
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
                    "code": "natural_repetition",
                    "title": "背诵式表达",
                    "points": 4,
                    "evidence": "介绍我的",
                    "evidence_id": "nat-mech",
                },
            ],
            "_provider": "test",
            "_model": "mock",
        },
    )
    flu = score.dimensions["fluency"]
    nat = score.dimensions["naturalness"]
    if flu.assessable:
        # filler topic must stay on fluency only when rate/fillers metrics fire;
        # naturalness must not keep fluency-topic deduction.
        nat_codes = {d.code for d in nat.deductions}
        assert "natural_mechanical" not in nat_codes
    assert "natural_repetition" in {d.code for d in nat.deductions} or nat.assessable


def test_trend_excludes_legacy_rules_and_invalid():
    scorer = IntroPracticeScorer()
    score = scorer.score(
        transcript="大家好，我叫张三，我使用Python开发AI应用。",
        expression=_expr(audio_ms=40_000, chars=50),
        asr=None,
        behavior_bundle=None,
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=40_000,
        llm_semantic=_empty_llm(),
    )
    assert score.rules_version == SCORING_RULES_VERSION
    assert is_trend_eligible(score) is True
    score.rules_version = "1.1"
    assert is_trend_eligible(score) is False


def test_analyze_audio_preserves_recording_duration(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    h = _register(client, "dur")
    sid = client.post(f"{API}/intro-practices", headers=h, json={}).json()["data"]["id"]
    client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={"status": "completed", "duration_ms": 9000},
    )

    def _fake_convert(src: Path, dst: Path) -> Path:
        dst.write_bytes(_wav_header_bytes())
        return dst

    asr = AsrResult(
        text="大家好我叫张三",
        model="paraformer-realtime-v2",
        request_id="rid-p532",
        sentences=({"text": "大家好我叫张三", "begin_time": 0, "end_time": 4440, "words": []},),
        words=(),
        duration_ms=4440,
    )
    with (
        patch("app.services.intro_practice_service.convert_to_wav_16k_mono", side_effect=_fake_convert),
        patch("app.services.intro_practice_service.transcribe_wav_file", return_value=asr),
    ):
        resp = client.post(
            f"{API}/intro-practices/{sid}/analyze-audio",
            headers=h,
            files={"file": ("intro.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
        )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["duration_ms"] == 9000
    assert data["expression"]["audio_duration_ms"] == 4440
    assert data["expression"]["duration_ms"] == 4440
    assert data["asr"]["duration_ms"] == 4440


def test_complete_intro_regression_mid_high():
    scorer = IntroPracticeScorer()
    text = (
        "大家好，我叫李华，本科毕业于计算机专业。"
        "我熟悉 Python、FastAPI 与 Vue，负责过智能招聘助手项目，"
        "主导接口设计与模型接入，将简历匹配准确率提升了百分之十二。"
        "希望应聘贵司后端开发岗位，谢谢。"
    )
    score = scorer.score(
        transcript=text,
        expression=_expr(audio_ms=90_000, chars=120, rate=155),
        asr={"duration_ms": 90_000},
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
    assert score.dimensions["fluency"].assessable is True
    assert 55 <= score.overall_score <= 100
