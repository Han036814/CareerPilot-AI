"""P5.3.4: expression_json PUT guard, ASR score invalidation, fluency dedup gate."""

from __future__ import annotations

import io
import json
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import settings
from app.schemas.intro_practice_score import SCORING_RULES_VERSION
from app.services.asr_service import AsrError, AsrResult
from app.services.intro_practice_scoring import (
    EvidenceRegistry,
    IntroPracticeScorer,
    fluency_gate_effective_chars,
    parse_score_json,
    score_fluency,
)
from intro_practice_test_helpers import seed_server_expression

API = "/api/v1"


def _auth(client: TestClient, tag: str) -> dict:
    email = f"p534_{uuid.uuid4().hex[:8]}{tag}@example.com"
    phone = f"14{uuid.uuid4().int % 10**9:09d}"
    resp = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Passw0rd!",
            "nickname": f"p534{tag}",
            "phone": phone,
        },
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _create(client: TestClient, h: dict) -> int:
    resp = client.post(f"{API}/intro-practices", headers=h, json={})
    assert resp.status_code == 200, resp.text
    return int(resp.json()["data"]["id"])


def _wav_header_bytes() -> bytes:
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


def _empty_llm() -> dict:
    return {
        "content_deductions": [],
        "structure_deductions": [],
        "naturalness_deductions": [],
        "_provider": "test",
        "_model": "mock",
    }


def _expr(audio_ms: int = 60_000, chars: int = 80) -> dict:
    return {
        "source": "asr",
        "speech_rate_cpm": 150,
        "pause": {"available": False},
        "fillers": {"per_minute": 0.5, "ranking": []},
        "audio_duration_ms": audio_ms,
        "duration_ms": audio_ms,
        "duration_kind": "audio",
        "effective_char_count": chars,
    }


def test_rules_version_is_1_4():
    assert SCORING_RULES_VERSION == "1.4"


def test_put_expression_json_rejected(client: TestClient):
    h = _auth(client, "putx")
    sid = _create(client, h)
    resp = client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={"expression_json": json.dumps({"speech_rate_cpm": 999})},
    )
    assert resp.status_code == 422, resp.text
    assert "expression_json" in resp.text
    got = client.get(f"{API}/intro-practices/{sid}", headers=h)
    assert got.json()["data"]["expression_json"] is None


def test_asr_still_writes_expression_json(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    h = _auth(client, "asrwrite")
    sid = _create(client, h)
    client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={"status": "completed", "duration_ms": 9000},
    )

    def _fake_convert(src: Path, dst: Path) -> Path:
        dst.write_bytes(_wav_header_bytes())
        return dst

    asr = AsrResult(
        text="大家好我叫张三我使用Python",
        model="m",
        duration_ms=4440,
        sentences=(),
        words=(),
    )
    with (
        patch("app.services.intro_practice_service.convert_to_wav_16k_mono", side_effect=_fake_convert),
        patch("app.services.intro_practice_service.transcribe_wav_file", return_value=asr),
    ):
        resp = client.post(
            f"{API}/intro-practices/{sid}/analyze-audio",
            headers=h,
            files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
        )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["expression_json"]
    assert data["expression"]["audio_duration_ms"] == 4440
    assert data["duration_ms"] == 9000


def test_asr_transcript_change_clears_score(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _auth(client, "clr")
    sid = _create(client, h)
    client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={"status": "completed", "duration_ms": 60_000},
    )
    seed_server_expression(
        sid,
        transcript="大家好我是旧转写有Python项目经验足够长的内容用于评分测试",
        expression=_expr(60_000, 80),
        duration_ms=60_000,
    )
    with patch.object(IntroPracticeScorer, "_call_llm_semantic", return_value=_empty_llm()):
        scored = client.post(f"{API}/intro-practices/{sid}/score", headers=h, json={})
    assert scored.status_code == 200, scored.text
    assert scored.json()["data"]["score_json"]

    def _fake_convert(src: Path, dst: Path) -> Path:
        dst.write_bytes(_wav_header_bytes())
        return dst

    asr = AsrResult(
        text="大家好我是新转写内容完全不同了",
        model="m",
        duration_ms=5000,
        sentences=(),
        words=(),
    )
    with (
        patch("app.services.intro_practice_service.convert_to_wav_16k_mono", side_effect=_fake_convert),
        patch("app.services.intro_practice_service.transcribe_wav_file", return_value=asr),
    ):
        resp = client.post(
            f"{API}/intro-practices/{sid}/analyze-audio",
            headers=h,
            files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
        )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["transcript_text"] == "大家好我是新转写内容完全不同了"
    assert data["score_json"] is None
    assert data["score"] is None
    assert data["overall_score"] is None


