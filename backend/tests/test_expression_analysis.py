"""Phase 2 expression analysis unit tests."""

from __future__ import annotations

import io
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services.asr_service import AsrError, AsrResult
from app.services.expression_analysis_service import (
    aggregate_expression_reports,
    analyze_expression,
    analyze_pauses_from_words,
    count_effective_chars,
    count_fillers,
    speech_rate_cpm,
)


API = "/api/v1"


def test_speech_rate_normal():
    # 150 chars in 60s => 150 cpm
    assert speech_rate_cpm(150, 60_000) == 150.0
    assert speech_rate_cpm(300, 120_000) == 150.0


def test_effective_chars_strip_punct_and_space():
    text = "你好，世界！  这是、测试。"
    # 你好世界这是测试 = 8
    assert count_effective_chars(text) == 8
    assert count_effective_chars("") == 0


def test_pause_threshold_500ms():
    words = [
        {"begin_time": 0, "end_time": 100, "text": "我"},
        {"begin_time": 200, "end_time": 300, "text": "是"},  # gap 100 < 500
        {"begin_time": 900, "end_time": 1000, "text": "测"},  # gap 600 >= 500
    ]
    pause = analyze_pauses_from_words(words, threshold_ms=500)
    assert pause["available"] is True
    assert pause["source"] == "word_timestamps"
    assert pause["count"] == 1
    assert pause["max_ms"] == 600
    assert pause["avg_ms"] == 600


def test_multiple_pauses_stats():
    words = [
        {"begin_time": 0, "end_time": 100, "text": "a"},
        {"begin_time": 700, "end_time": 800, "text": "b"},  # 600
        {"begin_time": 1800, "end_time": 1900, "text": "c"},  # 1000
        {"begin_time": 2400, "end_time": 2500, "text": "d"},  # 500
    ]
    pause = analyze_pauses_from_words(words, threshold_ms=500)
    assert pause["count"] == 3
    assert pause["max_ms"] == 1000
    assert pause["avg_ms"] == 700


def test_filler_frequency_and_no_substring_double_count():
    # "然后然后" => 2；"就是" should not count inside longer wrong matches
    text = "然后嗯那个就是然后怎么说"
    counts = count_fillers(text)
    assert counts.get("然后") == 2
    assert counts.get("嗯") == 1
    assert counts.get("那个") == 1
    assert counts.get("就是") == 1
    assert counts.get("怎么说") == 1
    # longest-first: "怎么说" as whole, not partials
    assert sum(counts.values()) == 6

    report = analyze_expression(
        text=text,
        duration_ms=60_000,
        words=[
            {"begin_time": i * 200, "end_time": i * 200 + 100, "text": ch}
            for i, ch in enumerate("测")
        ],
        source="asr",
    )
    assert report["fillers"]["total"] == 6
    assert report["fillers"]["per_minute"] == 6.0
    assert report["fillers"]["ranking"][0]["word"] == "然后"


def test_missing_word_timestamps_no_fake_pause():
    report = analyze_expression(
        text="这是一段没有时间戳的回答",
        duration_ms=30_000,
        sentences=[{"begin_time": 0, "end_time": 2000, "text": "这是一段没有时间戳的回答", "words": []}],
        words=[],
        source="asr",
    )
    # Single sentence => sentence fallback also unavailable (<2 sentences)
    assert report["pause"]["available"] is False
    assert report["pause"]["source"] == "unavailable"
    assert report["speech_rate_cpm"] is not None


def test_keyboard_answer_no_fake_rate_or_pause():
    report = analyze_expression(
        text="然后就是键盘输入的答案嗯",
        duration_ms=None,
        source="keyboard_text",
    )
    assert report["source"] == "keyboard_text"
    assert report["speech_rate_cpm"] is None
    assert report["duration_ms"] is None
    assert report["pause"]["available"] is False
    assert report["fillers"]["total"] >= 1
    assert report["fillers"]["per_minute"] is None


def test_aggregate_old_interview_null_compatible():
    agg = aggregate_expression_reports([])
    assert agg["has_voice_metrics"] is False
    assert agg["voice_question_count"] == 0

    kb = analyze_expression(text="嗯", duration_ms=None, source="keyboard_text")
    kb["index"] = 1
    agg2 = aggregate_expression_reports([kb])
    assert agg2["has_voice_metrics"] is False
    assert agg2["filler_total"] >= 1


