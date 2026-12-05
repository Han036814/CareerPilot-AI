"""Intro-practice P5/P5.3 scoring: validity gate + rubric dims + absence evidence."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any

from fastapi import HTTPException, status

from app.ai.intro_practice_reporter import TIMESTAMP_TOLERANCE_MS, timestamp_allowed
from app.ai.json_utils import extract_json_object
from app.ai.provider import LLMCallError, LLMNotConfiguredError, get_llm_provider
from app.schemas.intro_practice_score import (
    DEFAULT_TARGET_DURATION_MS,
    DIM_KEYS,
    DIM_MAX,
    SCORING_RULES_VERSION,
    IntroPracticeScore,
    IntroScoreBonus,
    IntroScoreCoverage,
    IntroScoreDeduction,
    IntroScoreDimension,
)
from app.services.expression_analysis_service import count_effective_chars

logger = logging.getLogger(__name__)

_WS_RE = re.compile(r"\s+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_+.#-]{1,}")
_DIGIT_RE = re.compile(r"\d")
_PUNCT_ONLY_RE = re.compile(r"^[\W_]+$", re.UNICODE)

# Naturalness must not re-score fluency topics (code + evidence heuristics).
FLUENCY_TOPIC_CODES = frozenset(
    {
        "fluency_speech_rate",
        "fluency_pause_count",
        "fluency_pause_max",
        "fluency_fillers",
        "natural_speech_rate",
        "natural_pause",
        "natural_filler",
        "natural_fluency",
    }
)
FLUENCY_TOPIC_PATTERNS = (
    "语速",
    "停顿",
    "口头禅",
    "speech_rate",
    "pause.count",
    "pause.max",
    "fillers.per_minute",
    "filler",
    "流畅度",
    "说话太快",
    "说话太慢",
    "嗯啊呃",
)

# Fluency thresholds (consume P2 metrics; do not recompute rates/pauses/fillers).
RATE_SEVERE_LOW = 100
RATE_MILD_LOW = 120
RATE_MILD_HIGH = 200
RATE_SEVERE_HIGH = 220
PAUSE_COUNT_MILD = 4
PAUSE_COUNT_MED = 6
PAUSE_COUNT_HIGH = 9
PAUSE_MAX_MILD_MS = 1500
PAUSE_MAX_MED_MS = 2500
PAUSE_MAX_HIGH_MS = 4000
FILLER_PM_MILD = 3.0
FILLER_PM_MED = 6.0
FILLER_PM_HIGH = 10.0

# Camera (P3 events); stricter P5.3 monitoring gates.
CAMERA_MIN_VALID_FACES = 25
CAMERA_MIN_COVERAGE = 0.35
CAMERA_MIN_FRAMES_TOTAL = 40
CAMERA_EXCELLENT_FACES = 60
CAMERA_EXCELLENT_COVERAGE = 0.75
CAMERA_GOOD_FACES = 40
CAMERA_GOOD_COVERAGE = 0.55
CAMERA_RULES: dict[str, tuple[float, str, str]] = {
    "looking_down": (4.0, "持续低头", "抬头面向镜头，用提纲代替长时间低头看稿"),
    "repeated_looking_down": (5.0, "反复低头", "减少反复低头，内容提纲放在视线平齐处"),
    "head_orientation_fixed": (3.0, "头部朝向固定过久", "适时轻微调整朝向，保持自然交流感"),
    "lateral_scan": (3.0, "左右扫视偏多", "减少大幅度左右扫视，目光更多回到镜头方向"),
    "frequent_head_shake": (4.0, "频繁晃头", "控制无意识晃头，表达时保持相对稳定"),
    "excessive_gesture": (3.0, "手势过于频繁", "放慢手势节奏，只在强调重点时辅助动作"),
    "repetitive_gesture": (3.0, "重复手势偏多", "避免同一动作反复，保持自然幅度"),
}
CAMERA_BONUSES: dict[str, tuple[float, str, str]] = {
    "appropriate_gesture": (2.0, "适度手势辅助", "继续用自然手势辅助关键表达"),
    "natural_head_motion": (2.0, "头部自然活动", "保持自然点头与轻微转头即可，无需刻意晃动"),
}
LOOKING_DOWN_LONG_MS = 5000
LOOKING_DOWN_LONG_EXTRA = 2.0

# Fluency / oral colloquial heuristics (P1.4).
_WRITTEN_ORAL_PATTERNS = (
    re.compile(r"综上所述|总而言之|鉴于上述|兹证明"),
    re.compile(r"本人系|谨此|特此说明|如下所示"),
)
_COLLOQUIAL_ORAL_PATTERNS = (
    re.compile(r"其实|就是说|比如说|然后呢|的话"),
    re.compile(r"我这边|我们当时|简单讲|换句话说"),
)

# Time control relative to target.
TIME_SHORT_RATIO = 0.55
TIME_SHORT_MILD_RATIO = 0.75
TIME_LONG_MILD_RATIO = 1.4
TIME_LONG_RATIO = 1.8
TIME_EXTREME_SHORT_RATIO = 0.25

# Validity / token gates (CJK chars + Latin tech words both count).
MIN_EFFECTIVE_TOKENS_VALID = 4
MIN_EFFECTIVE_TOKENS_CONFIDENT = 10
# Hard floor for usable speech sample (recording or audio). Tunable.
MIN_DURATION_MS_HARD = 8_000
MIN_DURATION_MS_SOFT = 12_000
# P5.3.2 fluency: below this audio duration → not assessable (central constant).
FLUENCY_MIN_AUDIO_DURATION_MS = 12_000
FLUENCY_MIN_EFFECTIVE_CHARS = 24
NATURALNESS_MIN_TOKENS = 12
NATURALNESS_NEUTRAL_SCORE = 14.0
NATURALNESS_CAP_WITHOUT_POSITIVE = 16.0

CONTENT_CODES = {
    "content_background",
    "content_skills",
    "content_project",
    "content_contribution",
    "content_outcome",
}
STRUCTURE_CODES = {
    "structure_opening",
    "structure_order",
    "structure_project_layers",
    "structure_transitions",
    "structure_closing",
}
NATURALNESS_CODES = {
    "natural_mechanical",
    "natural_repetition",
    "natural_stiff_transition",
    "natural_template",
    "natural_overall",
}

CONTENT_POINT_HINT = {
    "content_background": 4,
    "content_skills": 4,
    "content_project": 4,
    "content_contribution": 4,
    "content_outcome": 4,
}
STRUCTURE_POINT_HINT = {
    "structure_opening": 3,
    "structure_order": 3,
    "structure_project_layers": 3,
    "structure_transitions": 3,
    "structure_closing": 3,
}

CONTENT_FACET_PATTERNS: dict[str, tuple[str, re.Pattern[str]]] = {
    "content_background": (
        "个人背景/身份介绍",
        re.compile(
            r"(我叫|我是|我的名字|本人|候选人|应届|毕业|大学|本科|硕士|博士|"
            r"my\s*name|i\s*am\b|i'?m\b|graduate|university|degree)",
            re.I,
        ),
    ),
    "content_skills": (
        "技能/技术栈",
        re.compile(
            r"(技能|擅长|熟悉|掌握|技术|开发|编程|python|java|javascript|typescript|"
            r"golang|rust|c\+\+|fastapi|django|flask|vue|react|angular|node\.?js|"
            r"spring|mysql|postgres|redis|docker|kubernetes|llm|ai\b|机器学习|深度学习)",
            re.I,
        ),
    ),
    "content_project": (
        "项目经历",
        re.compile(r"(项目|系统|平台|产品|负责过|参与过|开发了|做过|project|system|platform)", re.I),
    ),
    "content_contribution": (
        "个人贡献/职责",
        re.compile(r"(负责|主导|设计|实现|优化|落地|贡献|职责|owned|led|implemented|designed)", re.I),
    ),
    "content_outcome": (
        "成果/结果",
        re.compile(
            r"(提升|降低|增长|节省|获奖|上线|效果|结果|ctr|转化|性能|%|％|"
            r"improved|reduced|increased|latency|throughput)",
            re.I,
        ),
    ),
}

STRUCTURE_FACET_PATTERNS: dict[str, tuple[str, re.Pattern[str]]] = {
    "structure_opening": (
        "开场问候/自我定位",
        re.compile(r"(大家好|各位面试官|你好|您好|hello|hi\b|good\s*morning|我叫|我是|my\s*name)", re.I),
    ),
    "structure_order": (
        "背景→能力→经历的叙述顺序",
        re.compile(r"(首先|其次|然后|接着|最后|第一|第二|additionally|then|next|finally)", re.I),
    ),
    "structure_project_layers": (
        "项目层次（背景/职责/结果）",
        re.compile(r"(项目|负责|实现|结果|效果|project|owned|result)", re.I),
    ),
    "structure_transitions": (
        "段落衔接",
        re.compile(r"(另外|此外|同时|因此|所以|关于|至于|meanwhile|also|regarding)", re.I),
    ),
    "structure_closing": (
        "收尾/求职意向",
        re.compile(
            r"(谢谢|感谢|希望|期待|意向|应聘|加入|以上就是|that's all|thank you|looking forward)",
            re.I,
        ),
    ),
}

INTRO_SIGNAL_RE = re.compile(
    r"(大家好|各位面试官|我叫|我是|我的名字|自我介绍|求职|应聘|"
    r"hello|hi\b|my\s*name|i\s*am\b|introduce)",
    re.I,
)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _dim_from_deductions(
    *,
    max_score: float,
    deductions: list[IntroScoreDeduction],
    bonuses: list[IntroScoreBonus] | None = None,
    assessable: bool = True,
    unavailable_reason: str | None = None,
    evidence_sufficient: bool = True,
    scoring_basis: str | None = None,
    positive_notes: list[str] | None = None,
    base_score: float | None = None,
) -> IntroScoreDimension:
    if not assessable:
        return IntroScoreDimension(
            score=0.0,
            max_score=max_score,
            assessable=False,
            unavailable_reason=unavailable_reason,
            deductions=[],
            bonuses=[],
            evidence_sufficient=False,
            scoring_basis=scoring_basis,
            positive_notes=positive_notes or [],
        )
    start = float(max_score if base_score is None else base_score)
    start = _clamp(start, 0.0, max_score)
    applied = 0.0
    kept: list[IntroScoreDeduction] = []
    for d in deductions:
        pts = float(d.points)
        if pts <= 0:
            continue
        room = start - applied
        if room <= 0:
            break
        use = min(pts, room)
        kept.append(d.model_copy(update={"points": use}))
        applied += use
    after_ded = start - applied
    gained = 0.0
    kept_bonus: list[IntroScoreBonus] = []
    for b in bonuses or []:
        pts = float(b.points)
        if pts <= 0:
            continue
        room = max_score - (after_ded + gained)
        if room <= 0:
            break
        use = min(pts, room)
        kept_bonus.append(b.model_copy(update={"points": use}))
        gained += use
    score = _clamp(after_ded + gained, 0.0, max_score)
    notes = list(positive_notes or [])
    for b in kept_bonus:
        if b.title and b.title not in notes:
            notes.append(b.title)
    return IntroScoreDimension(
        score=round(score, 2),
        max_score=max_score,
        assessable=True,
        unavailable_reason=None,
        deductions=kept,
        bonuses=kept_bonus,
        evidence_sufficient=evidence_sufficient,
        scoring_basis=scoring_basis,
        positive_notes=notes,
    )


def normalize_evidence_text(text: str | None) -> str:
    """Collapse whitespace for stable fingerprint / transcript substring checks."""
    if text is None:
        return ""
    return _WS_RE.sub("", str(text).strip())


def normalize_transcript_for_match(text: str | None) -> str:
    return normalize_evidence_text(text)


def evidence_in_transcript(evidence: str, transcript: str) -> bool:
    """True when normalized evidence is a non-empty substring of normalized transcript."""
    ev = normalize_evidence_text(evidence)
    tr = normalize_transcript_for_match(transcript)
    if not ev or not tr:
        return False
    return ev in tr


def stable_evidence_id(*, dim: str, code: str, evidence_norm: str) -> str:
    digest = hashlib.sha1(evidence_norm.encode("utf-8")).hexdigest()[:16]
    return f"auto:{dim}:{code}:{digest}"


def transcript_fingerprint(transcript: str) -> str:
    norm = normalize_transcript_for_match(transcript)
    return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:16]


def collect_asr_timestamps(asr: dict[str, Any] | None) -> set[int]:
    """ASR sentences/words only — never invent or use visual-event times for LLM dims."""
    allowed: set[int] = set()
    if not isinstance(asr, dict):
        return allowed
    for key in ("sentences", "words"):
        items = asr.get(key)
        if not isinstance(items, list):
            continue
        for it in items:
            if not isinstance(it, dict):
                continue
            for tkey in ("begin_time", "end_time"):
                try:
                    if it.get(tkey) is not None:
                        allowed.add(int(it[tkey]))
                except (TypeError, ValueError):
                    pass
    return allowed


def sanitize_llm_timestamps(
    start_ms: int | None,
    end_ms: int | None,
    allowed: set[int],
) -> tuple[int | None, int | None]:
    """Trust only ASR-backed timestamps; clear partial / hallucinated pairs."""
    start_ok = timestamp_allowed(start_ms, allowed) if start_ms is not None else True
    end_ok = timestamp_allowed(end_ms, allowed) if end_ms is not None else True
    start = start_ms if start_ok and start_ms is not None else None
    end = end_ms if end_ok and end_ms is not None else None
    if start is None or end is None:
        return None, None
    if not allowed:
        return None, None
    return start, end


def looks_like_fluency_topic(*, code: str, title: str, evidence: str) -> bool:
    c = (code or "").strip().lower()
    if c in FLUENCY_TOPIC_CODES or c.startswith("fluency_"):
        return True
    blob = f"{title} {evidence}".lower()
    return any(p.lower() in blob for p in FLUENCY_TOPIC_PATTERNS)


# ---------------------------------------------------------------------------
# P5.3 validity gate
# ---------------------------------------------------------------------------


@dataclass
class TokenStats:
    cjk_count: int = 0
    latin_word_count: int = 0
    digit_count: int = 0
    total_chars: int = 0
    unique_chars: int = 0
    max_run: int = 0
    effective_tokens: int = 0


def analyze_transcript_tokens(transcript: str) -> TokenStats:
    text = (transcript or "").strip()
    stats = TokenStats(total_chars=len(text), unique_chars=len(set(text)))
    if not text:
        return stats
    stats.cjk_count = len(_CJK_RE.findall(text))
    stats.latin_word_count = len(_LATIN_WORD_RE.findall(text))
    stats.digit_count = len(_DIGIT_RE.findall(text))
    stats.effective_tokens = stats.cjk_count + stats.latin_word_count
    max_run = 1
    run = 1
    for i in range(1, len(text)):
        if text[i] == text[i - 1]:
            run += 1
            max_run = max(max_run, run)
        else:
            run = 1
    stats.max_run = max_run if len(text) > 1 else 1
    return stats


@dataclass
class ValidityResult:
    status: str  # valid | invalid | insufficient_data
    reasons: list[str] = field(default_factory=list)
    suggestion: str = ""
    checks: dict[str, Any] = field(default_factory=dict)

    def to_meta(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "reasons": list(self.reasons),
            "suggestion": self.suggestion,
            "checks": dict(self.checks),
        }


def collapse_repeated_segments(transcript: str) -> str:
    """Collapse exact duplicated sentence/clause runs so token padding cannot fake length."""
    text = (transcript or "").strip()
    if not text:
        return ""
    parts = [p.strip() for p in re.split(r"[。！？!?\n]+", text) if p.strip()]
    if not parts:
        return text
    deduped: list[str] = []
    for p in parts:
        if not deduped or normalize_evidence_text(p) != normalize_evidence_text(deduped[-1]):
            deduped.append(p)
    # Also collapse full-string doubled once (A+A).
    joined = "。".join(deduped)
    half = len(joined) // 2
    if half >= 4:
        a, b = joined[:half], joined[half:]
        if normalize_evidence_text(a) == normalize_evidence_text(b):
            return a
    return joined


def resolve_duration_fields(
    *,
    recording_duration_ms: int | None,
    expression: dict[str, Any] | None = None,
    asr: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Separate MediaRecorder recording duration from ASR/WAV audio duration.
    Never invent missing historical values.
    """
    audio: int | None = None
    audio_source = "unknown"
    if isinstance(expression, dict):
        if expression.get("audio_duration_ms") is not None:
            try:
                audio = int(expression["audio_duration_ms"])
                audio_source = "expression.audio_duration_ms"
            except (TypeError, ValueError):
                audio = None
        elif expression.get("duration_ms") is not None:
            # Legacy P2/P5: expression.duration_ms was always ASR/WAV audio length.
            try:
                audio = int(expression["duration_ms"])
                audio_source = "expression.duration_ms_legacy_audio"
            except (TypeError, ValueError):
                audio = None
    if audio is None and isinstance(asr, dict) and asr.get("duration_ms") is not None:
        try:
            audio = int(asr["duration_ms"])
            audio_source = "asr.duration_ms"
        except (TypeError, ValueError):
            audio = None

    recording = None
    if recording_duration_ms is not None:
        try:
            recording = int(recording_duration_ms)
        except (TypeError, ValueError):
            recording = None

    recording_source = "session.duration_ms" if recording is not None else "unknown"
    # Pre-1.2 rows may have had session.duration_ms overwritten by audio — uncertain if
    # no explicit audio_duration_ms and the only signals coincide.
    recording_certainty = "known" if recording is not None else "unknown"
    if (
        recording is not None
        and audio is not None
        and recording == audio
        and audio_source == "expression.duration_ms_legacy_audio"
    ):
        recording_certainty = "uncertain"
        recording_source = "session.duration_ms_possibly_overwritten_pre_1_2"

    audio_certainty = {
        "expression.audio_duration_ms": "known",
        "expression.duration_ms_legacy_audio": "legacy_assumed_audio",
        "asr.duration_ms": "known",
        "unknown": "unknown",
    }.get(audio_source, "unknown")

    return {
        "recording_duration_ms": recording,
        "recording_duration_source": recording_source,
        "recording_duration_certainty": recording_certainty,
        "audio_duration_ms": audio,
        "audio_duration_source": audio_source,
        "audio_duration_certainty": audio_certainty,
    }


