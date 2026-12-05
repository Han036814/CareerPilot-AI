"""Per-question interview behavior metrics: normalize, merge, aggregate.

Pure helpers — no I/O. Do not invent detection numbers when status is not ok.
Phase 3.2: optional nested `facial` blendshape stats (no scoring).
"""

from __future__ import annotations

import json
from typing import Any

BEHAVIOR_VERSION = 1
STATUS_OK = "ok"
STATUS_CAMERA_OFF = "camera_off"
STATUS_UNAVAILABLE = "unavailable"
VALID_STATUSES = frozenset({STATUS_OK, STATUS_CAMERA_OFF, STATUS_UNAVAILABLE})

METRIC_KEYS = (
    "frames",
    "look_down_ratio",
    "head_shake_count",
    "hand_ratio",
    "gesture_change_count",
)

FACIAL_BLENDSHAPE_KEYS = (
    "mouthSmileLeft",
    "mouthSmileRight",
    "browInnerUp",
    "browDownLeft",
    "browDownRight",
    "jawOpen",
)

FACIAL_STAT_KEYS = (
    "sample_count",
    "sample_ratio",
    "smile_mean",
    "smile_range",
    "brow_activity_mean",
    "brow_activity_range",
    "mouth_activity_mean",
    "mouth_activity_range",
)


def smile_intensity(mouth_smile_left: float, mouth_smile_right: float) -> float:
    return (float(mouth_smile_left) + float(mouth_smile_right)) / 2.0


def brow_activity(brow_inner_up: float, brow_down_left: float, brow_down_right: float) -> float:
    """Fixed口径: mean of browInnerUp, browDownLeft, browDownRight."""
    return (float(brow_inner_up) + float(brow_down_left) + float(brow_down_right)) / 3.0


def mouth_activity(jaw_open: float) -> float:
    return float(jaw_open)


def parse_behavior_json(raw: str | None) -> dict[str, Any] | None:
    if not raw or not str(raw).strip():
        return None
    try:
        data = json.loads(raw)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(data, dict):
        return None
    return normalize_behavior_metric(data)


def _as_optional_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_optional_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def has_valid_metrics(data: dict[str, Any] | None) -> bool:
    """True only when there is real posture/gesture detection (frames > 0)."""
    if not isinstance(data, dict):
        return False
    status = str(data.get("status") or "").strip().lower()
    frames = _as_optional_int(data.get("frames"))
    if status == STATUS_OK:
        return frames is not None and frames > 0
    if status in (STATUS_CAMERA_OFF, STATUS_UNAVAILABLE):
        return False
    return frames is not None and frames > 0


def has_valid_facial(facial: Any) -> bool:
    if not isinstance(facial, dict):
        return False
    if facial.get("available") is not True:
        return False
    sample = _as_optional_int(facial.get("sample_count"))
    return sample is not None and sample > 0


def unavailable_facial() -> dict[str, Any]:
    return {
        "available": False,
        "sample_count": None,
        "sample_ratio": None,
        "smile_mean": None,
        "smile_range": None,
        "brow_activity_mean": None,
        "brow_activity_range": None,
        "mouth_activity_mean": None,
        "mouth_activity_range": None,
        "blendshape_keys": list(FACIAL_BLENDSHAPE_KEYS),
    }