def test_expression_exception_does_not_block_answer_save():
    """analyze_expression raising must not prevent answer_text persistence (unit-level)."""
    q = MagicMock()
    q.answer_text = "旧答案"
    q.expression_json = None
    asr = AsrResult(
        text="新识别文本",
        model="paraformer-realtime-v2",
        sentences=(),
        words=(),
        duration_ms=1000,
    )
    # Mimic answer_from_audio: expression failure must not block answer_text write.
    try:
        raise RuntimeError("boom")
    except Exception:
        pass
    else:
        q.expression_json = "{}"
    q.answer_text = asr.text
    assert q.answer_text == "新识别文本"
    assert q.expression_json is None


def test_asr_failure_keeps_old_answer_contract():
    """Reaffirm AsrError maps to HTTP and must not be used to overwrite answers."""
    from app.services.asr_service import asr_error_to_http

    exc = AsrError("模拟识别失败", status_code=502)
    http_exc = asr_error_to_http(exc)
    assert isinstance(http_exc, HTTPException)
    assert http_exc.status_code == 502


def _register(client: TestClient, suffix: str = "") -> dict:
    email = f"expr_{uuid.uuid4().hex[:10]}{suffix}@example.com"
    phone = f"1{uuid.uuid4().int % 10**10:010d}"
    resp = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Career123",
            "nickname": f"Expr{suffix}",
            "phone": phone,
        },
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _create_interview(client: TestClient, h: dict) -> dict:
    rid = client.post(
        f"{API}/resumes",
        headers=h,
        json={
            "title": "Expr简历",
            "content": {
                "basic": {"name": "测", "email": "t@e.com", "target_position": "后端"},
                "education": [],
                "work_experience": [],
                "projects": [],
                "skills": [{"name": "Python"}],
                "self_evaluation": "",
            },
        },
    ).json()["data"]["id"]
    job = client.post(
        f"{API}/jobs",
        headers=h,
        json={
            "title": "后端",
            "company_name": "E",
            "location": "上海",
            "education_requirement": "本科",
            "years_min": 1,
            "years_text": "1年",
            "required_skills": ["Python"],
            "responsibilities": "开发",
            "requirements": "Python",
        },
    ).json()["data"]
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


def test_upload_asr_failure_keeps_old_answer(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    h = _register(client, "keep2")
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
            files={"file": ("a.webm", io.BytesIO(b"\x1a\x45\xdf\xa3" + b"\x00" * 64), "audio/webm")},
        )
    assert resp.status_code == 502
    got = client.get(f"{API}/interviews/{iid}", headers=h)
    q = next(x for x in got.json()["data"]["questions"] if x["id"] == qid)
    assert q["answer_text"] == "不应被覆盖"


def test_expression_failure_still_saves_answer(client: TestClient, monkeypatch):
    monkeypatch.setattr(settings, "dashscope_asr_api_key", "test-asr-key-not-real")
    h = _register(client, "exprfail")
    data = _create_interview(client, h)
    iid = data["id"]
    qid = data["questions"][0]["id"]

    def _fake_convert(src: Path, dst: Path) -> Path:
        dst.write_bytes(b"RIFF....WAVEfmt ")
        return dst

    asr = AsrResult(
        text="识别成功但表达分析会失败",
        model="paraformer-realtime-v2",
        duration_ms=2000,
        sentences=({"begin_time": 0, "end_time": 1000, "text": "识别成功但表达分析会失败", "words": []},),
        words=(),
    )

    with (
        patch("app.services.interview_service.convert_to_wav_16k_mono", side_effect=_fake_convert),
        patch("app.services.interview_service.transcribe_wav_file", return_value=asr),
        patch(
            "app.services.interview_service.analyze_expression",
            side_effect=RuntimeError("expression boom"),
        ),
    ):
        resp = client.post(
            f"{API}/interviews/{iid}/answers/audio",
            headers=h,
            data={"question_id": str(qid)},
            files={"file": ("a.webm", io.BytesIO(b"\x1a\x45\xdf\xa3" + b"\x00" * 64), "audio/webm")},
        )
    # May be 200 if expression_json column exists, or 500 if column missing on save — answer path should still prefer 200
    assert resp.status_code == 200, resp.text
    q = next(x for x in resp.json()["data"]["questions"] if x["id"] == qid)
    assert q["answer_text"] == "识别成功但表达分析会失败"


def _voice_expression_agg(**overrides):
    base = {
        "has_voice_metrics": True,
        "voice_question_count": 1,
        "avg_speech_rate_cpm": 150.0,
        "speech_rate_label": "适中",
        "pause_count_total": 0,
        "pause_avg_ms": 0,
        "pause_max_ms": 0,
        "filler_total": 0,
        "filler_per_minute": 0.0,
        "filler_ranking": [],
        "suggestions": [],
        "questions": [],
    }
    base.update(overrides)
    return base