def evaluate_attempt_validity(
    *,
    transcript: str,
    duration_ms: int | None,
    target_duration_ms: int | None = None,
    asr: dict[str, Any] | None = None,
    recording_duration_ms: int | None = None,
    audio_duration_ms: int | None = None,
) -> ValidityResult:
    """
    Gate before normal 100-point scoring.
    - invalid: nonsense / empty / digit junk / extreme-short padded repeats → no percentage.
    - insufficient_data: thin signals or too-short audio for reliable scoring.
    - valid: enter normal dimension scoring (short-but-real intros allowed).
    """
    text = (transcript or "").strip()
    target = int(target_duration_ms or DEFAULT_TARGET_DURATION_MS)
    target = max(15_000, min(600_000, target))
    stats = analyze_transcript_tokens(text)
    unique_text = collapse_repeated_segments(text)
    unique_stats = analyze_transcript_tokens(unique_text)
    rec_ms = recording_duration_ms if recording_duration_ms is not None else duration_ms
    aud_ms = audio_duration_ms
    # Speech-sample gate prefers audio; fall back to recording when audio unknown.
    gate_ms = aud_ms if aud_ms is not None else rec_ms
    reasons: list[str] = []
    checks: dict[str, Any] = {
        "effective_tokens": stats.effective_tokens,
        "unique_effective_tokens": unique_stats.effective_tokens,
        "cjk_count": stats.cjk_count,
        "latin_word_count": stats.latin_word_count,
        "digit_count": stats.digit_count,
        "total_chars": stats.total_chars,
        "unique_chars": stats.unique_chars,
        "max_run": stats.max_run,
        "duration_ms": rec_ms,
        "recording_duration_ms": rec_ms,
        "audio_duration_ms": aud_ms,
        "gate_duration_ms": gate_ms,
        "target_duration_ms": target,
        "has_intro_signal": bool(text and INTRO_SIGNAL_RE.search(text)),
        "is_heavily_repeated": unique_stats.effective_tokens < stats.effective_tokens,
    }

    if not text:
        return ValidityResult(
            status="invalid",
            reasons=["转写为空"],
            suggestion="请重新录制并完成语音转写后再评分。",
            checks=checks,
        )

    alnum_len = sum(1 for ch in text if ch.isalnum() or "\u4e00" <= ch <= "\u9fff")
    digit_ratio = (stats.digit_count / alnum_len) if alnum_len else 1.0
    checks["digit_ratio"] = round(digit_ratio, 3)

    compact = _WS_RE.sub("", text)
    if compact and _PUNCT_ONLY_RE.match(compact):
        reasons.append("转写仅含标点或符号")

    if stats.effective_tokens == 0 and stats.digit_count > 0:
        reasons.append("转写主要为数字，缺少可识别的自我介绍语义")
    elif digit_ratio >= 0.7 and stats.effective_tokens < MIN_EFFECTIVE_TOKENS_VALID:
        reasons.append("数字占比过高，无法构成有效自我介绍")

    if stats.total_chars >= 4 and stats.unique_chars <= 2:
        reasons.append("字符高度重复，疑似无意义输入")
    if stats.max_run >= 6 and stats.effective_tokens < MIN_EFFECTIVE_TOKENS_CONFIDENT:
        reasons.append("存在过长重复字符")

    if unique_stats.effective_tokens < MIN_EFFECTIVE_TOKENS_VALID:
        reasons.append(
            f"去重后有效语义单元过少（={unique_stats.effective_tokens}，门槛"
            f"{MIN_EFFECTIVE_TOKENS_VALID}）"
        )
    elif stats.effective_tokens < MIN_EFFECTIVE_TOKENS_VALID:
        reasons.append(
            f"有效语义单元过少（CJK字+英文技术词={stats.effective_tokens}，门槛"
            f"{MIN_EFFECTIVE_TOKENS_VALID}）"
        )

    # Extreme-short sample: cannot bypass with repeated text padding.
    if gate_ms is not None and gate_ms > 0:
        checks["duration_ratio"] = round(float(gate_ms) / float(target), 3)
        if gate_ms < MIN_DURATION_MS_HARD:
            if unique_stats.effective_tokens < MIN_EFFECTIVE_TOKENS_CONFIDENT:
                reasons.append(
                    f"有效语音过短（{gate_ms}ms）且去重后内容不足以完成有效自我介绍"
                )
            elif checks["is_heavily_repeated"]:
                reasons.append(
                    f"有效语音过短（{gate_ms}ms）且转写高度重复，不能进入正常百分制"
                )
    else:
        checks["duration_ratio"] = None

    if isinstance(asr, dict):
        asr_text = str(asr.get("text") or "").strip()
        if asr_text and normalize_evidence_text(asr_text) != normalize_evidence_text(text):
            checks["asr_text_mismatch"] = True
        conf = asr.get("confidence")
        try:
            if conf is not None and float(conf) < 0.35 and unique_stats.effective_tokens < MIN_EFFECTIVE_TOKENS_CONFIDENT:
                reasons.append("ASR 置信度偏低且有效内容不足")
                checks["asr_confidence"] = float(conf)
        except (TypeError, ValueError):
            pass

    if reasons:
        hard = any(
            x in r
            for r in reasons
            for x in ("数字", "重复", "标点", "过少", "过短", "为空", "置信度")
        )
        if hard:
            return ValidityResult(
                status="invalid",
                reasons=reasons,
                suggestion="请用完整语句重新录制自我介绍（包含身份、背景与经历等），避免纯数字、过短或无意义重复内容。",
                checks=checks,
            )

    # Soft insufficient: short audio/recording with thin unique content — not all <90s.
    thin_unique = unique_stats.effective_tokens < MIN_EFFECTIVE_TOKENS_CONFIDENT
    short_gate = gate_ms is not None and 0 < gate_ms < MIN_DURATION_MS_SOFT
    if short_gate and (thin_unique or checks["is_heavily_repeated"] or not checks["has_intro_signal"]):
        return ValidityResult(
            status="insufficient_data",
            reasons=["有效语音偏短或内容证据不足，无法给出可靠百分制"],
            suggestion="建议补充更完整的自我介绍内容并保证有效语音不少于约 12 秒后再评分。",
            checks=checks,
        )

    return ValidityResult(
        status="valid",
        reasons=[],
        suggestion="",
        checks=checks,
    )


