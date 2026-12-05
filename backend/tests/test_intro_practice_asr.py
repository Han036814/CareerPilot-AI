"""P2 intro-practice: analyze-audio ASR + expression persistence (mocked DashScope)."""

from __future__ import annotations

import io
import json
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services.asr_service import AsrError, AsrResult, validate_audio_upload
from fastapi import HTTPException


API = "/api/v1"


def _register(client: TestClient, suffix: str = "") -> dict:
    email = f"intro_asr_{uuid.uuid4().hex[:10]}{suffix}@example.com"
    phone = f"1{uuid.uuid4().int % 10**10:010d}"
    resp = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Career123",
            "nickname": f"自介ASR{suffix}",
            "phone": phone,
        },
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _create_session(client: TestClient, h: dict) -> int:
    resp = client.post(f"{API}/intro-practices", headers=h, json={})
    assert resp.status_code == 200, resp.text
    return int(resp.json()["data"]["id"])


def _webm_bytes() -> bytes:
    return b"\x1a\x45\xdf\xa3" + b"\x00" * 64


def _wav_header_bytes() -> bytes:
    # Minimal RIFF/WAVE sniff target (not a full valid PCM file).
    return b"RIFF" + (56).to_bytes(4, "little") + b"WAVEfmt " + b"\x00" * 40


def test_analyze_audio_requires_auth(client: TestClient):
    resp = client.post(
        f"{API}/intro-practices/1/analyze-audio",
        files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
    )
    assert resp.status_code in (401, 403)