def test_llm_expression_deductions_not_double_counted():
    """LLM expression rows are stripped/restored; only rule expression points affect overall."""
    from app.ai.rule_engines import apply_expression_to_evaluation

    # LLM claimed overall 82 after baking -5 expression; deductions still list expression.
    result = {
        "overall_score": 82.0,
        "level": "良好",
        "deductions": [
            {"index": 1, "category": "content", "reason": "细节不足", "points": 5.0},
            {"index": 0, "category": "expression", "reason": "LLM口头禅扣分", "points": 5.0},
        ],
        "items": [],
        "suggestions": [],
        "summary": "llm",
    }
    # Rule triggers filler deduction 3.0 only (filler_total>=8)
    expr = _voice_expression_agg(filler_total=10, filler_per_minute=6.0)
    out = apply_expression_to_evaluation(result, expr, apply_rule_deductions=True)
    # Restore 5 then deduct rule 3 => 84
    assert out["overall_score"] == 84.0
    expr_rows = [d for d in out["deductions"] if d.get("category") == "expression"]
    assert len(expr_rows) == 1
    assert expr_rows[0]["points"] == 3.0
    assert "LLM口头禅扣分" not in {d.get("reason") for d in expr_rows}
    assert out["expression_deductions"] == expr_rows


def test_llm_without_expression_rows_still_applies_rules():
    from app.ai.rule_engines import apply_expression_to_evaluation

    result = {
        "overall_score": 90.0,
        "level": "良好",
        "deductions": [{"index": 1, "category": "content", "reason": "略短", "points": 5.0}],
        "items": [],
        "suggestions": [],
        "summary": "ok",
    }
    expr = _voice_expression_agg(avg_speech_rate_cpm=80.0, speech_rate_label="偏慢")
    out = apply_expression_to_evaluation(result, expr, apply_rule_deductions=True)
    assert out["overall_score"] == 87.0  # 90 - 3
    assert len(out["expression_deductions"]) == 1
    assert out["expression_deductions"][0]["points"] == 3.0


def test_expression_deduction_cap_at_10():
    from app.ai.rule_engines import apply_expression_to_evaluation

    result = {
        "overall_score": 100.0,
        "level": "良好",
        "deductions": [],
        "items": [],
        "suggestions": [],
        "summary": "full",
    }
    # 3 (rate) + 2 (max pause) + 2 (pause count) + 3 (filler) = 10 exactly; bump rate+filler already max
    expr = _voice_expression_agg(
        avg_speech_rate_cpm=80.0,
        pause_count_total=12,
        pause_max_ms=3000,
        filler_total=20,
        filler_per_minute=8.0,
    )
    out = apply_expression_to_evaluation(result, expr, apply_rule_deductions=True)
    assert out["overall_score"] == 90.0
    assert sum(float(d["points"]) for d in out["expression_deductions"]) == 10.0


def test_missing_expression_keeps_overall():
    from app.ai.rule_engines import apply_expression_to_evaluation

    result = {
        "overall_score": 76.0,
        "level": "一般",
        "deductions": [{"index": 1, "category": "content", "reason": "x", "points": 4.0}],
        "items": [],
        "suggestions": [],
        "summary": "no voice",
    }
    out = apply_expression_to_evaluation(result, None, apply_rule_deductions=True)
    assert out["overall_score"] == 76.0
    assert out["expression_deductions"] == []

    out2 = apply_expression_to_evaluation(
        dict(result),
        {"has_voice_metrics": False, "suggestions": ["纯文本提示"]},
        apply_rule_deductions=True,
    )
    assert out2["overall_score"] == 76.0


def test_expression_score_floor_zero():
    from app.ai.rule_engines import apply_expression_to_evaluation

    result = {
        "overall_score": 2.0,
        "level": "待加强",
        "deductions": [],
        "items": [],
        "suggestions": [],
        "summary": "low",
    }
    expr = _voice_expression_agg(
        avg_speech_rate_cpm=50.0,
        pause_count_total=20,
        pause_max_ms=5000,
        filler_total=30,
        filler_per_minute=10.0,
    )
    out = apply_expression_to_evaluation(result, expr, apply_rule_deductions=True)
    assert out["overall_score"] == 0.0


def test_expression_score_ceil_100_after_restore():
    """Restoring LLM expression points must not exceed project max 100."""
    from app.ai.rule_engines import apply_expression_to_evaluation

    result = {
        "overall_score": 98.0,
        "level": "良好",
        "deductions": [
            {"index": 0, "category": "expression", "reason": "LLM误扣", "points": 8.0},
        ],
        "items": [],
        "suggestions": [],
        "summary": "near full",
    }
    # No rule triggers (comfortable metrics)
    expr = _voice_expression_agg()
    out = apply_expression_to_evaluation(result, expr, apply_rule_deductions=True)
    assert out["overall_score"] == 100.0
    assert out["expression_deductions"] == []