def detect_facet_presence(transcript: str, patterns: dict[str, tuple[str, re.Pattern[str]]]) -> dict[str, bool]:
    return {code: bool(pat.search(transcript or "")) for code, (_label, pat) in patterns.items()}


@dataclass
class EvidenceRegistry:
    """Cross-dimension evidence_id + normalized-text guard for all six dims."""

    used_ids: set[str] = field(default_factory=set)
    used_texts: set[str] = field(default_factory=set)
    rejections: list[dict[str, str]] = field(default_factory=list)

    def reject(self, reason: str, *, dim: str = "", code: str = "", detail: str = "") -> None:
        self.rejections.append(
            {
                "reason": reason,
                "dim": dim,
                "code": code,
                "detail": detail[:500],
            }
        )

    def try_claim(
        self,
        *,
        evidence_id: str | None,
        evidence: str | None,
        code: str,
        dim: str,
    ) -> str | None:
        raw_evidence = (evidence or "").strip()
        if not raw_evidence:
            self.reject("empty_evidence", dim=dim, code=code)
            return None
        text_norm = normalize_evidence_text(raw_evidence)
        if not text_norm:
            self.reject("empty_evidence_normalized", dim=dim, code=code)
            return None

        eid = (evidence_id or "").strip()
        if not eid:
            eid = stable_evidence_id(dim=dim, code=code, evidence_norm=text_norm)
        eid = eid[:128]

        if eid in self.used_ids:
            self.reject("duplicate_evidence_id", dim=dim, code=code, detail=eid)
            return None
        if text_norm in self.used_texts:
            self.reject("duplicate_evidence_text", dim=dim, code=code, detail=text_norm[:120])
            return None

        self.used_ids.add(eid)
        self.used_texts.add(text_norm)
        return eid


def build_absence_deduction(
    *,
    dim: str,
    code: str,
    points: float,
    checked_for: str,
    transcript: str,
    suggestion: str,
    registry: EvidenceRegistry,
    source: str = "rule",
) -> IntroScoreDeduction | None:
    """Absence evidence bound to transcript fingerprint — does not forge missing words."""
    preview = (transcript or "").strip()
    if len(preview) > 80:
        preview = preview[:80] + "…"
    fp = transcript_fingerprint(transcript or "")
    evidence = (
        f"[absence] 已检查「{checked_for}」；在转写中未发现对应表述。"
        f" transcript_fp={fp}; preview「{preview}」"
    )
    eid = registry.try_claim(
        evidence_id=f"absence:{dim}:{code}:{fp}",
        evidence=evidence,
        code=code,
        dim=dim,
    )
    if not eid:
        return None
    return IntroScoreDeduction(
        code=code,
        title=f"缺少{checked_for}",
        points=float(points),
        evidence=evidence,
        evidence_id=eid,
        evidence_kind="absence",
        checked_for=checked_for,
        suggestion=suggestion,
        source=source,  # type: ignore[arg-type]
    )


def claim_evidence(
    used: set[str],
    evidence_id: str | None,
    *,
    evidence: str | None = None,
    code: str = "",
    dim: str = "",
    used_texts: set[str] | None = None,
    registry: EvidenceRegistry | None = None,
) -> bool:
    if registry is not None:
        return (
            registry.try_claim(
                evidence_id=evidence_id,
                evidence=evidence,
                code=code,
                dim=dim,
            )
            is not None
        )

    eid = (evidence_id or "").strip()
    evid = (evidence or "").strip()
    if not evid and not eid:
        return False
    if not eid:
        if not evid:
            return False
        eid = stable_evidence_id(
            dim=dim or "x",
            code=code or "x",
            evidence_norm=normalize_evidence_text(evid),
        )
    text_norm = normalize_evidence_text(evid) if evid else ""
    if evid and not text_norm:
        return False
    if eid in used:
        return False
    if used_texts is not None and text_norm and text_norm in used_texts:
        return False
    used.add(eid)
    if used_texts is not None and text_norm:
        used_texts.add(text_norm)
    return True


def fluency_gate_effective_chars(
    transcript: str | None,
    expression: dict[str, Any] | None = None,
) -> tuple[int | None, str]:
    """
    Effective char count for fluency sample gate.
    Prefer deduped transcript so repeated openings cannot pad the threshold.
    Falls back to stored expression.effective_char_count only when transcript missing.
    """
    text = (transcript or "").strip()
    if text:
        deduped = collapse_repeated_segments(text)
        return count_effective_chars(deduped), "transcript_deduped"
    if isinstance(expression, dict) and expression.get("effective_char_count") is not None:
        try:
            return int(expression["effective_char_count"]), "expression.effective_char_count_legacy"
        except (TypeError, ValueError):
            return None, "unknown"
    return None, "unknown"