def test_analyze_audio_cross_user_denied(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    ha = _register(client, "a")
    hb = _register(client, "b")
    sid = _create_session(client, ha)
    resp = client.post(
        f"{API}/intro-practices/{sid}/analyze-audio",
        headers=hb,
        files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
    )
    assert resp.status_code == 404


def test_analyze_audio_rejects_bad_mime(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    h = _register(client, "mime")
    sid = _create_session(client, h)
    resp = client.post(
        f"{API}/intro-practices/{sid}/analyze-audio",
        headers=h,
        files={"file": ("x.txt", io.BytesIO(b"hello world not audio"), "text/plain")},
    )
    assert resp.status_code == 400


def test_analyze_audio_rejects_oversize(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    monkeypatch.setattr(settings, "asr_max_audio_mb", 1)
    h = _register(client, "big")
    sid = _create_session(client, h)
    huge = b"\x1a\x45\xdf\xa3" + b"\x00" * (1024 * 1024 + 64)
    resp = client.post(
        f"{API}/intro-practices/{sid}/analyze-audio",
        headers=h,
        files={"file": ("a.webm", io.BytesIO(huge), "audio/webm")},
    )
    assert resp.status_code == 400
    assert "大小" in resp.json()["detail"]


def test_validate_audio_reject_empty_shared():
    with pytest.raises(HTTPException) as ei:
        validate_audio_upload(data=b"", filename="a.webm", content_type="audio/webm")
    assert ei.value.status_code == 400


def test_analyze_audio_success_persists_asr_and_expression(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    h = _register(client, "ok")
    sid = _create_session(client, h)
    client.put(
        f"{API}/intro-practices/{sid}",
        headers=h,
        json={"status": "completed", "duration_ms": 3500},
    )

    def _fake_convert(src: Path, dst: Path) -> Path:
        dst.write_bytes(_wav_header_bytes())
        return dst

    asr = AsrResult(
        text="大家好然后我是测试嗯",
        model="paraformer-realtime-v2",
        request_id="rid-intro-1",
        sentences=(
            {
                "text": "大家好然后我是测试嗯",
                "begin_time": 0,
                "end_time": 3200,
                "words": [
                    {"text": "大家", "begin_time": 0, "end_time": 400},
                    {"text": "好", "begin_time": 400, "end_time": 600},
                    {"text": "然后", "begin_time": 1400, "end_time": 1700},
                    {"text": "我", "begin_time": 1700, "end_time": 1850},
                    {"text": "是", "begin_time": 1850, "end_time": 2000},
                    {"text": "测试", "begin_time": 2000, "end_time": 2500},
                    {"text": "嗯", "begin_time": 2800, "end_time": 3000},
                ],
            },
        ),
        words=(
            {"text": "大家", "begin_time": 0, "end_time": 400},
            {"text": "好", "begin_time": 400, "end_time": 600},
            {"text": "然后", "begin_time": 1400, "end_time": 1700},
            {"text": "我", "begin_time": 1700, "end_time": 1850},
            {"text": "是", "begin_time": 1850, "end_time": 2000},
            {"text": "测试", "begin_time": 2000, "end_time": 2500},
            {"text": "嗯", "begin_time": 2800, "end_time": 3000},
        ),
        duration_ms=3200,
    )

    removed: list[Path] = []
    real_unlink = Path.unlink

    def _tracking_unlink(self, *args, **kwargs):
        removed.append(self)
        return real_unlink(self, *args, **kwargs)

    with (
        patch("app.services.intro_practice_service.convert_to_wav_16k_mono", side_effect=_fake_convert),
        patch("app.services.intro_practice_service.transcribe_wav_file", return_value=asr),
        patch.object(Path, "unlink", _tracking_unlink),
    ):
        resp = client.post(
            f"{API}/intro-practices/{sid}/analyze-audio",
            headers=h,
            files={"file": ("intro.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
        )

    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["status"] == "transcribed"
    assert data["transcript_text"] == "大家好然后我是测试嗯"
    # P5.3.2: MediaRecorder recording duration must NOT be overwritten by ASR/WAV.
    assert data["duration_ms"] == 3500
    assert data["expression_ready"] is True
    assert data["expression"] is not None
    assert data["expression"]["source"] == "asr"
    assert data["expression"]["speech_rate_cpm"] is not None
    assert data["expression"]["fillers"]["total"] >= 1
    assert data["expression"]["audio_duration_ms"] == 3200
    assert data["expression"]["duration_ms"] == 3200
    assert data["expression"]["duration_kind"] == "audio"
    assert data["asr"] is not None
    assert data["asr"]["sentences"][0]["begin_time"] == 0
    assert data["asr"]["words"][0]["end_time"] == 400
    assert data["asr"]["duration_ms"] == 3200
    assert data["asr"]["request_id"] == "rid-intro-1"

    raw = json.loads(data["expression_json"])
    assert "asr" in raw
    assert raw["asr"]["words"][2]["begin_time"] == 1400
    assert raw["audio_duration_ms"] == 3200
    assert raw["duration_kind"] == "audio"

    # Temp files cleaned (src + wav at least attempted).
    assert any("upload" in str(p) or "intro_16k" in str(p) for p in removed)


def test_analyze_audio_asr_failure_keeps_previous(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    h = _register(client, "fail")
    sid = _create_session(client, h)

    # Seed a successful analysis first.
    def _fake_convert(src: Path, dst: Path) -> Path:
        dst.write_bytes(_wav_header_bytes())
        return dst

    good = AsrResult(
        text="第一次识别成功",
        model="paraformer-realtime-v2",
        sentences=({"text": "第一次识别成功", "begin_time": 0, "end_time": 1000, "words": []},),
        words=(),
        duration_ms=1000,
    )
    with (
        patch("app.services.intro_practice_service.convert_to_wav_16k_mono", side_effect=_fake_convert),
        patch("app.services.intro_practice_service.transcribe_wav_file", return_value=good),
    ):
        ok = client.post(
            f"{API}/intro-practices/{sid}/analyze-audio",
            headers=h,
            files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
        )
    assert ok.status_code == 200
    assert ok.json()["data"]["transcript_text"] == "第一次识别成功"

    with (
        patch("app.services.intro_practice_service.convert_to_wav_16k_mono", side_effect=_fake_convert),
        patch(
            "app.services.intro_practice_service.transcribe_wav_file",
            side_effect=AsrError("模拟识别失败"),
        ),
    ):
        bad = client.post(
            f"{API}/intro-practices/{sid}/analyze-audio",
            headers=h,
            files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
        )
    assert bad.status_code == 502

    got = client.get(f"{API}/intro-practices/{sid}", headers=h)
    assert got.status_code == 200
    body = got.json()["data"]
    assert body["status"] == "failed"
    assert body["transcript_text"] == "第一次识别成功"
    assert body["expression_json"]
    # No fabricated replacement text
    assert "虚假" not in (body["transcript_text"] or "")


def test_analyze_audio_reanalyze_overwrites_on_success(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    h = _register(client, "re")
    sid = _create_session(client, h)

    def _fake_convert(src: Path, dst: Path) -> Path:
        dst.write_bytes(_wav_header_bytes())
        return dst

    first = AsrResult(text="旧稿", model="m", duration_ms=800, sentences=(), words=())
    second = AsrResult(
        text="新稿内容",
        model="m",
        duration_ms=1500,
        sentences=({"text": "新稿内容", "begin_time": 10, "end_time": 1400, "words": []},),
        words=(),
    )

    with (
        patch("app.services.intro_practice_service.convert_to_wav_16k_mono", side_effect=_fake_convert),
        patch("app.services.intro_practice_service.transcribe_wav_file", return_value=first),
    ):
        assert (
            client.post(
                f"{API}/intro-practices/{sid}/analyze-audio",
                headers=h,
                files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
            ).status_code
            == 200
        )

    with (
        patch("app.services.intro_practice_service.convert_to_wav_16k_mono", side_effect=_fake_convert),
        patch("app.services.intro_practice_service.transcribe_wav_file", return_value=second),
    ):
        resp = client.post(
            f"{API}/intro-practices/{sid}/analyze-audio",
            headers=h,
            files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
        )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["transcript_text"] == "新稿内容"
    assert data["status"] == "transcribed"
    assert data["asr"]["sentences"][0]["begin_time"] == 10


def test_analyze_audio_unconfigured(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "")
    h = _register(client, "nocfg")
    sid = _create_session(client, h)
    resp = client.post(
        f"{API}/intro-practices/{sid}/analyze-audio",
        headers=h,
        files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
    )
    assert resp.status_code == 503