def normalize_facial_metric(raw: Any) -> dict[str, Any] | None:
    """Normalize facial block; return None if absent. Never fake zeros as available."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        return unavailable_facial()

    available = bool(raw.get("available"))
    sample = _as_optional_int(raw.get("sample_count"))
    if not available or sample is None or sample <= 0:
        return unavailable_facial()

    out: dict[str, Any] = {
        "available": True,
        "sample_count": sample,
        "sample_ratio": _as_optional_float(raw.get("sample_ratio")),
        "smile_mean": _as_optional_float(raw.get("smile_mean")),
        "smile_range": _as_optional_float(raw.get("smile_range")),
        "brow_activity_mean": _as_optional_float(raw.get("brow_activity_mean")),
        "brow_activity_range": _as_optional_float(raw.get("brow_activity_range")),
        "mouth_activity_mean": _as_optional_float(raw.get("mouth_activity_mean")),
        "mouth_activity_range": _as_optional_float(raw.get("mouth_activity_range")),
        "blendshape_keys": list(FACIAL_BLENDSHAPE_KEYS),
    }
    # If core means missing, treat as unavailable (do not invent 0).
    if (
        out["smile_mean"] is None
        or out["brow_activity_mean"] is None
        or out["mouth_activity_mean"] is None
    ):
        return unavailable_facial()

    for key in (
        "sample_ratio",
        "smile_mean",
        "smile_range",
        "brow_activity_mean",
        "brow_activity_range",
        "mouth_activity_mean",
        "mouth_activity_range",
    ):
        val = out[key]
        if val is not None:
            out[key] = round(float(val), 3)
    if out["sample_ratio"] is not None:
        out["sample_ratio"] = max(0.0, min(1.0, float(out["sample_ratio"])))
    return out


def normalize_behavior_metric(
    raw: Any,
    *,
    index: int | None = None,
    question_id: int | None = None,
) -> dict[str, Any]:
    """Normalize client/DB payload into the Phase 3.0/3.2 contract."""
    data = raw if isinstance(raw, dict) else {}
    if hasattr(raw, "model_dump"):
        try:
            data = raw.model_dump()
        except Exception:  # noqa: BLE001
            data = {}

    status_raw = str(data.get("status") or "").strip().lower()
    camera_on = bool(data.get("camera_on"))
    frames = _as_optional_int(data.get("frames"))
    look = _as_optional_float(data.get("look_down_ratio"))
    shake = _as_optional_int(data.get("head_shake_count"))
    hand = _as_optional_float(data.get("hand_ratio"))
    gesture = _as_optional_int(data.get("gesture_change_count"))

    if status_raw in VALID_STATUSES:
        status = status_raw
    elif frames is not None and frames > 0:
        status = STATUS_OK
        camera_on = True
    elif camera_on:
        status = STATUS_UNAVAILABLE
    else:
        status = STATUS_CAMERA_OFF

    if status != STATUS_OK:
        frames = None
        look = None
        shake = None
        hand = None
        gesture = None
        if status == STATUS_CAMERA_OFF:
            camera_on = False
    else:
        frames = max(0, frames or 0)
        look = max(0.0, min(1.0, look if look is not None else 0.0))
        shake = max(0, shake if shake is not None else 0)
        hand = max(0.0, min(1.0, hand if hand is not None else 0.0))
        gesture = max(0, gesture if gesture is not None else 0)
        camera_on = True
        if frames <= 0:
            status = STATUS_UNAVAILABLE
            frames = look = shake = hand = gesture = None

    out: dict[str, Any] = {
        "version": BEHAVIOR_VERSION,
        "status": status,
        "camera_on": camera_on,
        "frames": frames,
        "look_down_ratio": look,
        "head_shake_count": shake,
        "hand_ratio": hand,
        "gesture_change_count": gesture,
    }
    idx = _as_optional_int(data.get("index") if index is None else index)
    qid = _as_optional_int(data.get("question_id") if question_id is None else question_id)
    if idx is not None:
        out["index"] = idx
    if qid is not None:
        out["question_id"] = qid

    # Preserve optional facial (must not be dropped by whitelist rebuild).
    if "facial" in data:
        facial = normalize_facial_metric(data.get("facial"))
        if facial is not None:
            out["facial"] = facial

    return out


def should_persist_behavior(existing_raw: str | None, incoming: Any) -> bool:
    """Empty snapshots must not overwrite prior valid posture or facial data."""
    incoming_norm = normalize_behavior_metric(incoming)
    existing = parse_behavior_json(existing_raw)
    inc_posture = has_valid_metrics(incoming_norm)
    inc_facial = has_valid_facial(incoming_norm.get("facial"))
    if inc_posture or inc_facial:
        return True
    if existing and (has_valid_metrics(existing) or has_valid_facial(existing.get("facial"))):
        return False
    return True


def merge_behavior_json(existing_raw: str | None, incoming: Any) -> str | None:
    """Merge incoming into stored JSON; preserve valid facial/posture against empty writes."""
    if not should_persist_behavior(existing_raw, incoming):
        return None
    norm = normalize_behavior_metric(incoming)
    existing = parse_behavior_json(existing_raw)
    if existing:
        if not has_valid_metrics(norm) and has_valid_metrics(existing):
            for key in ("status", "camera_on", *METRIC_KEYS):
                norm[key] = existing.get(key)
        if not has_valid_facial(norm.get("facial")) and has_valid_facial(existing.get("facial")):
            norm["facial"] = existing["facial"]
        elif "facial" not in norm and existing.get("facial") is not None:
            # Keep prior unavailable facial marker when incoming omitted facial.
            norm["facial"] = existing["facial"]
    return json.dumps(norm, ensure_ascii=False)


def _mean_of(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 3)


def build_facial_summary(questions: list[dict[str, Any]]) -> dict[str, Any]:
    """Session-level facial summary from questions with available facial samples only."""
    smiles: list[float] = []
    smile_ranges: list[float] = []
    brows: list[float] = []
    brow_ranges: list[float] = []
    mouths: list[float] = []
    mouth_ranges: list[float] = []
    sample_total = 0
    ratios: list[float] = []
    question_count = 0

    for q in questions:
        facial = q.get("facial") if isinstance(q, dict) else None
        if not has_valid_facial(facial):
            continue
        assert isinstance(facial, dict)
        question_count += 1
        sample_total += int(facial["sample_count"] or 0)
        if facial.get("smile_mean") is not None:
            smiles.append(float(facial["smile_mean"]))
        if facial.get("smile_range") is not None:
            smile_ranges.append(float(facial["smile_range"]))
        if facial.get("brow_activity_mean") is not None:
            brows.append(float(facial["brow_activity_mean"]))
        if facial.get("brow_activity_range") is not None:
            brow_ranges.append(float(facial["brow_activity_range"]))
        if facial.get("mouth_activity_mean") is not None:
            mouths.append(float(facial["mouth_activity_mean"]))
        if facial.get("mouth_activity_range") is not None:
            mouth_ranges.append(float(facial["mouth_activity_range"]))
        if facial.get("sample_ratio") is not None:
            ratios.append(float(facial["sample_ratio"]))

    if question_count == 0:
        return {
            "available": False,
            "question_count": 0,
            "sample_count_total": None,
            "sample_ratio_mean": None,
            "smile_mean": None,
            "smile_range_mean": None,
            "brow_activity_mean": None,
            "brow_activity_range_mean": None,
            "mouth_activity_mean": None,
            "mouth_activity_range_mean": None,
        }

    return {
        "available": True,
        "question_count": question_count,
        "sample_count_total": sample_total,
        "sample_ratio_mean": _mean_of(ratios),
        "smile_mean": _mean_of(smiles),
        "smile_range_mean": _mean_of(smile_ranges),
        "brow_activity_mean": _mean_of(brows),
        "brow_activity_range_mean": _mean_of(brow_ranges),
        "mouth_activity_mean": _mean_of(mouths),
        "mouth_activity_range_mean": _mean_of(mouth_ranges),
    }


def aggregate_behavior_reports(
    question_metrics: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Aggregate per-question behavior into evaluation.behavior (no double-count)."""
    if not question_metrics:
        return None

    questions: list[dict[str, Any]] = []
    any_camera = False
    any_valid = False
    for raw in question_metrics:
        if not isinstance(raw, dict):
            continue
        norm = normalize_behavior_metric(raw)
        if norm.get("camera_on") or norm.get("status") == STATUS_OK:
            any_camera = True
        if has_valid_metrics(norm):
            any_valid = True
        questions.append(norm)

    if not questions:
        return None

    camera_on = any_camera or any_valid
    if all(q.get("status") == STATUS_CAMERA_OFF for q in questions) and not any_valid:
        camera_on = False

    facial_summary = build_facial_summary(questions)

    return {
        "camera_on": camera_on,
        "has_behavior_metrics": any_valid,
        "has_facial_metrics": bool(facial_summary.get("available")),
        "facial_summary": facial_summary,
        "questions": questions,
    }


def question_metric_for_rules(q: dict[str, Any]) -> dict[str, Any] | None:
    """Projection used by scoring rules; facial is intentionally excluded."""
    norm = normalize_behavior_metric(q)
    if not has_valid_metrics(norm):
        return None
    return {
        "index": norm.get("index") or 0,
        "status": STATUS_OK,
        "camera_on": True,
        "look_down_ratio": float(norm["look_down_ratio"]),
        "head_shake_count": int(norm["head_shake_count"]),
        "hand_ratio": float(norm["hand_ratio"]),
        "gesture_change_count": int(norm["gesture_change_count"]),
        "frames": int(norm["frames"]),
    }