def score_fluency(
    expression: dict[str, Any] | None,
    *,
    registry: EvidenceRegistry,
    audio_duration_ms: int | None = None,
    transcript: str | None = None,
) -> IntroScoreDimension:
    max_score = float(DIM_MAX["fluency"])
    if not isinstance(expression, dict):
        return _dim_from_deductions(
            max_score=max_score,
            deductions=[],
            assessable=False,
            unavailable_reason="no_expression_json",
            scoring_basis="缺少表达分析指标，流畅度不可评估",
        )

    # Resolve audio duration for sample sufficiency (never use recording wall-clock alone).
    aud = audio_duration_ms
    if aud is None:
        if expression.get("audio_duration_ms") is not None:
            try:
                aud = int(expression["audio_duration_ms"])
            except (TypeError, ValueError):
                aud = None
        elif expression.get("duration_ms") is not None:
            try:
                aud = int(expression["duration_ms"])
            except (TypeError, ValueError):
                aud = None

    eff_chars, chars_source = fluency_gate_effective_chars(transcript, expression)

    sample_short = aud is None or aud < FLUENCY_MIN_AUDIO_DURATION_MS
    chars_thin = eff_chars is None or eff_chars < FLUENCY_MIN_EFFECTIVE_CHARS
    if sample_short or chars_thin:
        why = []
        if sample_short:
            why.append(
                f"有效音频时长={aud if aud is not None else '未知'}ms，"
                f"低于流畅度门槛 {FLUENCY_MIN_AUDIO_DURATION_MS}ms"
            )
        if chars_thin:
            why.append(
                f"去重后有效转写字数={eff_chars if eff_chars is not None else '未知'}"
                f"（来源 {chars_source}），低于门槛 {FLUENCY_MIN_EFFECTIVE_CHARS}"
            )
        return _dim_from_deductions(
            max_score=max_score,
            deductions=[],
            assessable=False,
            unavailable_reason="insufficient_speech_sample",
            scoring_basis="；".join(why) + "。样本不足时不因无扣分项给满分",
            evidence_sufficient=False,
        )

    deductions: list[IntroScoreDeduction] = []

    rate = expression.get("speech_rate_cpm")
    if rate is not None:
        try:
            rate_f = float(rate)
        except (TypeError, ValueError):
            rate_f = None
        if rate_f is not None:
            pts = 0.0
            title = ""
            sug = "把语速控制在约 120–200 字/分钟"
            if rate_f < RATE_SEVERE_LOW or rate_f > RATE_SEVERE_HIGH:
                pts, title = 4.0, "语速明显偏离舒适区间"
            elif rate_f < RATE_MILD_LOW or rate_f > RATE_MILD_HIGH:
                pts, title = 2.0, "语速略偏离舒适区间"
            if pts:
                evidence = f"speech_rate_cpm={rate_f}（P2 规则指标，未重算）"
                eid = registry.try_claim(
                    evidence_id="expr:speech_rate",
                    evidence=evidence,
                    code="fluency_speech_rate",
                    dim="fluency",
                )
                if eid:
                    deductions.append(
                        IntroScoreDeduction(
                            code="fluency_speech_rate",
                            title=title,
                            points=pts,
                            evidence=evidence,
                            evidence_id=eid,
                            evidence_kind="metric",
                            suggestion=sug,
                            source="rule",
                        )
                    )

    pause = expression.get("pause") if isinstance(expression.get("pause"), dict) else {}
    if pause.get("available"):
        try:
            pcount = int(pause.get("count") or 0)
        except (TypeError, ValueError):
            pcount = 0
        try:
            pmax = float(pause["max_ms"]) if pause.get("max_ms") is not None else None
        except (TypeError, ValueError):
            pmax = None

        if pcount >= PAUSE_COUNT_HIGH:
            evidence = f"pause.count={pcount}（阈值 {pause.get('threshold_ms')}ms）"
            eid = registry.try_claim(
                evidence_id="expr:pause_count",
                evidence=evidence,
                code="fluency_pause_count",
                dim="fluency",
            )
            if eid:
                deductions.append(
                    IntroScoreDeduction(
                        code="fluency_pause_count",
                        title="停顿次数偏多",
                        points=4.0,
                        evidence=evidence,
                        evidence_id=eid,
                        evidence_kind="metric",
                        suggestion="合并短句，减少不必要的长停顿",
                        source="rule",
                    )
                )
        elif pcount >= PAUSE_COUNT_MED:
            evidence = f"pause.count={pcount}"
            eid = registry.try_claim(
                evidence_id="expr:pause_count",
                evidence=evidence,
                code="fluency_pause_count",
                dim="fluency",
            )
            if eid:
                deductions.append(
                    IntroScoreDeduction(
                        code="fluency_pause_count",
                        title="停顿次数略多",
                        points=2.0,
                        evidence=evidence,
                        evidence_id=eid,
                        evidence_kind="metric",
                        suggestion="提前组织要点，降低中途停顿",
                        source="rule",
                    )
                )
        elif pcount >= PAUSE_COUNT_MILD:
            evidence = f"pause.count={pcount}"
            eid = registry.try_claim(
                evidence_id="expr:pause_count",
                evidence=evidence,
                code="fluency_pause_count",
                dim="fluency",
            )
            if eid:
                deductions.append(
                    IntroScoreDeduction(
                        code="fluency_pause_count",
                        title="停顿次数略超建议",
                        points=1.0,
                        evidence=evidence,
                        evidence_id=eid,
                        evidence_kind="metric",
                        suggestion="关键衔接处可预先打腹稿",
                        source="rule",
                    )
                )

        if pmax is not None:
            pts = 0.0
            title = ""
            if pmax >= PAUSE_MAX_HIGH_MS:
                pts, title = 4.0, "存在过长停顿"
            elif pmax >= PAUSE_MAX_MED_MS:
                pts, title = 2.0, "最长停顿偏长"
            elif pmax >= PAUSE_MAX_MILD_MS:
                pts, title = 1.0, "最长停顿略长"
            if pts:
                evidence = f"pause.max_ms={int(pmax)}"
                eid = registry.try_claim(
                    evidence_id="expr:pause_max",
                    evidence=evidence,
                    code="fluency_pause_max",
                    dim="fluency",
                )
                if eid:
                    deductions.append(
                        IntroScoreDeduction(
                            code="fluency_pause_max",
                            title=title,
                            points=pts,
                            evidence=evidence,
                            evidence_id=eid,
                            evidence_kind="metric",
                            suggestion="卡壳时用简短过渡句接续，避免长时间沉默",
                            source="rule",
                        )
                    )

    fillers = expression.get("fillers") if isinstance(expression.get("fillers"), dict) else {}
    try:
        fpm = float(fillers["per_minute"]) if fillers.get("per_minute") is not None else None
    except (TypeError, ValueError):
        fpm = None
    ranking = fillers.get("ranking") if isinstance(fillers.get("ranking"), list) else []
    top = ""
    if ranking and isinstance(ranking[0], dict):
        top = str(ranking[0].get("word") or "")
    if fpm is not None:
        pts = 0.0
        title = ""
        if fpm >= FILLER_PM_HIGH:
            pts, title = 4.0, "口头禅频率偏高"
        elif fpm >= FILLER_PM_MED:
            pts, title = 3.0, "口头禅频率偏多"
        elif fpm >= FILLER_PM_MILD:
            pts, title = 2.0, "口头禅略多"
        if pts:
            ev = f"fillers.per_minute={fpm}"
            if top:
                ev += f"，高频词「{top}」"
            eid = registry.try_claim(
                evidence_id="expr:fillers",
                evidence=ev,
                code="fluency_fillers",
                dim="fluency",
            )
            if eid:
                deductions.append(
                    IntroScoreDeduction(
                        code="fluency_fillers",
                        title=title,
                        points=pts,
                        evidence=ev,
                        evidence_id=eid,
                        evidence_kind="metric",
                        suggestion="用短暂停顿替代口头禅，刻意练习删去「然后/就是」等",
                        source="rule",
                    )
                )

    bonuses: list[IntroScoreBonus] = []
    text = (transcript or "").strip()
    if text:
        written_hits = [
            m.group(0)
            for pat in _WRITTEN_ORAL_PATTERNS
            for m in pat.finditer(text)
        ]
        if written_hits:
            hit = written_hits[0]
            evidence = f"书面化用语「{hit}」"
            eid = registry.try_claim(
                evidence_id=f"oral:written:{hit}",
                evidence=evidence,
                code="fluency_written_style",
                dim="fluency",
            )
            if eid:
                deductions.append(
                    IntroScoreDeduction(
                        code="fluency_written_style",
                        title="书面化表达偏多",
                        points=2.0,
                        evidence=evidence,
                        evidence_id=eid,
                        evidence_kind="presence",
                        suggestion="改用更口语的说法介绍自己，少用公文套话",
                        source="rule",
                    )
                )
        colloquial_hits = [
            m.group(0)
            for pat in _COLLOQUIAL_ORAL_PATTERNS
            for m in pat.finditer(text)
        ]
        # Deduplicate while preserving order.
        seen_c: set[str] = set()
        uniq_colloquial: list[str] = []
        for h in colloquial_hits:
            if h not in seen_c:
                seen_c.add(h)
                uniq_colloquial.append(h)
        if len(uniq_colloquial) >= 2:
            evidence = "、".join(f"「{h}」" for h in uniq_colloquial[:3])
            eid = registry.try_claim(
                evidence_id="oral:colloquial",
                evidence=evidence,
                code="fluency_colloquial",
                dim="fluency",
            )
            if eid:
                bonuses.append(
                    IntroScoreBonus(
                        code="fluency_colloquial",
                        title="自然口语表达",
                        points=1.5,
                        evidence=evidence,
                        evidence_id=eid,
                        evidence_kind="presence",
                        suggestion="继续用自己的话解释即可",
                        source="rule",
                    )
                )

    basis = (
        "依据语速/停顿/口头禅与口语化证据评分"
        if not deductions
        else "依据语速/停顿/口头禅与口语化证据加减分"
    )
    notes = [] if deductions else ["表达指标处于舒适区间"]
    return _dim_from_deductions(
        max_score=max_score,
        deductions=deductions,
        bonuses=bonuses,
        scoring_basis=basis,
        positive_notes=notes,
        evidence_sufficient=True,
    )


