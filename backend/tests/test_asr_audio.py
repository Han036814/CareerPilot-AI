"""Phase 1 voice interview: audio upload + ASR wiring (mocked DashScope / ffmpeg)."""

from __future__ import annotations

import io
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services.asr_service import AsrResult, validate_audio_upload
from fastapi import HTTPException


API = "/api/v1"


def _register(client: TestClient, suffix: str = "") -> dict:
    email = f"asr_{uuid.uuid4().hex[:10]}{suffix}@example.com"
    # Unique fake CN mobile for registration schema (not used for SMS here).
    phone = f"1{uuid.uuid4().int % 10**10:010d}"
    resp = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Career123",
            "nickname": f"ASR用户{suffix}",
            "phone": phone,
        },
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _create_resume(client: TestClient, h: dict) -> int:
    resp = client.post(
        f"{API}/resumes",
        headers=h,
        json={
            "title": "ASR简历",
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
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["id"]


def _create_job(client: TestClient, h: dict) -> dict:
    resp = client.post(
        f"{API}/jobs",
        headers=h,
        json={
            "title": "后端工程师",
            "company_name": "ASR公司",
            "location": "上海",
            "education_requirement": "本科",
            "years_min": 1,
            "years_text": "1年",
            "required_skills": ["Python"],
            "responsibilities": "开发",
            "requirements": "Python",
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def _create_interview(client: TestClient, h: dict) -> dict:
    rid = _create_resume(client, h)
    job = _create_job(client, h)
    created = client.post(
        f"{API}/interviews",
        headers=h,
        json={
            "resume_id": rid,
            "job_id": job["id"],
            "interview_type": "综合面试",
            "difficulty": "中级",
            "question_count": 3,
        },
    )
    assert created.status_code == 200, created.text
    return created.json()["data"]


def _webm_bytes() -> bytes:
    return b"\x1a\x45\xdf\xa3" + b"\x00" * 64


def test_validate_audio_reject_empty():
    with pytest.raises(HTTPException) as ei:
        validate_audio_upload(data=b"", filename="a.webm", content_type="audio/webm")
    assert ei.value.status_code == 400


def test_upload_answer_audio_requires_auth(client: TestClient):
    resp = client.post(
        f"{API}/interviews/1/answers/audio",
        data={"question_id": 1},
        files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
    )
    assert resp.status_code == 401


def test_upload_answer_audio_unconfigured(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "")
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "")
    h = _register(client, "nocfg")
    data = _create_interview(client, h)
    iid = data["id"]
    qid = data["questions"][0]["id"]
    resp = client.post(
        f"{API}/interviews/{iid}/answers/audio",
        headers=h,
        data={"question_id": str(qid)},
        files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
    )
    assert resp.status_code == 503
    assert "语音识别未配置" in resp.json()["detail"]


def test_upload_answer_audio_wrong_question(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    h = _register(client, "wq")
    data = _create_interview(client, h)
    iid = data["id"]
    resp = client.post(
        f"{API}/interviews/{iid}/answers/audio",
        headers=h,
        data={"question_id": "99999999"},
        files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
    )
    assert resp.status_code == 404


def test_upload_answer_audio_cross_user(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    h1 = _register(client, "u1")
    h2 = _register(client, "u2")
    data = _create_interview(client, h1)
    iid = data["id"]
    qid = data["questions"][0]["id"]
    resp = client.post(
        f"{API}/interviews/{iid}/answers/audio",
        headers=h2,
        data={"question_id": str(qid)},
        files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
    )
    assert resp.status_code == 404


def test_upload_answer_audio_success_mocked(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    h = _register(client, "ok")
    data = _create_interview(client, h)
    iid = data["id"]
    qid = data["questions"][0]["id"]

    # Seed an existing answer that must remain if we later fail; here we succeed and replace.
    seeded = client.post(
        f"{API}/interviews/{iid}/answers",
        headers=h,
        json={"question_id": qid, "answer_text": "旧答案保留测试"},
    )
    assert seeded.status_code == 200

    def _fake_convert(src: Path, dst: Path) -> Path:
        dst.write_bytes(b"RIFF....WAVEfmt ")
        return dst

    with (
        patch("app.services.interview_service.convert_to_wav_16k_mono", side_effect=_fake_convert),
        patch(
            "app.services.interview_service.transcribe_wav_file",
            return_value=AsrResult(text="这是识别出的中文回答", model="paraformer-realtime-v2"),
        ),
    ):
        resp = client.post(
            f"{API}/interviews/{iid}/answers/audio",
            headers=h,
            data={"question_id": str(qid)},
            files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["code"] == 0
    q = next(x for x in body["data"]["questions"] if x["id"] == qid)
    assert q["answer_text"] == "这是识别出的中文回答"
    assert q["answered_at"]


def test_upload_answer_audio_failure_keeps_old_answer(client: TestClient, monkeypatch):
    from app.services.asr_service import AsrError

    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    h = _register(client, "keep")
    data = _create_interview(client, h)
    iid = data["id"]
    qid = data["questions"][0]["id"]
    client.post(
        f"{API}/interviews/{iid}/answers",
        headers=h,
        json={"question_id": qid, "answer_text": "不应被覆盖"},
    )

    def _fake_convert(src: Path, dst: Path) -> Path:
        dst.write_bytes(b"RIFF")
        return dst

    with (
        patch("app.services.interview_service.convert_to_wav_16k_mono", side_effect=_fake_convert),
        patch(
            "app.services.interview_service.transcribe_wav_file",
            side_effect=AsrError("模拟识别失败"),
        ),
    ):
        resp = client.post(
            f"{API}/interviews/{iid}/answers/audio",
            headers=h,
            data={"question_id": str(qid)},
            files={"file": ("a.webm", io.BytesIO(_webm_bytes()), "audio/webm")},
        )
    assert resp.status_code == 502
    got = client.get(f"{API}/interviews/{iid}", headers=h)
    q = next(x for x in got.json()["data"]["questions"] if x["id"] == qid)
    assert q["answer_text"] == "不应被覆盖"