def test_asr_same_transcript_keeps_score(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _auth(client, "keep")
    sid = _create(client, h)
    text = "大家好我是候选人有Python项目经验并负责过系统开发"
    client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={"status": "completed", "duration_ms": 60_000},
    )
    seed_server_expression(
        sid,
        transcript=text,
        expression=_expr(60_000, 80),
        duration_ms=60_000,
    )
    with patch.object(IntroPracticeScorer, "_call_llm_semantic", return_value=_empty_llm()):
        scored = client.post(f"{API}/intro-practices/{sid}/score", headers=h, json={})
    assert scored.status_code == 200
    old_score = scored.json()["data"]["score_json"]
    assert old_score

    def _fake_convert(src: Path, dst: Path) -> Path:
        dst.write_bytes(_wav_header_bytes())
        return dst

    asr = AsrResult(text=text, model="m", duration_ms=55_000, sentences=(), words=())
    with (
        patch("app.services.intro_practice_service.convert_to_wav_16k_mono", side_effect=_fake_convert),
        patch("app.services.intro_practice_service.transcribe_wav_file", return_value=asr),
    ):
        resp = client.post(
            f"{API}/intro-practices/{sid}/analyze-audio",
            headers=h,
            files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
        )
    assert resp.status_code == 200
    assert resp.json()["data"]["score_json"] == old_score


def test_asr_failure_keeps_score(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    monkeypatch.setattr(settings, "llm_api_key", "test-key")
    h = _auth(client, "failkeep")
    sid = _create(client, h)
    client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={"status": "completed", "duration_ms": 60_000},
    )
    seed_server_expression(
        sid,
        transcript="大家好我是测试候选人有Python项目经验足够内容",
        expression=_expr(60_000, 80),
        duration_ms=60_000,
    )
    with patch.object(IntroPracticeScorer, "_call_llm_semantic", return_value=_empty_llm()):
        scored = client.post(f"{API}/intro-practices/{sid}/score", headers=h, json={})
    assert scored.status_code == 200
    old_score = scored.json()["data"]["score_json"]
    old_transcript = scored.json()["data"]["transcript_text"]

    def _fake_convert(src: Path, dst: Path) -> Path:
        dst.write_bytes(_wav_header_bytes())
        return dst

    with (
        patch("app.services.intro_practice_service.convert_to_wav_16k_mono", side_effect=_fake_convert),
        patch(
            "app.services.intro_practice_service.transcribe_wav_file",
            side_effect=AsrError("模拟失败"),
        ),
    ):
        bad = client.post(
            f"{API}/intro-practices/{sid}/analyze-audio",
            headers=h,
            files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
        )
    assert bad.status_code == 502
    got = client.get(f"{API}/intro-practices/{sid}", headers=h)
    assert got.json()["data"]["score_json"] == old_score
    assert got.json()["data"]["transcript_text"] == old_transcript


def test_repeated_text_cannot_pad_fluency_char_gate():
    repeated = "大家好，我叫张三。" * 8
    chars, source = fluency_gate_effective_chars(repeated, {"effective_char_count": 200})
    assert source == "transcript_deduped"
    assert chars is not None
    assert chars < 24
    dim = score_fluency(
        {
            "speech_rate_cpm": 150,
            "pause": {"available": False},
            "fillers": {"per_minute": 0},
            "audio_duration_ms": 60_000,
            "duration_ms": 60_000,
            "effective_char_count": 200,
        },
        registry=EvidenceRegistry(),
        audio_duration_ms=60_000,
        transcript=repeated,
    )
    assert dim.assessable is False
    assert dim.unavailable_reason == "insufficient_speech_sample"


def test_normal_intro_fluency_still_assessable():
    text = (
        "大家好，我叫李华，本科计算机专业，熟悉 Python 与 FastAPI，"
        "负责过智能招聘助手项目，主导接口设计，将匹配准确率提升了百分之十二，谢谢。"
    )
    chars, _ = fluency_gate_effective_chars(text)
    assert chars is not None and chars >= 24
    dim = score_fluency(
        {
            "speech_rate_cpm": 155,
            "pause": {"available": True, "count": 1, "max_ms": 500, "threshold_ms": 500},
            "fillers": {"per_minute": 0.5, "ranking": []},
            "audio_duration_ms": 60_000,
            "duration_ms": 60_000,
            "effective_char_count": 200,
        },
        registry=EvidenceRegistry(),
        audio_duration_ms=60_000,
        transcript=text,
    )
    assert dim.assessable is True


def test_legacy_score_json_still_parsable():
    raw = json.dumps(
        {
            "version": "1.1",
            "rules_version": "1.1",
            "overall_score": 70,
            "total_score": 70,
            "max_score": 100,
            "raw_score": 70,
            "raw_max": 100,
            "score_mode": "full",
            "dimensions": {
                "content": {"score": 10, "max_score": 20, "assessable": True},
                "structure": {"score": 10, "max_score": 15, "assessable": True},
                "fluency": {"score": 15, "max_score": 20, "assessable": True},
                "naturalness": {"score": 12, "max_score": 20, "assessable": True},
                "camera": {"score": 13, "max_score": 15, "assessable": True},
                "time": {"score": 10, "max_score": 10, "assessable": True},
            },
            "coverage": {"assessable_dimensions": 6, "total_dimensions": 6, "ratio": 1},
            "meta": {},
        },
        ensure_ascii=False,
    )
    parsed = parse_score_json(raw)
    assert parsed is not None
    assert parsed.rules_version == "1.1"
    assert parsed.overall_score == 70