def score_camera(
    behavior_bundle: dict[str, Any] | None,
    *,
    registry: EvidenceRegistry,
    duration_ms: int | None = None,
) -> IntroScoreDimension:
    max_score = float(DIM_MAX["camera"])
    if not isinstance(behavior_bundle, dict):
        return _dim_from_deductions(
            max_score=max_score,
            deductions=[],
            assessable=False,
            unavailable_reason="no_behavior_events_json",
            scoring_basis="缺少镜头行为数据",
        )

    coverage = behavior_bundle.get("coverage") if isinstance(behavior_bundle.get("coverage"), dict) else {}
    try:
        valid_faces = int(coverage.get("valid_face_frames") or 0)
    except (TypeError, ValueError):
        valid_faces = 0
    try:
        cov_ratio = float(coverage.get("coverage_ratio") or 0)
    except (TypeError, ValueError):
        cov_ratio = 0.0
    try:
        frames_total = int(coverage.get("frames_total") or 0)
    except (TypeError, ValueError):
        frames_total = 0

    # P5.3: monitoring sufficiency — empty events alone must not imply excellence.
    if (
        valid_faces < CAMERA_MIN_VALID_FACES
        or cov_ratio < CAMERA_MIN_COVERAGE
        or frames_total < CAMERA_MIN_FRAMES_TOTAL
    ):
        return _dim_from_deductions(
            max_score=max_score,
            deductions=[],
            assessable=False,
            unavailable_reason="insufficient_face_coverage",
            scoring_basis=(
                f"视觉监测不足（valid_face_frames={valid_faces}, coverage_ratio={cov_ratio:.2f}, "
                f"frames_total={frames_total}）"
            ),
        )

    # Optional: if recording is long but sampled frames are tiny relative to duration, unassessable.
    if duration_ms is not None and duration_ms >= 30_000 and frames_total < 30:
        return _dim_from_deductions(
            max_score=max_score,
            deductions=[],
            assessable=False,
            unavailable_reason="insufficient_monitor_span",
            scoring_basis="录制较长但采样帧过少，无法可靠评价镜头表现",
        )

    events = behavior_bundle.get("events") if isinstance(behavior_bundle.get("events"), list) else []
    seen_types: set[str] = set()
    deductions: list[IntroScoreDeduction] = []

    ordered = sorted(
        [e for e in events if isinstance(e, dict)],
        key=lambda e: 0 if e.get("type") == "repeated_looking_down" else 1,
    )

    for ev in ordered:
        typ = str(ev.get("type") or "").strip()
        if typ not in CAMERA_RULES:
            continue
        if typ == "looking_down" and "repeated_looking_down" in seen_types:
            continue
        if typ in seen_types:
            continue
        seen_types.add(typ)
        if typ == "repeated_looking_down":
            seen_types.add("looking_down")

        try:
            start = int(ev["start_ms"]) if ev.get("start_ms") is not None else None
            end = int(ev["end_ms"]) if ev.get("end_ms") is not None else None
            dur = int(ev["duration_ms"]) if ev.get("duration_ms") is not None else None
        except (TypeError, ValueError):
            start, end, dur = None, None, None

        base_pts, title, sug = CAMERA_RULES[typ]
        pts = base_pts
        if typ == "looking_down" and dur is not None and dur >= LOOKING_DOWN_LONG_MS:
            pts = min(base_pts + LOOKING_DOWN_LONG_EXTRA, max_score)

        evidence = f"type={typ}"
        if dur is not None:
            evidence += f", duration_ms={dur}"
        if ev.get("count") is not None:
            evidence += f", count={ev.get('count')}"
        if typ in {"excessive_gesture", "repetitive_gesture"}:
            evidence += "（手势事件；手部未入画时不会因此判定无手势）"
        else:
            evidence += "（头部朝向事件，非眼球视线；不认定照稿）"
        eid = registry.try_claim(
            evidence_id=f"behavior:{typ}:{start or 0}-{end or 0}",
            evidence=evidence,
            code=f"camera_{typ}",
            dim="camera",
        )
        if not eid:
            continue

        deductions.append(
            IntroScoreDeduction(
                code=f"camera_{typ}",
                title=title,
                points=pts,
                evidence=evidence,
                evidence_id=eid,
                evidence_kind="metric",
                start_ms=start,
                end_ms=end,
                suggestion=str(ev.get("suggestion") or sug),
                source="rule",
            )
        )

    bonuses: list[IntroScoreBonus] = []
    hands = coverage.get("hands") if isinstance(coverage.get("hands"), dict) else {}
    hands_in_frame = bool(hands.get("in_frame"))
    for ev in ordered:
        typ = str(ev.get("type") or "").strip()
        if typ not in CAMERA_BONUSES:
            continue
        if typ == "appropriate_gesture" and not hands_in_frame:
            # Never invent gesture credit when hands were not in frame.
            continue
        if typ in seen_types:
            continue
        seen_types.add(typ)
        try:
            start = int(ev["start_ms"]) if ev.get("start_ms") is not None else None
            end = int(ev["end_ms"]) if ev.get("end_ms") is not None else None
        except (TypeError, ValueError):
            start, end = None, None
        pts, title, sug = CAMERA_BONUSES[typ]
        evidence = f"type={typ}"
        if ev.get("count") is not None:
            evidence += f", count={ev.get('count')}"
        eid = registry.try_claim(
            evidence_id=f"behavior-bonus:{typ}:{start or 0}-{end or 0}",
            evidence=evidence,
            code=f"camera_{typ}",
            dim="camera",
        )
        if not eid:
            continue
        bonuses.append(
            IntroScoreBonus(
                code=f"camera_{typ}",
                title=title,
                points=pts,
                evidence=evidence,
                evidence_id=eid,
                evidence_kind="metric",
                start_ms=start,
                end_ms=end,
                suggestion=str(ev.get("suggestion") or sug),
                source="rule",
            )
        )

    # Base by monitoring quality when no negative events; leave headroom for bonuses.
    if not deductions:
        if valid_faces >= CAMERA_EXCELLENT_FACES and cov_ratio >= CAMERA_EXCELLENT_COVERAGE:
            base = 13.0
            basis = "监测充分且无异常行为事件（基础分，正向证据可加至满分）"
            notes = ["有效人脸覆盖优秀", "无异常行为事件"]
        elif valid_faces >= CAMERA_GOOD_FACES and cov_ratio >= CAMERA_GOOD_COVERAGE:
            base = 11.5
            basis = "监测达标且无异常事件（基础分）"
            notes = ["无异常行为事件"]
        else:
            base = 10.0
            basis = "监测刚达可评估门槛；无异常事件不等于镜头优秀"
            notes = ["无异常行为事件（监测余量有限）"]
        return _dim_from_deductions(
            max_score=max_score,
            deductions=[],
            bonuses=bonuses,
            base_score=base,
            scoring_basis=basis + ("；含肢体/头部正向证据" if bonuses else ""),
            positive_notes=notes,
            evidence_sufficient=True,
        )

    return _dim_from_deductions(
        max_score=max_score,
        deductions=deductions,
        bonuses=bonuses,
        scoring_basis="在监测充分前提下依据头部/手势事件加减分",
        evidence_sufficient=True,
    )


def score_time(
    duration_ms: int | None,
    target_duration_ms: int | None,
    *,
    registry: EvidenceRegistry,
) -> IntroScoreDimension:
    max_score = float(DIM_MAX["time"])
    if duration_ms is None or duration_ms <= 0:
        return _dim_from_deductions(
            max_score=max_score,
            deductions=[],
            assessable=False,
            unavailable_reason="no_duration_ms",
            scoring_basis="缺少录制时长",
        )

    target = int(target_duration_ms or DEFAULT_TARGET_DURATION_MS)
    target = max(15_000, min(600_000, target))
    ratio = float(duration_ms) / float(target)
    eid = "time:duration"
    deductions: list[IntroScoreDeduction] = []

    pts = 0.0
    title = ""
    sug = f"建议将自我介绍控制在目标时长附近（当前目标约 {target // 1000} 秒）"
    if ratio < TIME_EXTREME_SHORT_RATIO:
        pts, title = 8.0, "自我介绍严重过短"
    elif ratio < TIME_SHORT_RATIO:
        pts, title = 6.0, "自我介绍明显过短"
    elif ratio < TIME_SHORT_MILD_RATIO:
        pts, title = 3.0, "自我介绍偏短"
    elif ratio > TIME_LONG_RATIO:
        pts, title = 6.0, "自我介绍明显过长"
    elif ratio > TIME_LONG_MILD_RATIO:
        pts, title = 3.0, "自我介绍偏长"

    if pts:
        evidence = f"duration_ms={duration_ms}, target_duration_ms={target}, ratio={round(ratio, 2)}"
        claimed = registry.try_claim(
            evidence_id=eid,
            evidence=evidence,
            code="time_duration",
            dim="time",
        )
        if claimed:
            deductions.append(
                IntroScoreDeduction(
                    code="time_duration",
                    title=title,
                    points=pts,
                    evidence=evidence,
                    evidence_id=claimed,
                    evidence_kind="metric",
                    suggestion=sug,
                    source="rule",
                )
            )

    basis = (
        f"相对目标时长评分（ratio={round(ratio, 2)}）"
        if not deductions
        else f"相对目标时长扣分（ratio={round(ratio, 2)}）"
    )
    notes = [] if deductions else ["时长接近目标"]
    return _dim_from_deductions(
        max_score=max_score,
        deductions=deductions,
        scoring_basis=basis,
        positive_notes=notes,
        evidence_sufficient=True,
    )