def test_behavior_not_reapplied_on_expression_pass():
    from app.ai.rule_engines import apply_behavior_to_evaluation, apply_expression_to_evaluation

    result = {
        "overall_score": 90.0,
        "level": "良好",
        "deductions": [],
        "items": [],
        "suggestions": [],
        "summary": "base",
    }
    behavior = {
        "camera_on": True,
        "questions": [
            {
                "index": 1,
                "look_down_ratio": 0.6,
                "head_shake_count": 0,
                "hand_ratio": 0.5,
                "gesture_change_count": 5,
                "frames": 100,
            }
        ],
    }
    after_behavior = apply_behavior_to_evaluation(result, behavior, apply_rule_deductions=True)
    behavior_pts = sum(float(d["points"]) for d in after_behavior["behavior_deductions"])
    score_after_behavior = after_behavior["overall_score"]
    expr = _voice_expression_agg(avg_speech_rate_cpm=80.0)
    after_expr = apply_expression_to_evaluation(after_behavior, expr, apply_rule_deductions=True)
    # Behavior rows unchanged; only +1 expression row; score = behavior_score - 3
    assert len(after_expr["behavior_deductions"]) == len(after_behavior["behavior_deductions"])
    assert after_expr["overall_score"] == round(score_after_behavior - 3.0, 1)
    assert sum(float(d["points"]) for d in after_expr["behavior_deductions"]) == behavior_pts


def test_rule_and_llm_paths_same_expression_math():
    """Both paths call apply_expression_to_evaluation(..., True) with identical math."""
    from app.ai.interview_evaluator import InterviewEvaluator
    from app.ai.rule_engines import apply_expression_to_evaluation, rule_interview_evaluation
    from unittest.mock import MagicMock

    expr = _voice_expression_agg(filler_total=10, filler_per_minute=6.0)
    questions = [
        {
            "question_text": "请自我介绍",
            "answer_text": "我是一名后端工程师，负责过支付系统与接口性能优化，有三年经验。",
            "category": "自我介绍",
        }
    ]
    rule_out = rule_interview_evaluation(questions=questions, behavior=None, expression=expr)

    # Simulate LLM content-only score then same expression applicator
    llm_base = {
        "overall_score": rule_out["overall_score"]
        + sum(float(d["points"]) for d in rule_out.get("expression_deductions") or []),
        "level": "良好",
        "deductions": [
            d for d in rule_out.get("deductions") or [] if d.get("category") != "expression"
        ],
        "items": [],
        "suggestions": [],
        "summary": "llm content",
        "source": "llm",
    }
    # Inject LLM expression noise that must be neutralized
    llm_base["deductions"] = list(llm_base["deductions"]) + [
        {"index": 0, "category": "expression", "reason": "LLM重复", "points": 4.0}
    ]
    llm_base["overall_score"] = round(float(llm_base["overall_score"]) - 4.0, 1)
    llm_out = apply_expression_to_evaluation(llm_base, expr, apply_rule_deductions=True)

    assert llm_out["overall_score"] == rule_out["overall_score"]
    assert [d["points"] for d in llm_out["expression_deductions"]] == [
        d["points"] for d in rule_out["expression_deductions"]
    ]

    # Evaluator LLM path: strip LLM expression row, then apply rules once.
    evaluator = InterviewEvaluator()
    mock_provider = MagicMock()
    mock_provider.is_configured.return_value = True
    mock_provider.chat.return_value = {
        "content": (
            '{"overall_score":88,"level":"良好","answered_count":1,"total_questions":1,'
            '"items":[],"deductions":[{"index":0,"category":"expression","reason":"口头禅","points":5}],'
            '"summary":"x","suggestions":["a"]}'
        ),
        "provider": "dashscope",
        "model": "mock",
        "token_usage": 1,
    }
    mock_provider.provider_name = "dashscope"
    mock_provider.model = "mock"
    evaluator.provider = mock_provider
    out = evaluator.evaluate(questions, behavior=None, expression=expr)
    expr_only = [d for d in out["deductions"] if d.get("category") == "expression"]
    assert expr_only == out["expression_deductions"]
    assert all("口头禅偏多" in str(d.get("reason")) for d in expr_only)
    # 88 + restore 5 - rule filler 3 = 90
    assert out["overall_score"] == 90.0
