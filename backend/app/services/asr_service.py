"""DashScope Paraformer realtime ASR (local WAV) for interview voice answers.

Uses dashscope==1.27.x Recognition API:
  Recognition(model, callback, format, sample_rate, **kwargs).call(file=path)
Never log API keys. Temp files must be cleaned by the caller.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import time
import wave
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status

from app.core.config import settings
from app.services.usage import record_ai_usage

logger = logging.getLogger(__name__)

ALLOWED_AUDIO_MIME = {
    "audio/webm",
    "audio/ogg",
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/mpeg",
    "audio/mp4",
    "audio/aac",
    "audio/opus",
    "video/webm",  # some browsers label webm audio this way
    "application/octet-stream",
}

ALLOWED_AUDIO_EXT = {".webm", ".ogg", ".wav", ".mp3", ".m4a", ".aac", ".opus", ".mp4"}


class AsrError(RuntimeError):
    """ASR pipeline failure with a user-facing message."""

    def __init__(self, message: str, *, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class AsrResult:
    text: str
    model: str
    request_id: str | None = None
    sentences: tuple[dict, ...] = ()
    words: tuple[dict, ...] = ()
    duration_ms: int | None = None


def ffmpeg_available() -> bool:
    return bool(shutil.which("ffmpeg"))


def require_asr_configured() -> None:
    if not settings.asr_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="语音识别未配置：请设置 DASHSCOPE_ASR_API_KEY 或 LLM_API_KEY",
        )


def sniff_audio_kind(data: bytes, filename: str, content_type: str | None) -> str:
    """Return a coarse kind: webm | ogg | wav | mp3 | other."""
    name = (filename or "").lower()
    mime = (content_type or "").lower().split(";")[0].strip()
    if len(data) >= 12 and data[0:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if len(data) >= 4 and data[0:4] == b"OggS":
        return "ogg"
    if len(data) >= 4 and data[0:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    if len(data) >= 3 and data[0:3] == b"ID3":
        return "mp3"
    if len(data) >= 2 and data[0:2] == b"\xff\xfb":
        return "mp3"
    if name.endswith(".wav") or mime in {"audio/wav", "audio/x-wav", "audio/wave"}:
        return "wav"
    if name.endswith(".webm") or "webm" in mime:
        return "webm"
    if name.endswith(".ogg") or "ogg" in mime:
        return "ogg"
    if name.endswith(".mp3") or mime == "audio/mpeg":
        return "mp3"
    return "other"


def validate_audio_upload(
    *,
    data: bytes,
    filename: str | None,
    content_type: str | None,
) -> None:
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="上传音频为空")
    if len(data) > settings.max_asr_audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"音频超过大小限制（最大 {settings.asr_max_audio_mb}MB）",
        )

    name = (filename or "audio.webm").replace("\\", "/").split("/")[-1]
    ext = Path(name).suffix.lower()
    mime = (content_type or "").lower().split(";")[0].strip()

    if ext and ext not in ALLOWED_AUDIO_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"不支持的音频扩展名：{ext}",
        )
    if mime and mime not in ALLOWED_AUDIO_MIME:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"不支持的音频 MIME 类型：{mime}",
        )

    kind = sniff_audio_kind(data, name, mime)
    if kind == "other" and not (ext in ALLOWED_AUDIO_EXT or mime in ALLOWED_AUDIO_MIME):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="无法识别的音频文件")


def _is_pcm_wav_16k_mono(path: Path) -> bool:
    try:
        with wave.open(str(path), "rb") as wf:
            return (
                wf.getnchannels() == 1
                and wf.getframerate() == 16000
                and wf.getsampwidth() == 2
                and wf.getcomptype() == "NONE"
            )
    except Exception:  # noqa: BLE001
        return False


def convert_to_wav_16k_mono(src: Path, dst: Path) -> Path:
    """Convert browser audio (e.g. WebM/Opus) to 16 kHz mono PCM WAV via ffmpeg."""
    if src.resolve() == dst.resolve() and _is_pcm_wav_16k_mono(src):
        return dst

    if _is_pcm_wav_16k_mono(src):
        if src.resolve() != dst.resolve():
            shutil.copyfile(src, dst)
        return dst

    if not ffmpeg_available():
        # Allow already-valid WAV without ffmpeg (for local smoke tests).
        if sniff_audio_kind(src.read_bytes()[:64], src.name, None) == "wav":
            logger.warning("ffmpeg missing; passing through WAV without resampling: %s", src.name)
            if src.resolve() != dst.resolve():
                shutil.copyfile(src, dst)
            return dst
        raise AsrError(
            "服务器未安装 ffmpeg，无法将浏览器 WebM/Opus 转为 WAV。"
            "请在部署环境安装 ffmpeg 后重试（Windows: winget/choco；Ubuntu: apt install ffmpeg）。",
            status_code=503,
        )

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(src),
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(dst),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=max(15, int(settings.asr_timeout_seconds or 60)),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AsrError("音频转码超时，请缩短录音后重试") from exc
    except OSError as exc:
        raise AsrError(f"无法启动 ffmpeg：{exc}", status_code=503) from exc

    if proc.returncode != 0 or not dst.is_file() or dst.stat().st_size == 0:
        err_tail = (proc.stderr or proc.stdout or "").strip()[-400:]
        logger.warning("ffmpeg convert failed code=%s err=%s", proc.returncode, err_tail)
        raise AsrError("音频转码失败，请确认录音格式后重试")

    return dst


def _normalize_word(raw: dict) -> dict:
    out: dict = {
        "text": str(raw.get("text") or ""),
        "punctuation": str(raw.get("punctuation") or ""),
    }
    for key in ("begin_time", "end_time"):
        try:
            if raw.get(key) is not None:
                out[key] = int(raw[key])
        except (TypeError, ValueError):
            pass
    return out


def _normalize_sentence(raw: dict) -> dict:
    out: dict = {"text": str(raw.get("text") or "").strip()}
    for key in ("begin_time", "end_time"):
        try:
            if raw.get(key) is not None:
                out[key] = int(raw[key])
        except (TypeError, ValueError):
            pass
    words_raw = raw.get("words")
    words: list[dict] = []
    if isinstance(words_raw, list):
        for w in words_raw:
            if isinstance(w, dict):
                words.append(_normalize_word(w))
    out["words"] = words
    return out


def _extract_sentences_and_text(result) -> tuple[str, list[dict], list[dict]]:
    """Return transcript text, sentence dicts, flat word dicts (with timestamps when present)."""
    sentence = result.get_sentence() if hasattr(result, "get_sentence") else None
    sentences: list[dict] = []
    if sentence is None:
        return "", [], []
    if isinstance(sentence, dict):
        sentences = [_normalize_sentence(sentence)]
    elif isinstance(sentence, list):
        for item in sentence:
            if isinstance(item, dict):
                sentences.append(_normalize_sentence(item))
    text = "".join(s.get("text") or "" for s in sentences).strip()
    words: list[dict] = []
    for s in sentences:
        for w in s.get("words") or []:
            if isinstance(w, dict):
                words.append(w)
    return text, sentences, words


def wav_duration_ms(path: Path) -> int | None:
    try:
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate <= 0:
                return None
            return int(round(frames * 1000.0 / rate))
    except Exception:  # noqa: BLE001
        return None


def _record_asr_usage(
    usage_meta: dict[str, Any] | None,
    *,
    model: str,
    latency_ms: int,
    status: str,
) -> None:
    if not usage_meta:
        return
    try:
        user_id = usage_meta.get("user_id")
        if user_id is None:
            return
        feature = str(usage_meta.get("feature") or "asr")
        record_ai_usage(
            user_id=int(user_id),
            feature=feature,
            model=model or settings.asr_model or "asr",
            tokens=0,
            latency_ms=latency_ms,
            status=status,
        )
    except Exception:  # noqa: BLE001
        logger.warning("ASR usage recording failed", exc_info=True)


def transcribe_wav_file(wav_path: Path, *, usage_meta: dict[str, Any] | None = None) -> AsrResult:
    """Run paraformer-realtime-v2 Recognition.call on a local WAV file."""
    require_asr_configured()
    if not wav_path.is_file() or wav_path.stat().st_size == 0:
        raise AsrError("待识别音频为空", status_code=400)

    model = settings.asr_model
    started = time.perf_counter()

    try:
        import dashscope
        from dashscope.audio.asr import Recognition, RecognitionCallback
    except ImportError as exc:
        _record_asr_usage(
            usage_meta,
            model=model,
            latency_ms=int((time.perf_counter() - started) * 1000),
            status="失败",
        )
        raise AsrError(
            "后端未安装 dashscope SDK，请在 requirements 中安装 dashscope==1.27.7",
            status_code=503,
        ) from exc

    api_key = settings.asr_api_key
    # Module-level assignment used by dashscope 1.27.x websocket stack.
    dashscope.api_key = api_key

    class _Callback(RecognitionCallback):
        def on_error(self, result) -> None:  # noqa: ARG002
            pass

    recognition = Recognition(
        model=model,
        callback=_Callback(),
        format="wav",
        sample_rate=16000,
        language_hints=["zh", "en"],
    )

    try:
        result = recognition.call(file=str(wav_path))
    except Exception as exc:  # noqa: BLE001
        logger.warning("ASR Recognition.call failed: %s", type(exc).__name__)
        _record_asr_usage(
            usage_meta,
            model=model,
            latency_ms=int((time.perf_counter() - started) * 1000),
            status="失败",
        )
        raise AsrError(f"语音识别调用失败：{exc}") from exc

    status_code = getattr(result, "status_code", None)
    err_code = getattr(result, "code", None) or ""
    err_message = getattr(result, "message", None) or ""
    request_id = getattr(result, "request_id", None)

    if status_code != HTTPStatus.OK:
        logger.warning(
            "ASR non-OK status=%s code=%s msg=%s rid=%s",
            status_code,
            err_code,
            str(err_message)[:200],
            request_id,
        )
        detail = str(err_message or err_code or f"HTTP {status_code}").strip()
        _record_asr_usage(
            usage_meta,
            model=model,
            latency_ms=int((time.perf_counter() - started) * 1000),
            status="失败",
        )
        raise AsrError(f"语音识别失败：{detail}")

    text, sentences, words = _extract_sentences_and_text(result)
    if not text:
        _record_asr_usage(
            usage_meta,
            model=model,
            latency_ms=int((time.perf_counter() - started) * 1000),
            status="失败",
        )
        raise AsrError("未识别到有效语音内容，请重新录制后重试", status_code=400)

    duration = wav_duration_ms(wav_path)
    _record_asr_usage(
        usage_meta,
        model=model,
        latency_ms=int((time.perf_counter() - started) * 1000),
        status="成功",
    )
    return AsrResult(
        text=text,
        model=model,
        request_id=str(request_id) if request_id else None,
        sentences=tuple(sentences),
        words=tuple(words),
        duration_ms=duration,
    )


def asr_error_to_http(exc: AsrError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.message)