def _parse_llm_deduction_list(
    raw: Any,
    *,
    dim: str,
    registry: EvidenceRegistry,
    allowed_codes: set[str],
    transcript: str,
    asr_timestamps: set[int],
    block_fluency_overlap: bool = False,
) -> list[IntroScoreDeduction]:
    """Parse LLM deductions with presence/absence evidence. Never fails the whole score."""
    if not isinstance(raw, list):
        return []
    out: list[IntroScoreDeduction] = []
    transcript_stripped = (transcript or "").strip()
    if not transcript_stripped:
        registry.reject("no_transcript_for_semantic", dim=dim)
        return []

    fp = transcript_fingerprint(transcript_stripped)

    for item in raw[:12]:
        if not isinstance(item, dict):
            continue
        code = str(item.get("code") or "").strip()[:64]
        if not code or code not in allowed_codes:
            registry.reject("disallowed_code", dim=dim, code=code)
            continue
        title = str(item.get("title") or code).strip()[:200]
        try:
            points = float(item.get("points") or 0)
        except (TypeError, ValueError):
            continue
        if points <= 0:
            continue
        points = min(points, float(DIM_MAX[dim]))
        evidence = str(item.get("evidence") or "").strip()[:2000]
        suggestion = str(item.get("suggestion") or "").strip()[:1000]
        kind_raw = str(item.get("evidence_kind") or "presence").strip().lower()
        if kind_raw not in {"presence", "absence", "metric"}:
            kind_raw = "presence"
        checked_for = str(item.get("checked_for") or "").strip()[:200] or None

        if kind_raw == "absence":
            if not checked_for:
                # Fallback: derive from title/code.
                checked_for = title or code
            preview = transcript_stripped[:80] + ("…" if len(transcript_stripped) > 80 else "")
            # Bind absence to transcript; do not require missing words as substring.
            evidence = (
                evidence
                or f"[absence] 已检查「{checked_for}」；转写中未发现对应表述。preview「{preview}」"
            )
            if "[absence]" not in evidence:
                evidence = f"[absence] checked={checked_for}; {evidence}"
            if f"transcript_fp={fp}" not in evidence:
                evidence = f"{evidence} transcript_fp={fp}"
            evidence = evidence[:2000]
        else:
            if not evidence:
                registry.reject("empty_evidence", dim=dim, code=code)
                continue
            if not evidence_in_transcript(evidence, transcript_stripped):
                registry.reject(
                    "evidence_not_in_transcript",
                    dim=dim,
                    code=code,
                    detail=evidence[:200],
                )
                continue

        if block_fluency_overlap and looks_like_fluency_topic(
            code=code, title=title, evidence=evidence
        ):
            registry.reject("fluency_overlap_blocked", dim=dim, code=code, detail=evidence[:120])
            continue

        eid_raw = item.get("evidence_id")
        eid_in = str(eid_raw).strip()[:128] if eid_raw is not None and str(eid_raw).strip() else None
        if kind_raw == "absence" and not eid_in:
            eid_in = f"llm-absence:{dim}:{code}:{fp}"
        eid = registry.try_claim(
            evidence_id=eid_in,
            evidence=evidence,
            code=code,
            dim=dim,
        )
        if not eid:
            continue

        start = end = None
        try:
            if item.get("start_ms") is not None:
                start = int(item["start_ms"])
            if item.get("end_ms") is not None:
                end = int(item["end_ms"])
        except (TypeError, ValueError):
            start = end = None
        if kind_raw != "absence":
            start, end = sanitize_llm_timestamps(start, end, asr_timestamps)
        else:
            start, end = None, None

        out.append(
            IntroScoreDeduction(
                code=code,
                title=title or code,
                points=points,
                evidence=evidence,
                evidence_id=eid,
                evidence_kind=kind_raw,  # type: ignore[arg-type]
                checked_for=checked_for,
                start_ms=start,
                end_ms=end,
                suggestion=suggestion,
                source="llm",
            )
        )
    return out


def score_content_dimension(
    transcript: str,
    llm_deds: list[IntroScoreDeduction],
    *,
    registry: EvidenceRegistry,
) -> IntroScoreDimension:
    """Rubric: present facets keep points; missing facets get absence deductions (rule)."""
    max_score = float(DIM_MAX["content"])
    presence = detect_facet_presence(transcript, CONTENT_FACET_PATTERNS)
    deductions: list[IntroScoreDeduction] = []
    positive: list[str] = []

    llm_by_code = {d.code: d for d in llm_deds}
    for code, (label, _pat) in CONTENT_FACET_PATTERNS.items():
        cap = float(CONTENT_POINT_HINT[code])
        if not presence.get(code):
            # Prefer LLM absence if provided; else rule absence.
            llm_d = llm_by_code.get(code)
            if llm_d and llm_d.evidence_kind == "absence":
                deductions.append(llm_d)
            else:
                abs_d = build_absence_deduction(
                    dim="content",
                    code=code,
                    points=cap,
                    checked_for=label,
                    transcript=transcript,
                    suggestion=f"请补充{label}",
                    registry=registry,
                )
                if abs_d:
                    deductions.append(abs_d)
        else:
            positive.append(f"已覆盖：{label}")
            llm_d = llm_by_code.get(code)
            if llm_d and llm_d.evidence_kind != "absence":
                # Quality issue on a present facet — keep LLM presence deduction.
                deductions.append(llm_d)

    # Any other LLM codes not in facets (shouldn't happen) — append if presence kind.
    for d in llm_deds:
        if d.code not in CONTENT_FACET_PATTERNS and d.evidence_kind != "absence":
            deductions.append(d)

    covered = sum(1 for v in presence.values() if v)
    basis = (
        f"内容五子项规则核验：覆盖 {covered}/5；"
        "缺失项使用 absence 证据（绑定转写指纹），不伪造原文"
    )
    return _dim_from_deductions(
        max_score=max_score,
        deductions=deductions,
        scoring_basis=basis,
        positive_notes=positive,
        evidence_sufficient=True,
    )


def score_structure_dimension(
    transcript: str,
    llm_deds: list[IntroScoreDeduction],
    *,
    registry: EvidenceRegistry,
) -> IntroScoreDimension:
    max_score = float(DIM_MAX["structure"])
    presence = detect_facet_presence(transcript, STRUCTURE_FACET_PATTERNS)
    # structure_project_layers needs more than a single keyword hit when text is very short.
    stats = analyze_transcript_tokens(transcript)
    if presence.get("structure_project_layers") and stats.effective_tokens < NATURALNESS_MIN_TOKENS:
        presence["structure_project_layers"] = False
    if presence.get("structure_order") and stats.effective_tokens < 8:
        # Lone "然后" in tiny text is weak — still allow if explicit markers exist with length.
        if not re.search(r"(首先|其次|最后|第一|第二|finally|first)", transcript or "", re.I):
            presence["structure_order"] = bool(
                re.search(r"(首先|其次|接着|最后)", transcript or "")
            )

    deductions: list[IntroScoreDeduction] = []
    positive: list[str] = []
    llm_by_code = {d.code: d for d in llm_deds}

    for code, (label, _pat) in STRUCTURE_FACET_PATTERNS.items():
        cap = float(STRUCTURE_POINT_HINT[code])
        if not presence.get(code):
            llm_d = llm_by_code.get(code)
            if llm_d and llm_d.evidence_kind == "absence":
                deductions.append(llm_d)
            else:
                abs_d = build_absence_deduction(
                    dim="structure",
                    code=code,
                    points=cap,
                    checked_for=label,
                    transcript=transcript,
                    suggestion=f"请加强{label}",
                    registry=registry,
                )
                if abs_d:
                    deductions.append(abs_d)
        else:
            positive.append(f"已体现：{label}")
            llm_d = llm_by_code.get(code)
            if llm_d and llm_d.evidence_kind != "absence":
                deductions.append(llm_d)

    for d in llm_deds:
        if d.code not in STRUCTURE_FACET_PATTERNS and d.evidence_kind != "absence":
            deductions.append(d)

    covered = sum(1 for v in presence.values() if v)
    basis = f"结构五子项规则核验：覆盖 {covered}/5；缺失项使用 absence 证据"
    return _dim_from_deductions(
        max_score=max_score,
        deductions=deductions,
        scoring_basis=basis,
        positive_notes=positive,
        evidence_sufficient=True,
    )


