"""Interview expression metrics: speech rate, pauses, filler words.

Pure functions — no I/O, no API keys. Missing timestamps must not be fabricated.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

PAUSE_THRESHOLD_MS = 500
SPEECH_RATE_LOW = 120.0
SPEECH_RATE_HIGH = 180.0

# Longest-first matching avoids overlapping/substring double counts.
FILLER_LEXICON: tuple[str, ...] = tuple(
    sorted(
        (
            "怎么说",
            "然后",
            "就是",
            "那个",
            "这个",
            "其实",
            "对吧",
            "那么",
            "嗯",
            "啊",
            "呃",
            "额",
        ),
        key=len,
        reverse=True,
    )
)

_FILLER_RE = re.compile("|".join(re.escape(w) for w in FILLER_LEXICON))


def count_effective_chars(text: str) -> int:
    """Count characters after removing whitespace and punctuation."""
    n = 0
    for ch in text or "":
        if ch.isspace():
            continue
        cat = unicodedata.category(ch)
        if cat.startswith("P") or cat.startswith("Z") or cat.startswith("S"):
            continue
        n += 1
    return n


def speech_rate_cpm(effective_chars: int, duration_ms: int | None) -> float | None:
    if duration_ms is None or duration_ms <= 0:
        return None
    minutes = duration_ms / 60000.0
    if minutes <= 0:
        return None
    return round(effective_chars / minutes, 1)


def speech_rate_label(cpm: float | None) -> str | None:
    if cpm is None:
        return None
    if cpm < SPEECH_RATE_LOW:
        return "偏慢"
    if cpm > SPEECH_RATE_HIGH:
        return "偏快"
    return "适中"


def count_fillers(text: str) -> dict[str, int]:
    """Non-overlapping longest-first filler counts on raw text (spaces kept for phrase match)."""
    counts: dict[str, int] = {}
    if not text:
        return counts
    # Remove whitespace so "然 后" still unlikely; phrases match contiguous chars.
    compact = re.sub(r"\s+", "", text)
    for m in _FILLER_RE.finditer(compact):
        w = m.group(0)
        counts[w] = counts.get(w, 0) + 1
    return counts


def fillers_ranking(counts: dict[str, int]) -> list[dict[str, Any]]:
    items = [{"word": k, "count": int(v)} for k, v in counts.items() if v > 0]
    items.sort(key=lambda x: (-x["count"], x["word"]))
    return items


def analyze_pauses_from_words(
    words: list[dict[str, Any]],
    *,
    threshold_ms: int = PAUSE_THRESHOLD_MS,
) -> dict[str, Any]:
    """Pause = gap between consecutive word end→begin >= threshold."""
    timed: list[tuple[int, int]] = []
    for w in words or []:
        if not isinstance(w, dict):
            continue
        try:
            b = int(w.get("begin_time"))
            e = int(w.get("end_time"))
        except (TypeError, ValueError):
            continue
        if e < b:
            continue
        timed.append((b, e))
    timed.sort(key=lambda x: x[0])
    if len(timed) < 2:
        return {
            "available": False,
            "source": "unavailable",
            "count": 0,
            "avg_ms": None,
            "max_ms": None,
            "threshold_ms": threshold_ms,
            "gaps_ms": [],
        }

    gaps: list[int] = []
    for i in range(len(timed) - 1):
        gap = timed[i + 1][0] - timed[i][1]
        if gap >= threshold_ms:
            gaps.append(gap)

    if not gaps:
        return {
            "available": True,
            "source": "word_timestamps",
            "count": 0,
            "avg_ms": 0,
            "max_ms": 0,
            "threshold_ms": threshold_ms,
            "gaps_ms": [],
        }

    return {
        "available": True,
        "source": "word_timestamps",
        "count": len(gaps),
        "avg_ms": int(round(sum(gaps) / len(gaps))),
        "max_ms": int(max(gaps)),
        "threshold_ms": threshold_ms,
        "gaps_ms": gaps,
    }


def analyze_pauses_from_sentences(
    sentences: list[dict[str, Any]],
    *,
    threshold_ms: int = PAUSE_THRESHOLD_MS,
) -> dict[str, Any]:
    """Fallback: gaps between consecutive sentence end→begin."""
    timed: list[tuple[int, int]] = []
    for s in sentences or []:
        if not isinstance(s, dict):
            continue
        try:
            b = int(s.get("begin_time"))
            e = int(s.get("end_time"))
        except (TypeError, ValueError):
            continue
        if e < b:
            continue
        timed.append((b, e))
    timed.sort(key=lambda x: x[0])
    if len(timed) < 2:
        return {
            "available": False,
            "source": "unavailable",
            "count": 0,
            "avg_ms": None,
            "max_ms": None,
            "threshold_ms": threshold_ms,
            "gaps_ms": [],
        }

    gaps: list[int] = []
    for i in range(len(timed) - 1):
        gap = timed[i + 1][0] - timed[i][1]
        if gap >= threshold_ms:
            gaps.append(gap)

    return {
        "available": True,
        "source": "sentence_timestamps",
        "count": len(gaps),
        "avg_ms": int(round(sum(gaps) / len(gaps))) if gaps else 0,
        "max_ms": int(max(gaps)) if gaps else 0,
        "threshold_ms": threshold_ms,
        "gaps_ms": gaps,
    }


def _build_suggestions(
    *,
    rate: float | None,
    pause: dict[str, Any],
    filler_total: int,
    filler_per_min: float | None,
) -> list[str]:
    tips: list[str] = []
    label = speech_rate_label(rate)
    if label == "偏慢":
        tips.append("语速偏慢，可适当加快节奏，减少无信息量的拉长表述。")
    elif label == "偏快":
        tips.append("语速偏快，建议在关键结论处放慢，方便面试官跟上。")
    elif label == "适中":
        tips.append("语速处于较自然区间（约 120–180 字/分），可保持。")

    if pause.get("available"):
        count = int(pause.get("count") or 0)
        max_ms = pause.get("max_ms")
        if count >= 6:
            tips.append("停顿较频繁，可先在脑中组织要点再连贯表达。")
        elif count == 0:
            tips.append("停顿较少，注意在句间留出适度换气，避免一口气说完。")
        if isinstance(max_ms, int) and max_ms >= 2000:
            tips.append(f"存在约 {max_ms / 1000:.1f}s 的较长停顿，可提前准备过渡句。")

    if filler_total >= 5 or (filler_per_min is not None and filler_per_min >= 4):
        tips.append("口头禅偏多，练习时有意识替换为停顿或具体内容词。")
    elif filler_total == 0:
        tips.append("口头禅控制较好。")

    # Deduplicate while preserving order
    seen: set[str] = set()
    out: list[str] = []
    for t in tips:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out[:5]


def analyze_expression(
    *,
    text: str,
    duration_ms: int | None,
    sentences: list[dict[str, Any]] | None = None,
    words: list[dict[str, Any]] | None = None,
    source: str = "asr",
) -> dict[str, Any]:
    """Build per-question expression_json payload."""
    effective = count_effective_chars(text)
    rate = speech_rate_cpm(effective, duration_ms) if source == "asr" else None
    # Keyboard / text-only: never invent duration-based rate
    if source != "asr":
        rate = None

    pause: dict[str, Any]
    if source != "asr":
        pause = {
            "available": False,
            "source": "unavailable",
            "count": 0,
            "avg_ms": None,
            "max_ms": None,
            "threshold_ms": PAUSE_THRESHOLD_MS,
            "gaps_ms": [],
        }
    else:
        word_pause = analyze_pauses_from_words(words or [])
        if word_pause.get("available"):
            pause = word_pause
        else:
            sent_pause = analyze_pauses_from_sentences(sentences or [])
            pause = sent_pause

    counts = count_fillers(text)
    total_fillers = sum(counts.values())
    per_min: float | None = None
    if duration_ms and duration_ms > 0:
        per_min = round(total_fillers / (duration_ms / 60000.0), 2)

    ranking = fillers_ranking(counts)
    suggestions = _build_suggestions(
        rate=rate,
        pause=pause,
        filler_total=total_fillers,
        filler_per_min=per_min,
    )

    return {
        "source": source,
        "duration_ms": duration_ms if source == "asr" else None,
        "effective_char_count": effective,
        "speech_rate_cpm": rate,
        "speech_rate_label": speech_rate_label(rate),
        "pause": {
            "available": bool(pause.get("available")),
            "source": pause.get("source") or "unavailable",
            "count": int(pause.get("count") or 0),
            "avg_ms": pause.get("avg_ms"),
            "max_ms": pause.get("max_ms"),
            "threshold_ms": int(pause.get("threshold_ms") or PAUSE_THRESHOLD_MS),
        },
        "fillers": {
            "total": total_fillers,
            "per_minute": per_min,
            "counts": counts,
            "ranking": ranking,
        },
        "suggestions": suggestions,
    }


def wav_duration_ms(path) -> int | None:
    """Read PCM WAV duration; return None on failure."""
    import wave
    from pathlib import Path

    p = Path(path)
    try:
        with wave.open(str(p), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate <= 0:
                return None
            return int(round(frames * 1000.0 / rate))
    except Exception:  # noqa: BLE001
        return None


def aggregate_expression_reports(
    question_metrics: list[dict[str, Any]],
) -> dict[str, Any]:
    """Aggregate per-question expression dicts for evaluation.expression summary."""
    asr_items = [m for m in question_metrics if isinstance(m, dict) and m.get("source") == "asr"]
    rates = [float(m["speech_rate_cpm"]) for m in asr_items if m.get("speech_rate_cpm") is not None]
    pause_counts = [
        int((m.get("pause") or {}).get("count") or 0)
        for m in asr_items
        if (m.get("pause") or {}).get("available")
    ]
    pause_avgs = [
        int((m.get("pause") or {}).get("avg_ms"))
        for m in asr_items
        if (m.get("pause") or {}).get("available") and (m.get("pause") or {}).get("avg_ms") is not None
    ]
    pause_maxes = [
        int((m.get("pause") or {}).get("max_ms"))
        for m in asr_items
        if (m.get("pause") or {}).get("available") and (m.get("pause") or {}).get("max_ms") is not None
    ]

    filler_total = 0
    duration_sum = 0
    merged_counts: dict[str, int] = {}
    for m in question_metrics:
        if not isinstance(m, dict):
            continue
        f = m.get("fillers") or {}
        filler_total += int(f.get("total") or 0)
        for w, c in (f.get("counts") or {}).items():
            merged_counts[str(w)] = merged_counts.get(str(w), 0) + int(c)
        if m.get("duration_ms"):
            duration_sum += int(m["duration_ms"])

    filler_per_min = None
    if duration_sum > 0:
        filler_per_min = round(filler_total / (duration_sum / 60000.0), 2)

    avg_rate = round(sum(rates) / len(rates), 1) if rates else None
    suggestions: list[str] = []
    for m in question_metrics:
        if isinstance(m, dict):
            for s in m.get("suggestions") or []:
                if s and s not in suggestions:
                    suggestions.append(str(s))
    suggestions = suggestions[:6]

    return {
        "has_voice_metrics": bool(asr_items),
        "voice_question_count": len(asr_items),
        "avg_speech_rate_cpm": avg_rate,
        "speech_rate_label": speech_rate_label(avg_rate),
        "pause_count_total": sum(pause_counts) if pause_counts else 0,
        "pause_avg_ms": int(round(sum(pause_avgs) / len(pause_avgs))) if pause_avgs else None,
        "pause_max_ms": max(pause_maxes) if pause_maxes else None,
        "filler_total": filler_total,
        "filler_per_minute": filler_per_min,
        "filler_ranking": fillers_ranking(merged_counts),
        "suggestions": suggestions,
        "questions": question_metrics,
    }


def parse_expression_json(raw: str | None) -> dict[str, Any] | None:
    import json

    if not raw or not str(raw).strip():
        return None
    try:
        data = json.loads(raw)
    except Exception:  # noqa: BLE001
        return None
    return data if isinstance(data, dict) else None
