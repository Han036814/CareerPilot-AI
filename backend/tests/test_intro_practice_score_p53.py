"""P5.3 scoring reliability: validity gate, absence evidence, camera/time, rules 1.1."""

from __future__ import annotations

from app.schemas.intro_practice_score import SCORING_RULES_VERSION
from app.services.intro_practice_scoring import (
    EvidenceRegistry,
    IntroPracticeScorer,
    _parse_llm_deduction_list,
    evaluate_attempt_validity,
    evidence_in_transcript,
    is_trend_eligible,
    score_camera,
    score_content_dimension,
)


def _empty_llm() -> dict:
    return {
        "content_deductions": [],
        "structure_deductions": [],
        "naturalness_deductions": [],
        "_provider": "test",
        "_model": "mock",
    }


def _good_expression(duration_ms: int = 90_000) -> dict:
    return {
        "speech_rate_cpm": 150,
        "pause": {"available": True, "count": 1, "max_ms": 600, "threshold_ms": 500},
        "fillers": {"per_minute": 1.0, "ranking": []},
        "duration_ms": duration_ms,
        "audio_duration_ms": duration_ms,
        "effective_char_count": max(80, duration_ms // 400),
        "duration_kind": "audio",
    }


def _good_behavior(*, faces: int = 80, ratio: float = 0.8, frames: int = 100, events=None) -> dict:
    return {
        "coverage": {
            "frames_total": frames,
            "valid_face_frames": faces,
            "coverage_ratio": ratio,
        },
        "events": events if events is not None else [],
    }


def test_rules_version_is_at_least_1_2():
    # P5.3.2 bumped rules to 1.2; keep this file compatible.
    assert SCORING_RULES_VERSION >= "1.4"


def test_validity_digits_invalid():
    for text in ("123456", "1234567890", "12-34-56", "!!!###"):
        v = evaluate_attempt_validity(transcript=text, duration_ms=20_000, target_duration_ms=180_000)
        assert v.status == "invalid", text


def test_validity_short_real_intro_not_invalid():
    v = evaluate_attempt_validity(
        transcript="大家好，我叫张三。",
        duration_ms=25_000,
        target_duration_ms=180_000,
    )
    assert v.status == "valid"


def test_validity_tech_words_count():
    v = evaluate_attempt_validity(
        transcript="大家好，我叫张三，我使用Python和FastAPI开发AI应用。",
        duration_ms=40_000,
        target_duration_ms=90_000,
    )
    assert v.status == "valid"
    assert v.checks["latin_word_count"] >= 2


def test_validity_empty_invalid():
    v = evaluate_attempt_validity(transcript="", duration_ms=30_000)
    assert v.status == "invalid"


def test_scorer_digits_no_normal_high_score():
    scorer = IntroPracticeScorer()
    for text in ("123456", "1234567890"):
        score = scorer.score(
            transcript=text,
            expression=_good_expression(19_800),
            asr={"text": text},
            behavior_bundle=_good_behavior(),
            resume_info={"available": False},
            job_info={"available": False},
            duration_ms=19_800,
            target_duration_ms=180_000,
            llm_semantic=_empty_llm(),
        )
        assert score.score_mode == "invalid"
        assert score.overall_score == 0
        assert score.meta["validity"]["status"] == "invalid"
        assert score.coverage.assessable_dimensions == 0
        assert score.rules_version == SCORING_RULES_VERSION


def test_scorer_short_real_intro_enters_scoring():
    scorer = IntroPracticeScorer()
    text = "大家好，我叫张三。"
    score = scorer.score(
        transcript=text,
        expression=_good_expression(25_000),
        asr=None,
        behavior_bundle=_good_behavior(),
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=25_000,
        target_duration_ms=90_000,
        llm_semantic=_empty_llm(),
    )
    assert score.score_mode != "invalid"
    assert score.meta["validity"]["status"] == "valid"
    # Content should be low due to absences, not a fake high score.
    assert score.dimensions["content"].score <= 12
    assert any(d.evidence_kind == "absence" for d in score.dimensions["content"].deductions)


def test_scorer_tech_intro_scores_normally():
    scorer = IntroPracticeScorer()
    text = "大家好，我叫张三，我使用Python和FastAPI开发AI应用。"
    score = scorer.score(
        transcript=text,
        expression=_good_expression(45_000),
        asr=None,
        behavior_bundle=_good_behavior(),
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=45_000,
        target_duration_ms=90_000,
        llm_semantic=_empty_llm(),
    )
    assert score.score_mode in {"full", "pro_rata", "insufficient"}
    assert score.meta["validity"]["status"] == "valid"
    assert score.dimensions["content"].assessable is True
    assert score.overall_score < 95  # still missing project/outcome etc.


def test_absence_llm_evidence_accepted_without_substring():
    reg = EvidenceRegistry()
    transcript = "大家好我叫张三"
    raw = [
        {
            "code": "content_skills",
            "title": "缺少技能",
            "points": 4,
            "evidence_kind": "absence",
            "checked_for": "技能/技术栈",
            "evidence": "转写未提及任何技能或技术栈",
            "suggestion": "补充技能",
        }
    ]
    out = _parse_llm_deduction_list(
        raw,
        dim="content",
        registry=reg,
        allowed_codes={"content_skills"},
        transcript=transcript,
        asr_timestamps=set(),
    )
    assert len(out) == 1
    assert out[0].evidence_kind == "absence"
    assert "transcript_fp=" in out[0].evidence


def test_presence_evidence_still_requires_substring():
    reg = EvidenceRegistry()
    transcript = "大家好我叫张三"
    raw = [
        {
            "code": "content_background",
            "title": "背景弱",
            "points": 2,
            "evidence_kind": "presence",
            "evidence": "这段话并不存在于原文",
        }
    ]
    out = _parse_llm_deduction_list(
        raw,
        dim="content",
        registry=reg,
        allowed_codes={"content_background"},
        transcript=transcript,
        asr_timestamps=set(),
    )
    assert out == []
    assert any(r["reason"] == "evidence_not_in_transcript" for r in reg.rejections)
    assert evidence_in_transcript("大家好", transcript) is True


def test_camera_insufficient_monitor_unassessable():
    dim = score_camera(
        {
            "coverage": {"frames_total": 20, "valid_face_frames": 12, "coverage_ratio": 0.6},
            "events": [],
        },
        registry=EvidenceRegistry(),
        duration_ms=60_000,
    )
    assert dim.assessable is False
    assert dim.unavailable_reason in {"insufficient_face_coverage", "insufficient_monitor_span"}


def test_camera_good_monitor_no_events_not_auto_perfect():
    dim = score_camera(
        _good_behavior(faces=45, ratio=0.6, frames=80, events=[]),
        registry=EvidenceRegistry(),
        duration_ms=90_000,
    )
    assert dim.assessable is True
    assert dim.score < 15
    assert dim.scoring_basis


def test_camera_excellent_no_events_can_be_full():
    dim = score_camera(
        _good_behavior(faces=80, ratio=0.85, frames=100, events=[]),
        registry=EvidenceRegistry(),
        duration_ms=90_000,
    )
    assert dim.assessable is True
    assert dim.score == 15


def test_extreme_short_invalid_no_percentage():
    scorer = IntroPracticeScorer()
    score = scorer.score(
        transcript="123456",
        expression=_good_expression(19_800),
        asr=None,
        behavior_bundle=_good_behavior(),
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=19_800,
        target_duration_ms=180_000,
        llm_semantic=_empty_llm(),
    )
    assert score.score_mode == "invalid"
    assert not is_trend_eligible(score)


def test_valid_short_intro_gets_time_penalty_but_valid_score():
    scorer = IntroPracticeScorer()
    text = "大家好，我叫张三，我熟悉 Python 与 FastAPI，做过校园招聘助手项目并提升了匹配效率。"
    score = scorer.score(
        transcript=text,
        expression=_good_expression(40_000),
        asr=None,
        behavior_bundle=_good_behavior(),
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=40_000,
        target_duration_ms=90_000,
        llm_semantic=_empty_llm(),
    )
    assert score.score_mode != "invalid"
    assert score.dimensions["time"].assessable is True
    assert score.dimensions["time"].score < 10
    assert score.overall_score > 0


def test_complete_intro_mid_high_not_forced_100():
    scorer = IntroPracticeScorer()
    text = (
        "大家好，我叫李华，本科毕业于计算机专业。"
        "我熟悉 Python、FastAPI 与 Vue，负责过智能招聘助手项目，"
        "主导接口设计与模型接入，将简历匹配准确率提升了百分之十二。"
        "希望应聘贵司后端开发岗位，谢谢。"
    )
    score = scorer.score(
        transcript=text,
        expression=_good_expression(90_000),
        asr=None,
        behavior_bundle=_good_behavior(faces=80, ratio=0.85),
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=90_000,
        target_duration_ms=90_000,
        llm_semantic=_empty_llm(),
    )
    assert score.rules_version == SCORING_RULES_VERSION
    assert score.score_mode in {"full", "pro_rata"}
    assert 55 <= score.overall_score <= 100
    # Naturalness should not auto-hit 20 without excellence evidence.
    if score.dimensions["naturalness"].assessable:
        assert score.dimensions["naturalness"].score <= 18


def test_content_rule_absence_without_llm():
    reg = EvidenceRegistry()
    dim = score_content_dimension("大家好我叫张三", [], registry=reg)
    assert dim.assessable is True
    assert dim.score < 20
    kinds = {d.evidence_kind for d in dim.deductions}
    assert "absence" in kinds


def test_old_and_new_rules_not_mixed_via_trend_flag():
    scorer = IntroPracticeScorer()
    score = scorer.score(
        transcript="大家好，我叫张三，我使用Python开发后端。",
        expression=_good_expression(),
        asr=None,
        behavior_bundle=_good_behavior(),
        resume_info={"available": False},
        job_info={"available": False},
        duration_ms=60_000,
        llm_semantic=_empty_llm(),
    )
    assert score.rules_version == SCORING_RULES_VERSION
    assert is_trend_eligible(score) is True
    # Simulate legacy 1.0 payload eligibility
    score.rules_version = "1.0"
    assert is_trend_eligible(score) is False