def score_naturalness_dimension(
    transcript: str,
    llm_deds: list[IntroScoreDeduction],
    *,
    registry: EvidenceRegistry,
) -> IntroScoreDimension:
    max_score = float(DIM_MAX["naturalness"])
    stats = analyze_transcript_tokens(transcript)
    if stats.effective_tokens < NATURALNESS_MIN_TOKENS:
        return _dim_from_deductions(
            max_score=max_score,
            deductions=[],
            assessable=False,
            unavailable_reason="insufficient_naturalness_evidence",
            scoring_basis=(
                f"有效语义单元={stats.effective_tokens}，低于自然表达可评门槛"
                f"{NATURALNESS_MIN_TOKENS}；证据不足不给默认分"
            ),
            evidence_sufficient=False,
        )

    # Start from neutral floor — not full marks without positive excellence evidence.
    score = NATURALNESS_NEUTRAL_SCORE
    positive: list[str] = ["篇幅达到自然表达可评门槛", "以中性基准分起步，不因无扣分直接满分"]

    # Light positive signals.
    if stats.effective_tokens >= 40:
        score += 2.0
        positive.append("篇幅较充分")
    if re.search(r"(比如|例如|具体来说|for example|such as)", transcript or "", re.I):
        score += 1.0
        positive.append("含具体化表达")
    if len(set(re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z]{3,}", transcript or ""))) >= 12:
        score += 1.0
        positive.append("用词具备一定多样性")

    # Apply LLM deductions from current score via converting to deduction list against max.
    # Represent as: final = min(cap, score) - llm_points, floored at 0.
    llm_pts = 0.0
    kept_llm: list[IntroScoreDeduction] = []
    for d in llm_deds:
        if d.evidence_kind == "absence":
            # Naturalness absences are unusual; treat as presence problems only.
            continue
        room = min(float(d.points), 6.0)
        llm_pts += room
        kept_llm.append(d.model_copy(update={"points": room}))

    capped = min(score, NATURALNESS_CAP_WITHOUT_POSITIVE if score < 18 else score)
    # Allow full 20 only when strong positives (>=18 before llm) and no llm deds.
    if score >= 18 and not kept_llm:
        capped = min(score, max_score)
        positive.append("具备正向表达证据，可接近满分")
    else:
        capped = min(capped, NATURALNESS_CAP_WITHOUT_POSITIVE)

    final = _clamp(capped - llm_pts, 0.0, max_score)
    # Encode LLM hits as deductions for UI (points shown = actual applied).
    # Also add a synthetic gap deduction if neutral baseline < max and no llm? Show via basis only.
    gap = max_score - final - llm_pts
    deductions = list(kept_llm)
    if gap > 0.01 and not kept_llm:
        evidence = (
            f"naturalness_baseline={NATURALNESS_NEUTRAL_SCORE}; "
            f"earned={round(capped, 2)}; no excellence evidence for full marks"
        )
        eid = registry.try_claim(
            evidence_id="natural:baseline_gap",
            evidence=evidence,
            code="natural_overall",
            dim="naturalness",
        )
        if eid:
            deductions.append(
                IntroScoreDeduction(
                    code="natural_overall",
                    title="缺少正向优秀表达证据，未给满分",
                    points=round(max_score - final, 2),
                    evidence=evidence,
                    evidence_id=eid,
                    evidence_kind="metric",
                    suggestion="用更自然的口语化衔接与具体例子增强表达感染力",
                    source="rule",
                )
            )

    # Reconcile deduction sum with final score for display consistency.
    return IntroScoreDimension(
        score=round(final, 2),
        max_score=max_score,
        assessable=True,
        deductions=_trim_deductions_to_gap(deductions, max_score - final),
        evidence_sufficient=True,
        scoring_basis="自然表达以中性基准+正向证据计分，无扣分不等于满分",
        positive_notes=positive,
    )


def _trim_deductions_to_gap(
    deductions: list[IntroScoreDeduction], gap: float
) -> list[IntroScoreDeduction]:
    gap = max(0.0, float(gap))
    if gap <= 0:
        return []
    applied = 0.0
    kept: list[IntroScoreDeduction] = []
    for d in deductions:
        room = gap - applied
        if room <= 0:
            break
        use = min(float(d.points), room)
        if use <= 0:
            continue
        kept.append(d.model_copy(update={"points": use}))
        applied += use
    return kept


class IntroPracticeScorer:
    """Aggregates rule + LLM dimension scores into IntroPracticeScore."""

    def __init__(self) -> None:
        self.provider = get_llm_provider()

    def require_configured(self) -> None:
        if not self.provider.is_configured():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="百分制评分未配置：请设置 LLM_API_KEY",
            )

    def score(
        self,
        *,
        transcript: str,
        expression: dict[str, Any] | None,
        asr: dict[str, Any] | None,
        behavior_bundle: dict[str, Any] | None,
        resume_info: dict[str, Any],
        job_info: dict[str, Any],
        duration_ms: int | None,
        target_duration_ms: int | None = None,
        report: dict[str, Any] | None = None,
        llm_semantic: dict[str, Any] | None = None,
        usage_meta: dict[str, Any] | None = None,
    ) -> IntroPracticeScore:
        registry = EvidenceRegistry()
        target = target_duration_ms or DEFAULT_TARGET_DURATION_MS
        asr_timestamps = collect_asr_timestamps(asr)
        durations = resolve_duration_fields(
            recording_duration_ms=duration_ms,
            expression=expression if isinstance(expression, dict) else None,
            asr=asr if isinstance(asr, dict) else None,
        )
        recording_ms = durations["recording_duration_ms"]
        audio_ms = durations["audio_duration_ms"]

        validity = evaluate_attempt_validity(
            transcript=transcript,
            duration_ms=recording_ms,
            target_duration_ms=target,
            asr=asr,
            recording_duration_ms=recording_ms,
            audio_duration_ms=audio_ms,
        )

        if validity.status == "invalid":
            return build_invalid_score(
                validity=validity,
                duration_ms=recording_ms,
                target_duration_ms=target,
                reason_mode="invalid",
                duration_meta=durations,
            )

        # Rule dims: time uses recording; fluency uses audio sample length + deduped chars.
        fluency = score_fluency(
            expression,
            registry=registry,
            audio_duration_ms=audio_ms,
            transcript=transcript,
        )
        camera = score_camera(
            behavior_bundle, registry=registry, duration_ms=recording_ms
        )
        time_dim = score_time(recording_ms, target, registry=registry)

        has_text = bool((transcript or "").strip())
        if not has_text:
            content = _dim_from_deductions(
                max_score=float(DIM_MAX["content"]),
                deductions=[],
                assessable=False,
                unavailable_reason="no_transcript",
            )
            structure = _dim_from_deductions(
                max_score=float(DIM_MAX["structure"]),
                deductions=[],
                assessable=False,
                unavailable_reason="no_transcript",
            )
            naturalness = _dim_from_deductions(
                max_score=float(DIM_MAX["naturalness"]),
                deductions=[],
                assessable=False,
                unavailable_reason="no_transcript",
            )
            llm_meta: dict[str, Any] = {}
        else:
            if llm_semantic is None:
                self.require_configured()
                llm_semantic = self._call_llm_semantic(
                    transcript=transcript,
                    expression=expression,
                    asr=asr,
                    resume_info=resume_info,
                    job_info=job_info,
                    report=report,
                    usage_meta=usage_meta,
                )
            llm_meta = {
                "provider": llm_semantic.get("_provider"),
                "model": llm_semantic.get("_model"),
            }

            content_deds = _parse_llm_deduction_list(
                llm_semantic.get("content_deductions"),
                dim="content",
                registry=registry,
                allowed_codes=CONTENT_CODES,
                transcript=transcript,
                asr_timestamps=asr_timestamps,
            )
            content_deds = _cap_by_code(content_deds, CONTENT_POINT_HINT)
            structure_deds = _parse_llm_deduction_list(
                llm_semantic.get("structure_deductions"),
                dim="structure",
                registry=registry,
                allowed_codes=STRUCTURE_CODES,
                transcript=transcript,
                asr_timestamps=asr_timestamps,
            )
            structure_deds = _cap_by_code(structure_deds, STRUCTURE_POINT_HINT)
            natural_deds = _parse_llm_deduction_list(
                llm_semantic.get("naturalness_deductions"),
                dim="naturalness",
                registry=registry,
                allowed_codes=NATURALNESS_CODES,
                transcript=transcript,
                asr_timestamps=asr_timestamps,
                block_fluency_overlap=True,
            )
            natural_deds = [
                d.model_copy(update={"points": min(float(d.points), 6.0)}) for d in natural_deds
            ]

            content = score_content_dimension(transcript, content_deds, registry=registry)
            structure = score_structure_dimension(transcript, structure_deds, registry=registry)
            naturalness = score_naturalness_dimension(transcript, natural_deds, registry=registry)

        dimensions = {
            "content": content,
            "structure": structure,
            "fluency": fluency,
            "naturalness": naturalness,
            "camera": camera,
            "time": time_dim,
        }

        force_mode = None
        if validity.status == "insufficient_data":
            force_mode = "insufficient"

        return assemble_score(
            dimensions,
            meta={
                "target_duration_ms": target,
                # Backward-compatible alias = recording duration used by time control.
                "duration_ms": recording_ms,
                "recording_duration_ms": recording_ms,
                "audio_duration_ms": audio_ms,
                "recording_duration_source": durations["recording_duration_source"],
                "audio_duration_source": durations["audio_duration_source"],
                "recording_duration_certainty": durations["recording_duration_certainty"],
                "audio_duration_certainty": durations["audio_duration_certainty"],
                "time_uses": "recording_duration_ms",
                "fluency_uses": "audio_duration_ms",
                "has_resume": bool(resume_info.get("available")),
                "has_job": bool(job_info.get("available")),
                "provider": llm_meta.get("provider"),
                "model": llm_meta.get("model"),
                "rules_note": (
                    "P5.3.4: recording vs audio duration; fluency gate uses "
                    "deduped effective chars; validity on unique content"
                ),
                "rejected_deductions": registry.rejections[:40],
                "timestamp_tolerance_ms": TIMESTAMP_TOLERANCE_MS,
                "validity": validity.to_meta(),
            },
            force_score_mode=force_mode,
        )

    def _call_llm_semantic(
        self,
        *,
        transcript: str,
        expression: dict[str, Any] | None,
        asr: dict[str, Any] | None,
        resume_info: dict[str, Any],
        job_info: dict[str, Any],
        report: dict[str, Any] | None,
        usage_meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        report_hints: dict[str, Any] = {}
        if isinstance(report, dict):
            report_hints = {
                "overall_summary": str(report.get("overall_summary") or "")[:500],
                "content_missing": (report.get("content_analysis") or {}).get("missing_points")
                if isinstance(report.get("content_analysis"), dict)
                else [],
                "expression_summary": (report.get("expression_analysis") or {}).get("summary")
                if isinstance(report.get("expression_analysis"), dict)
                else None,
            }

        word_samples = []
        if isinstance(asr, dict) and isinstance(asr.get("words"), list):
            for w in asr["words"][:80]:
                if isinstance(w, dict):
                    word_samples.append(
                        {
                            "text": w.get("text"),
                            "begin_time": w.get("begin_time"),
                            "end_time": w.get("end_time"),
                        }
                    )

        system = (
            "你是 CareerPilot AI 自我介绍评分助手。"
            "只输出 JSON。给出扣分项与检查说明，不要直接给出维度最终分或总分。"
            "禁止编造简历/岗位未提供的经历；无简历时不得虚构个人背景。"
            "无岗位时不要评价岗位匹配。"
            "evidence_kind 必须是 presence 或 absence。"
            "presence：evidence 必须是转写中的连续原文片段，禁止改写或概括。"
            "absence：表示检查某类内容后认定缺失；必须提供 checked_for；"
            "evidence 说明检查了什么、为何认定缺失；不要伪造转写中不存在的原文。"
            "自然表达扣分必须有文本证据，禁止仅凭视觉推断背稿，禁止生成视觉事件时间戳。"
            "不要评价语速/停顿/口头禅/流畅度（那些由规则引擎处理）。"
            "start_ms/end_ms 只能引用提供的 ASR 时间戳，否则填 null；absence 项时间戳填 null。"
        )
        user_payload = {
            "transcript": transcript[:6000],
            "resume": resume_info,
            "job": job_info,
            "report_hints": report_hints,
            "asr_word_samples": word_samples,
            "expression_note": "语速/停顿/口头禅已由规则评分，勿重复扣分",
            "allowed_codes": {
                "content": sorted(CONTENT_CODES),
                "structure": sorted(STRUCTURE_CODES),
                "naturalness": sorted(NATURALNESS_CODES),
            },
            "point_hints": {
                "content": CONTENT_POINT_HINT,
                "structure": STRUCTURE_POINT_HINT,
                "naturalness_max_per_item": 6,
            },
        }
        user = f"""根据事实产出扣分 JSON：
{json.dumps(user_payload, ensure_ascii=False)}

格式：
{{
  "content_deductions": [{{"code":"content_background","title":"...","points":4,"evidence_kind":"absence","checked_for":"个人背景","evidence":"未提及教育或身份背景","evidence_id":"llm:content:background","start_ms":null,"end_ms":null,"suggestion":"..."}}],
  "structure_deductions": [],
  "naturalness_deductions": []
}}
内容五子项满分提示各 4 分；结构五子项各 3 分。
已覆盖的子项不要用 absence；质量问题用 presence + 原文片段。
"""
        try:
            result = self.provider.chat(
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=0.2,
                max_tokens=2400,
                response_format={"type": "json_object"},
                usage_meta=usage_meta,
            )
        except LLMNotConfiguredError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="百分制评分未配置：请设置 LLM_API_KEY",
            ) from exc
        except LLMCallError as exc:
            raise HTTPException(status_code=502, detail="评分模型调用失败，请稍后重试") from exc

        content = result.get("content") if isinstance(result, dict) else None
        try:
            parsed = extract_json_object(str(content or ""))
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=502, detail="评分模型返回无法解析") from exc
        if not isinstance(parsed, dict):
            raise HTTPException(status_code=502, detail="评分模型返回格式错误")
        parsed["_provider"] = result.get("provider") if isinstance(result, dict) else None
        parsed["_model"] = result.get("model") if isinstance(result, dict) else None
        return parsed


