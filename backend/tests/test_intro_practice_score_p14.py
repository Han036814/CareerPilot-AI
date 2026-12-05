"""P1.4 / Phase C: structured bonuses + camera gesture credits."""

from __future__ import annotations

from app.schemas.intro_practice_score import SCORING_RULES_VERSION
from app.services.intro_practice_scoring import EvidenceRegistry, score_camera, score_fluency


def test_rules_version_is_1_4():
    assert SCORING_RULES_VERSION == "1.4"


def test_camera_gesture_bonus_when_hands_in_frame():
    dim = score_camera(
        {
            "coverage": {
                "frames_total": 100,
                "valid_face_frames": 80,
                "coverage_ratio": 0.8,
                "hands": {"available": True, "in_frame": True, "visible_ratio": 0.4},
            },
            "events": [
                {
                    "type": "appropriate_gesture",
                    "start_ms": 0,
                    "end_ms": 20000,
                    "duration_ms": 20000,
                    "count": 3,
                    "suggestion": "ok",
                }
            ],
        },
        registry=EvidenceRegistry(),
        duration_ms=60_000,
    )
    assert dim.assessable is True
    assert any(b.code == "camera_appropriate_gesture" for b in dim.bonuses)
    assert dim.score > 11


def test_camera_no_missing_gesture_deduction_when_hands_out():
    dim = score_camera(
        {
            "coverage": {
                "frames_total": 100,
                "valid_face_frames": 80,
                "coverage_ratio": 0.8,
                "hands": {
                    "available": True,
                    "in_frame": False,
                    "visible_ratio": 0.02,
                    "reason": "hands_not_reliably_in_frame",
                },
            },
            "events": [],
        },
        registry=EvidenceRegistry(),
        duration_ms=60_000,
    )
    assert dim.assessable is True
    assert not any("gesture" in d.code for d in dim.deductions)


def test_fluency_written_and_colloquial_ledger():
    text = (
        "大家好其实我这边负责过项目，比如说用 Python 做过接口，"
        "简单讲就是把匹配做稳了，综上所述我希望加入贵司。"
    )
    dim = score_fluency(
        {
            "speech_rate_cpm": 150,
            "pause": {"available": False},
            "fillers": {"per_minute": 0.5, "ranking": []},
            "audio_duration_ms": 60_000,
            "duration_ms": 60_000,
            "effective_char_count": 80,
        },
        registry=EvidenceRegistry(),
        audio_duration_ms=60_000,
        transcript=text,
    )
    assert dim.assessable is True
    codes_d = {d.code for d in dim.deductions}
    codes_b = {b.code for b in dim.bonuses}
    assert "fluency_written_style" in codes_d
    assert "fluency_colloquial" in codes_b