def _cap_by_code(
    deductions: list[IntroScoreDeduction],
    caps: dict[str, int],
) -> list[IntroScoreDeduction]:
    out: list[IntroScoreDeduction] = []
    seen: set[str] = set()
    for d in deductions:
        if d.code in seen:
            continue
        seen.add(d.code)
        cap = float(caps.get(d.code, d.points))
        out.append(d.model_copy(update={"points": min(float(d.points), cap)}))
    return out


def build_invalid_score(
    *,
    validity: ValidityResult,
    duration_ms: int | None,
    target_duration_ms: int,
    reason_mode: str = "invalid",
    duration_meta: dict[str, Any] | None = None,
) -> IntroPracticeScore:
    """No normal percentage for invalid attempts."""
    dims: dict[str, IntroScoreDimension] = {}
    for key in DIM_KEYS:
        dims[key] = IntroScoreDimension(
            score=0.0,
            max_score=float(DIM_MAX[key]),
            assessable=False,
            unavailable_reason="attempt_invalid",
            evidence_sufficient=False,
            scoring_basis="练习未通过有效性门禁，不进行正常百分制评分",
            positive_notes=[],
            deductions=[],
            bonuses=[],
        )
    coverage = IntroScoreCoverage(assessable_dimensions=0, total_dimensions=6, ratio=0.0)
    mode = "invalid" if reason_mode == "invalid" else "insufficient"
    dmeta = duration_meta or {}
    return IntroPracticeScore(
        version=SCORING_RULES_VERSION,
        rules_version=SCORING_RULES_VERSION,
        overall_score=0.0,
        total_score=0.0,
        max_score=100,
        raw_score=0.0,
        raw_max=0.0,
        score_mode=mode,  # type: ignore[arg-type]
        dimensions=dims,
        coverage=coverage,
        meta={
            "target_duration_ms": target_duration_ms,
            "duration_ms": duration_ms,
            "recording_duration_ms": dmeta.get("recording_duration_ms", duration_ms),
            "audio_duration_ms": dmeta.get("audio_duration_ms"),
            "recording_duration_source": dmeta.get("recording_duration_source"),
            "audio_duration_source": dmeta.get("audio_duration_source"),
            "recording_duration_certainty": dmeta.get("recording_duration_certainty"),
            "audio_duration_certainty": dmeta.get("audio_duration_certainty"),
            "time_uses": "recording_duration_ms",
            "fluency_uses": "audio_duration_ms",
            "validity": validity.to_meta(),
            "rules_note": "P1.4 invalid/insufficient attempt — no normal percentage",
            "display": {
                "hide_percentage": True,
                "headline": "无效练习" if mode == "invalid" else "数据不足",
                "suggestion": validity.suggestion
                or "请重新录制更完整的自我介绍后再评分。",
            },
        },
    )


def assemble_score(
    dimensions: dict[str, IntroScoreDimension],
    *,
    meta: dict[str, Any] | None = None,
    force_score_mode: str | None = None,
) -> IntroPracticeScore:
    dims: dict[str, IntroScoreDimension] = {}
    for key in DIM_KEYS:
        if key in dimensions:
            dims[key] = dimensions[key]
        else:
            dims[key] = IntroScoreDimension(
                score=0,
                max_score=float(DIM_MAX[key]),
                assessable=False,
                unavailable_reason="missing",
                evidence_sufficient=False,
            )

    assessable = [d for d in dims.values() if d.assessable]
    n_assess = len(assessable)
    raw_score = round(sum(d.score for d in assessable), 2)
    raw_max = round(sum(d.max_score for d in assessable), 2)

    if force_score_mode == "invalid":
        overall = 0.0
        mode = "invalid"
    elif force_score_mode == "insufficient":
        if raw_max > 0:
            overall = _clamp(round((raw_score / raw_max) * 100, 2), 0, 100)
        else:
            overall = 0.0
        mode = "insufficient"
    elif n_assess == 0:
        overall = 0.0
        mode = "insufficient"
    elif n_assess == len(DIM_KEYS) and abs(raw_max - 100) < 0.01:
        overall = _clamp(raw_score, 0, 100)
        mode = "full"
    else:
        overall = _clamp(round((raw_score / raw_max) * 100, 2), 0, 100) if raw_max > 0 else 0.0
        mode = "pro_rata"

    coverage = IntroScoreCoverage(
        assessable_dimensions=n_assess,
        total_dimensions=len(DIM_KEYS),
        ratio=round(n_assess / float(len(DIM_KEYS)), 4),
    )

    return IntroPracticeScore(
        version=SCORING_RULES_VERSION,
        rules_version=SCORING_RULES_VERSION,
        overall_score=overall,
        total_score=overall,
        max_score=100,
        raw_score=raw_score,
        raw_max=raw_max,
        score_mode=mode,  # type: ignore[arg-type]
        dimensions=dims,
        coverage=coverage,
        meta=meta or {},
    )


def parse_score_json(raw: str | None) -> IntroPracticeScore | None:
    if not raw or not str(raw).strip():
        return None
    try:
        data = json.loads(raw)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(data, dict):
        return None
    try:
        return IntroPracticeScore.model_validate(data)
    except Exception:  # noqa: BLE001
        try:
            ov = data.get("overall_score")
            if ov is None:
                ov = data.get("total_score")
            if ov is None:
                return None
            dims = {}
            raw_dims = data.get("dimensions") if isinstance(data.get("dimensions"), dict) else {}
            for key in DIM_KEYS:
                d = raw_dims.get(key) if isinstance(raw_dims.get(key), dict) else None
                if d:
                    dims[key] = IntroScoreDimension(
                        score=float(d.get("score") or 0),
                        max_score=float(d.get("max_score") or DIM_MAX[key]),
                        assessable=bool(d.get("assessable", True)),
                        unavailable_reason=d.get("unavailable_reason"),
                        deductions=[],
                        evidence_sufficient=bool(d.get("evidence_sufficient", True)),
                        scoring_basis=d.get("scoring_basis"),
                    )
                else:
                    dims[key] = IntroScoreDimension(
                        score=0,
                        max_score=float(DIM_MAX[key]),
                        assessable=False,
                        unavailable_reason="legacy_incomplete",
                        evidence_sufficient=False,
                    )
            return assemble_score(
                dims,
                meta={"legacy": True, **(data.get("meta") if isinstance(data.get("meta"), dict) else {})},
            )
        except Exception:  # noqa: BLE001
            return None


def deduction_codes(score: IntroPracticeScore) -> set[str]:
    codes: set[str] = set()
    for dim in score.dimensions.values():
        if not dim.assessable:
            continue
        for d in dim.deductions:
            codes.add(d.code)
    return codes


def dimension_score_map(score: IntroPracticeScore) -> dict[str, float]:
    out: dict[str, float] = {}
    for key, dim in score.dimensions.items():
        if dim.assessable:
            out[key] = float(dim.score)
    return out


def is_trend_eligible(score: IntroPracticeScore) -> bool:
    """Invalid / insufficient attempts must not enter normal percentage trend charts."""
    if score.score_mode in {"invalid", "insufficient"}:
        return False
    validity = score.meta.get("validity") if isinstance(score.meta, dict) else None
    if isinstance(validity, dict) and validity.get("status") in {"invalid", "insufficient_data"}:
        # insufficient_data may still have been scored with force insufficient mode.
        if validity.get("status") == "invalid":
            return False
        if score.score_mode == "insufficient":
            return False
    return score.rules_version == SCORING_RULES_VERSION
