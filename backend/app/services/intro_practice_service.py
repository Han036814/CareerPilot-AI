"""Intro practice sessions — CRUD + P2 audio ASR / expression analysis."""

from __future__ import annotations

import json
import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.models.intro_practice import IntroPracticeSession
from app.models.user import User
from app.repositories.intro_practice_repository import IntroPracticeRepository
from app.repositories.job_repository import JobRepository
from app.repositories.resume_repository import ResumeRepository
from app.ai.intro_practice_reporter import (
    IntroPracticeReporter,
    compact_job,
    compact_resume,
)
from app.schemas.intro_practice import (
    IntroBehaviorEventsPayload,
    IntroPracticeCreate,
    IntroPracticeListResponse,
    IntroPracticeOut,
    IntroPracticeUpdate,
)
from app.schemas.intro_practice_score import (
    DEFAULT_TARGET_DURATION_MS,
    SCORING_RULES_VERSION,
    IntroPracticeScoreRequest,
    IntroScoreCompareResponse,
    IntroScoreHistoryItem,
    IntroScoreHistoryResponse,
)
from app.services.asr_service import (
    AsrError,
    asr_error_to_http,
    convert_to_wav_16k_mono,
    require_asr_configured,
    sniff_audio_kind,
    transcribe_wav_file,
    validate_audio_upload,
)
from app.services.expression_analysis_service import analyze_expression
from app.services.intro_practice_scoring import (
    IntroPracticeScorer,
    deduction_codes,
    dimension_score_map,
    normalize_transcript_for_match,
    parse_score_json,
)

logger = logging.getLogger(__name__)

# P0/P1: ready | in_progress | completed | analyzed | abandoned
# P2 adds: analyzing | transcribed | failed
# Mapping notes:
#   ready ≈ created (session created, not recorded)
#   completed ≈ recording_completed (local AV finished)
#   analyzing = ASR in flight
#   transcribed = ASR + expression persisted (full AI score still pending)
#   analyzed = reserved for later full report / score_json
#   failed = ASR/analyze failed; safe to retry
VALID_STATUSES = frozenset(
    {
        "ready",
        "in_progress",
        "completed",
        "analyzing",
        "transcribed",
        "analyzed",
        "abandoned",
        "failed",
    }
)

VALID_BEHAVIOR_TYPES = frozenset(
    {
        "looking_down",
        "repeated_looking_down",
        "head_orientation_fixed",
        "lateral_scan",
        "frequent_head_shake",
        # Phase B: gesture / natural head (scoring bonuses wired in 1.4)
        "appropriate_gesture",
        "excessive_gesture",
        "repetitive_gesture",
        "natural_head_motion",
    }
)
VALID_SEVERITIES = frozenset({"low", "medium", "high"})

ANALYZE_ALLOWED_FROM = frozenset(
    {
        "ready",
        "in_progress",
        "completed",
        "analyzing",
        "transcribed",
        "analyzed",
        "failed",
    }
)


class IntroPracticeService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = IntroPracticeRepository(db)
        self.resumes = ResumeRepository(db)
        self.jobs = JobRepository(db)

    def create(self, user: User, payload: IntroPracticeCreate) -> IntroPracticeOut:
        resume_id = payload.resume_id
        job_id = payload.job_id
        resume_title = ""
        job_title = ""
        company = ""

        if resume_id is not None:
            resume = self.resumes.get_owned(resume_id, user.id)
            if not resume:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="简历不存在或无权访问")
            resume_title = resume.title or ""

        if job_id is not None:
            job = self.jobs.get_owned(job_id, user.id)
            if not job:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="岗位不存在或无权访问")
            job_title = job.title or ""
            company = job.company_name or ""

        title = (payload.title or "").strip()
        if not title:
            if job_title:
                title = f"自我介绍训练 · {job_title}"
            elif resume_title:
                title = f"自我介绍训练 · {resume_title}"
            else:
                title = "自我介绍训练 · 自由练习"

        row = IntroPracticeSession(
            user_id=user.id,
            resume_id=resume_id,
            job_id=job_id,
            title=title[:200],
            status="ready",
            local_video_kept=0,
            is_deleted=0,
        )
        row = self.repo.add(row)
        return self._to_out(row, resume_title=resume_title, job_title=job_title, company_name=company)

    def list(self, user: User, page: int = 1, page_size: int = 10) -> IntroPracticeListResponse:
        page = max(1, page)
        page_size = min(max(page_size, 1), 50)
        rows, total = self.repo.list_owned(user.id, page, page_size)
        items = [self._to_out(r) for r in rows]
        return IntroPracticeListResponse(items=items, total=total, page=page, page_size=page_size)

    def get(self, user: User, session_id: int) -> IntroPracticeOut:
        row = self._owned(user, session_id)
        return self._to_out(row)

    def update(self, user: User, session_id: int, payload: IntroPracticeUpdate) -> IntroPracticeOut:
        """
        Client PUT whitelist: title/status/duration_ms/transcript_text/
        behavior_events_json/local_video_kept.
        Server-owned: score_json, report_json, expression_json
        (score_session / analyze_report / analyze_audio only).
        """
        row = self._owned(user, session_id)
        data = payload.model_dump(exclude_unset=True)

        # Defense in depth (schema already rejects these keys).
        banned = [k for k in ("score_json", "report_json", "expression_json") if k in data]
        if banned:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"不允许通过 PUT 修改 {'、'.join(banned)}，"
                    "请使用评分、综合报告或语音分析专用接口"
                ),
            )

        if "title" in data and data["title"] is not None:
            title = str(data["title"]).strip()
            if not title:
                raise HTTPException(status_code=400, detail="标题不能为空")
            row.title = title[:200]

        if "status" in data and data["status"] is not None:
            st = str(data["status"]).strip().lower()
            if st not in VALID_STATUSES:
                raise HTTPException(status_code=400, detail=f"非法状态：{st}")
            row.status = st

        if "duration_ms" in data:
            dur = data["duration_ms"]
            if dur is not None and (not isinstance(dur, int) or dur < 0):
                raise HTTPException(status_code=400, detail="duration_ms 必须为非负整数")
            row.duration_ms = dur

        for field in (
            "transcript_text",
            "behavior_events_json",
        ):
            if field in data:
                setattr(row, field, data[field])

        if "local_video_kept" in data and data["local_video_kept"] is not None:
            row.local_video_kept = 1 if data["local_video_kept"] else 0

        row.updated_at = datetime.now(timezone.utc)
        row = self.repo.save(row)
        return self._to_out(row)

    def delete(self, user: User, session_id: int) -> None:
        row = self._owned(user, session_id)
        row.is_deleted = 1
        row.updated_at = datetime.now(timezone.utc)
        self.repo.save(row)

    def save_behavior_events(
        self,
        user: User,
        session_id: int,
        payload: IntroBehaviorEventsPayload,
    ) -> IntroPracticeOut:
        """Replace (default) structured visual behavior timeline. No video blobs."""
        row = self._owned(user, session_id)
        if row.status == "abandoned":
            raise HTTPException(status_code=400, detail="已放弃的训练不可写入行为事件")

        prev = row.behavior_events_json
        try:
            events_out: list[dict] = []
            for ev in payload.events:
                typ = str(ev.type).strip()
                if typ not in VALID_BEHAVIOR_TYPES:
                    raise HTTPException(status_code=400, detail=f"不支持的行为类型：{typ}")
                sev = str(ev.severity or "medium").strip().lower()
                if sev not in VALID_SEVERITIES:
                    raise HTTPException(status_code=400, detail=f"非法严重程度：{sev}")
                if ev.end_ms < ev.start_ms:
                    raise HTTPException(status_code=400, detail="事件结束时间不能早于开始时间")
                duration = int(ev.duration_ms)
                if duration != int(ev.end_ms - ev.start_ms) and abs(duration - (ev.end_ms - ev.start_ms)) > 5:
                    # Allow minor rounding; still require non-negative consistent span.
                    duration = max(0, int(ev.end_ms - ev.start_ms))
                events_out.append(
                    {
                        "type": typ,
                        "start_ms": int(ev.start_ms),
                        "end_ms": int(ev.end_ms),
                        "duration_ms": duration,
                        "count": int(ev.count),
                        "severity": sev,
                        "signals": dict(ev.signals or {}),
                        "evidence_level": str(ev.evidence_level or "observed"),
                        "suggestion": (ev.suggestion or "")[:500] or None,
                    }
                )

            # Deduplicate identical type+start+end triples after replace.
            dedup: list[dict] = []
            seen: set[tuple] = set()
            for e in events_out:
                key = (e["type"], e["start_ms"], e["end_ms"], e["count"])
                if key in seen:
                    continue
                seen.add(key)
                dedup.append(e)

            coverage = None
            if payload.coverage is not None:
                coverage = {
                    "frames_total": int(payload.coverage.frames_total),
                    "valid_face_frames": int(payload.coverage.valid_face_frames),
                    "coverage_ratio": float(payload.coverage.coverage_ratio),
                    "gaze": payload.coverage.gaze
                    if isinstance(payload.coverage.gaze, dict)
                    else {
                        "available": False,
                        "reason": "no_reliable_iris_gaze",
                    },
                }
                if isinstance(payload.coverage.hands, dict):
                    coverage["hands"] = dict(payload.coverage.hands)
                if isinstance(payload.coverage.head_motion, dict):
                    coverage["head_motion"] = dict(payload.coverage.head_motion)

            if payload.replace or not prev:
                bundle = {
                    "version": int(payload.version or 1),
                    "coverage": coverage,
                    "events": dedup,
                }
            else:
                # Append path (rarely used): merge then dedupe.
                existing = self._parse_behavior_bundle(prev) or {"version": 1, "events": []}
                old_events = existing.get("events") if isinstance(existing.get("events"), list) else []
                merged_events = list(old_events) + dedup
                seen2: set[tuple] = set()
                unique: list[dict] = []
                for e in merged_events:
                    if not isinstance(e, dict):
                        continue
                    key = (e.get("type"), e.get("start_ms"), e.get("end_ms"), e.get("count"))
                    if key in seen2:
                        continue
                    seen2.add(key)
                    unique.append(e)
                bundle = {
                    "version": int(payload.version or existing.get("version") or 1),
                    "coverage": coverage or existing.get("coverage"),
                    "events": unique,
                }

            row.behavior_events_json = json.dumps(bundle, ensure_ascii=False)
            row.updated_at = datetime.now(timezone.utc)
            row = self.repo.save(row)
            return self._to_out(row)
        except HTTPException:
            # Keep previous JSON on validation errors.
            row.behavior_events_json = prev
            raise
        except Exception as exc:  # noqa: BLE001
            row.behavior_events_json = prev
            row.updated_at = datetime.now(timezone.utc)
            try:
                self.repo.save(row)
            except Exception:  # noqa: BLE001
                logger.warning("failed to restore intro behavior_events_json after error")
            raise HTTPException(status_code=502, detail="行为事件保存失败") from exc

    def clear_behavior_events(self, user: User, session_id: int) -> IntroPracticeOut:
        row = self._owned(user, session_id)
        row.behavior_events_json = None
        row.updated_at = datetime.now(timezone.utc)
        row = self.repo.save(row)
        return self._to_out(row)

    def analyze_report(self, user: User, session_id: int) -> IntroPracticeOut:
        """LLM comprehensive report (P4). Requires ASR transcript; no scoring."""
        row = self._owned(user, session_id)
        if row.status == "abandoned":
            raise HTTPException(status_code=400, detail="已放弃的训练不可生成报告")

        transcript = (row.transcript_text or "").strip()
        if not transcript:
            raise HTTPException(
                status_code=400,
                detail="尚未完成语音转写，请先进行 AI 语音分析后再生成综合报告",
            )

        prev_report = row.report_json
        prev_status = row.status
        row.status = "analyzing"
        row.updated_at = datetime.now(timezone.utc)
        self.repo.save(row)

        try:
            expression_obj, asr_obj = self._parse_expression_bundle(row.expression_json)
            behavior_bundle = self._parse_behavior_bundle(row.behavior_events_json)
            resume_info, job_info = self._resume_job_info(user, row)

            reporter = IntroPracticeReporter()
            report = reporter.generate(
                transcript=transcript,
                expression=expression_obj,
                asr=asr_obj,
                behavior_bundle=behavior_bundle,
                resume_info=resume_info,
                job_info=job_info,
                usage_meta={"user_id": user.id, "feature": "intro_analyze"},
            )
            row.report_json = json.dumps(report.model_dump(), ensure_ascii=False)
            row.status = "analyzed"
            row.updated_at = datetime.now(timezone.utc)
            row = self.repo.save(row)
            return self._to_out(row)
        except HTTPException as exc:
            # Keep previous valid report on failure.
            row.report_json = prev_report
            if prev_report:
                row.status = "analyzed" if prev_status == "analyzed" else (
                    prev_status if prev_status not in {"analyzing", "failed"} else "transcribed"
                )
            else:
                row.status = "failed"
            row.updated_at = datetime.now(timezone.utc)
            try:
                self.repo.save(row)
            except Exception:  # noqa: BLE001
                logger.warning("failed to restore intro report after analyze error")
            raise exc
        except Exception as exc:  # noqa: BLE001
            logger.warning("intro analyze_report unexpected: %s", type(exc).__name__)
            row.report_json = prev_report
            row.status = "analyzed" if prev_report else "failed"
            row.updated_at = datetime.now(timezone.utc)
            try:
                self.repo.save(row)
            except Exception:  # noqa: BLE001
                logger.warning("failed to persist intro analyze_report failure state")
            raise HTTPException(status_code=502, detail="综合分析失败，请稍后重试") from exc

    def score_session(
        self,
        user: User,
        session_id: int,
        payload: IntroPracticeScoreRequest | None = None,
        *,
        llm_semantic: dict | None = None,
    ) -> IntroPracticeOut:
        """P5 100-point scoring → score_json. Keeps prior score_json on failure."""
        row = self._owned(user, session_id)
        if row.status == "abandoned":
            raise HTTPException(status_code=400, detail="已放弃的训练不可评分")

        transcript = (row.transcript_text or "").strip()
        if not transcript:
            raise HTTPException(
                status_code=400,
                detail="尚未完成语音转写，请先进行 AI 语音分析后再评分",
            )

        target = None
        if payload and payload.target_duration_ms is not None:
            target = int(payload.target_duration_ms)
        else:
            prev_score = parse_score_json(row.score_json)
            if prev_score and isinstance(prev_score.meta, dict):
                try:
                    if prev_score.meta.get("target_duration_ms") is not None:
                        target = int(prev_score.meta["target_duration_ms"])
                except (TypeError, ValueError):
                    target = None
        if target is None:
            target = DEFAULT_TARGET_DURATION_MS

        prev_score_raw = row.score_json
        prev_status = row.status
        row.status = "analyzing"
        row.updated_at = datetime.now(timezone.utc)
        self.repo.save(row)

        try:
            expression_obj, asr_obj = self._parse_expression_bundle(row.expression_json)
            behavior_bundle = self._parse_behavior_bundle(row.behavior_events_json)
            report_obj = self._parse_report_bundle(row.report_json)
            resume_info, job_info = self._resume_job_info(user, row)

            scorer = IntroPracticeScorer()
            score = scorer.score(
                transcript=transcript,
                expression=expression_obj,
                asr=asr_obj,
                behavior_bundle=behavior_bundle,
                resume_info=resume_info,
                job_info=job_info,
                duration_ms=row.duration_ms,
                target_duration_ms=target,
                report=report_obj,
                llm_semantic=llm_semantic,
                usage_meta={"user_id": user.id, "feature": "intro_score"},
            )
            row.score_json = json.dumps(score.model_dump(), ensure_ascii=False)
            row.status = "analyzed"
            row.updated_at = datetime.now(timezone.utc)
            row = self.repo.save(row)
            return self._to_out(row)
        except HTTPException as exc:
            row.score_json = prev_score_raw
            row.status = self._restore_status_after_score_failure(prev_status, prev_score_raw)
            row.updated_at = datetime.now(timezone.utc)
            try:
                self.repo.save(row)
            except Exception:  # noqa: BLE001
                logger.warning("failed to restore intro score_json after score error")
            raise exc
        except Exception as exc:  # noqa: BLE001
            logger.warning("intro score_session unexpected: %s", type(exc).__name__)
            row.score_json = prev_score_raw
            row.status = self._restore_status_after_score_failure(prev_status, prev_score_raw)
            row.updated_at = datetime.now(timezone.utc)
            try:
                self.repo.save(row)
            except Exception:  # noqa: BLE001
                logger.warning("failed to persist intro score failure state")
            raise HTTPException(status_code=502, detail="百分制评分失败，请稍后重试") from exc

    @staticmethod
    def _restore_status_after_score_failure(prev_status: str, prev_score_raw: str | None) -> str:
        if prev_score_raw:
            if prev_status in {"analyzed", "analyzing"}:
                return "analyzed"
            return prev_status if prev_status != "analyzing" else "analyzed"
        if prev_status in {"analyzing", "failed"}:
            return "failed"
        return prev_status

    def score_history(self, user: User, limit: int = 30) -> IntroScoreHistoryResponse:
        from app.services.intro_practice_scoring import is_trend_eligible

        rows = self.repo.list_scored_owned(user.id, limit=limit)
        items: list[IntroScoreHistoryItem] = []
        for row in rows:
            parsed = parse_score_json(row.score_json)
            if not parsed:
                continue
            validity = parsed.meta.get("validity") if isinstance(parsed.meta, dict) else None
            validity_status = (
                str(validity.get("status")) if isinstance(validity, dict) and validity.get("status") else None
            )
            # P5.3: same rules_version + trend-eligible (exclude invalid / insufficient).
            comparable = is_trend_eligible(parsed)
            items.append(
                IntroScoreHistoryItem(
                    id=row.id,
                    title=row.title,
                    created_at=row.created_at,
                    overall_score=parsed.overall_score,
                    score_mode=parsed.score_mode,
                    rules_version=parsed.rules_version,
                    coverage_ratio=parsed.coverage.ratio,
                    assessable_dimensions=parsed.coverage.assessable_dimensions,
                    raw_score=parsed.raw_score,
                    raw_max=parsed.raw_max,
                    dimensions=dimension_score_map(parsed),
                    comparable=comparable,
                    validity_status=validity_status,
                )
            )
        return IntroScoreHistoryResponse(items=items, total=len(items))

    def score_compare(self, user: User, session_id: int) -> IntroScoreCompareResponse:
        row = self._owned(user, session_id)
        current = parse_score_json(row.score_json)
        history = self.score_history(user, limit=30)

        if not current:
            return IntroScoreCompareResponse(
                current_id=session_id,
                comparable=False,
                reason="当前训练尚未评分",
                history=history.items,
            )

        # Previous scored session with same rules_version, older than current.
        # Tie-break equal created_at by smaller id (MySQL datetime can collide within a second).
        previous_row = None
        previous = None
        for other in self.repo.list_scored_owned(user.id, limit=50):
            if other.id == row.id:
                continue
            if other.created_at is not None and row.created_at is not None:
                if other.created_at > row.created_at:
                    continue
                if other.created_at == row.created_at and other.id >= row.id:
                    continue
            elif other.id >= row.id:
                continue
            parsed = parse_score_json(other.score_json)
            if not parsed:
                continue
            if parsed.rules_version != current.rules_version:
                continue
            # Skip invalid / insufficient — not comparable percentage records.
            if parsed.score_mode in {"invalid", "insufficient"}:
                continue
            previous_row = other
            previous = parsed
            break

        if current.score_mode in {"invalid", "insufficient"}:
            return IntroScoreCompareResponse(
                current_id=session_id,
                comparable=False,
                reason="当前练习未通过有效性门禁或数据不足，不参与百分制对比",
                current_score=None if current.score_mode == "invalid" else current.overall_score,
                score_mode_current=current.score_mode,
                rules_version=current.rules_version,
                history=history.items,
            )

        if not previous or not previous_row:
            return IntroScoreCompareResponse(
                current_id=session_id,
                comparable=False,
                reason="暂无同评分版本的历史成绩可对比",
                current_score=current.overall_score,
                score_mode_current=current.score_mode,
                rules_version=current.rules_version,
                history=history.items,
            )

        # Coverage mismatch: still compare assessable overlapping dims, flag clearly.
        coverage_note = None
        if current.score_mode != previous.score_mode or (
            current.coverage.assessable_dimensions != previous.coverage.assessable_dimensions
        ):
            coverage_note = "两侧评分覆盖率或折算模式不同，维度对比仅含双方均可评估项"

        cur_codes = deduction_codes(current)
        prev_codes = deduction_codes(previous)
        dim_deltas: dict[str, float | None] = {}
        for key in current.dimensions:
            c = current.dimensions[key]
            p = previous.dimensions.get(key)
            if c and p and c.assessable and p.assessable:
                dim_deltas[key] = round(float(c.score) - float(p.score), 2)
            else:
                dim_deltas[key] = None

        return IntroScoreCompareResponse(
            current_id=session_id,
            previous_id=previous_row.id,
            comparable=True,
            reason=coverage_note,
            current_score=current.overall_score,
            previous_score=previous.overall_score,
            score_delta=round(float(current.overall_score) - float(previous.overall_score), 2),
            score_mode_current=current.score_mode,
            score_mode_previous=previous.score_mode,
            rules_version=current.rules_version,
            dimension_deltas=dim_deltas,
            repeated_codes=sorted(cur_codes & prev_codes),
            improved_codes=sorted(prev_codes - cur_codes),
            new_codes=sorted(cur_codes - prev_codes),
            history=history.items,
        )

    def _resume_job_info(self, user: User, row: IntroPracticeSession) -> tuple[dict, dict]:
        resume_info: dict = {"available": False}
        if row.resume_id:
            resume = self.resumes.get_owned(row.resume_id, user.id)
            if resume:
                structured = None
                if resume.structured_json:
                    try:
                        structured = json.loads(resume.structured_json)
                    except Exception:  # noqa: BLE001
                        structured = None
                resume_info = compact_resume(
                    structured if isinstance(structured, dict) else None,
                    resume.title or "",
                )

        job_info: dict = {"available": False}
        if row.job_id:
            job = self.jobs.get_owned(row.job_id, user.id)
            if job:
                job_info = compact_job(job)
        return resume_info, job_info

    async def analyze_audio(self, user: User, session_id: int, file: UploadFile) -> IntroPracticeOut:
        """Upload audio only → ASR + expression analysis. Never accepts/stores video blobs."""
        require_asr_configured()
        row = self._owned(user, session_id)
        if row.status == "abandoned":
            raise HTTPException(status_code=400, detail="已放弃的训练不可分析")
        if row.status not in ANALYZE_ALLOWED_FROM:
            raise HTTPException(status_code=400, detail=f"当前状态不可分析：{row.status}")

        raw = await file.read()
        filename = file.filename or "intro.webm"
        content_type = file.content_type
        validate_audio_upload(data=raw, filename=filename, content_type=content_type)

        prev_transcript = row.transcript_text
        prev_expression = row.expression_json
        prev_duration = row.duration_ms
        prev_status = row.status

        row.status = "analyzing"
        row.updated_at = datetime.now(timezone.utc)
        self.repo.save(row)

        tmp_dir: Path | None = None
        src_path: Path | None = None
        wav_path: Path | None = None
        try:
            tmp_dir = Path(tempfile.mkdtemp(prefix="cp_intro_asr_"))
            kind = sniff_audio_kind(raw, filename, content_type)
            ext = Path(filename).suffix.lower() or (".wav" if kind == "wav" else ".webm")
            if ext not in {".webm", ".ogg", ".wav", ".mp3", ".m4a", ".aac", ".opus", ".mp4"}:
                ext = ".webm"
            src_path = tmp_dir / f"upload{ext}"
            wav_path = tmp_dir / "intro_16k_mono.wav"
            src_path.write_bytes(raw)

            try:
                convert_to_wav_16k_mono(src_path, wav_path)
                asr = transcribe_wav_file(
                    wav_path,
                    usage_meta={"user_id": user.id, "feature": "asr"},
                )
            except AsrError as exc:
                # Do not write fake transcript / expression on failure.
                row.status = "failed"
                row.transcript_text = prev_transcript
                row.expression_json = prev_expression
                row.duration_ms = prev_duration
                row.updated_at = datetime.now(timezone.utc)
                self.repo.save(row)
                raise asr_error_to_http(exc) from exc

            try:
                expr = analyze_expression(
                    text=asr.text,
                    duration_ms=asr.duration_ms,
                    sentences=list(asr.sentences),
                    words=list(asr.words),
                    source="asr",
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("intro expression analysis failed: %s", type(exc).__name__)
                row.status = "failed"
                row.transcript_text = prev_transcript
                row.expression_json = prev_expression
                row.duration_ms = prev_duration
                row.updated_at = datetime.now(timezone.utc)
                self.repo.save(row)
                raise HTTPException(
                    status_code=502,
                    detail="语音表达分析失败，请稍后重试",
                ) from exc

            # Preserve ASR sentence/word timestamps inside expression_json (no DDL).
            # P5.3.2: audio duration lives only in expression_json; never overwrite
            # row.duration_ms (MediaRecorder recording duration from client PUT).
            stored = {
                **expr,
                # Explicit audio field; keep duration_ms as audio for legacy readers.
                "audio_duration_ms": asr.duration_ms,
                "duration_ms": asr.duration_ms,
                "duration_kind": "audio",
                "asr": {
                    "text": asr.text,
                    "sentences": list(asr.sentences),
                    "words": list(asr.words),
                    "duration_ms": asr.duration_ms,
                    "model": asr.model,
                    "request_id": asr.request_id,
                },
            }

            row.transcript_text = asr.text
            row.expression_json = json.dumps(stored, ensure_ascii=False)
            # Intentionally do NOT assign row.duration_ms from asr.duration_ms.
            # P5.3.4: invalidate stale score when transcript content changes.
            prev_norm = normalize_transcript_for_match(prev_transcript)
            new_norm = normalize_transcript_for_match(asr.text)
            if prev_norm != new_norm:
                row.score_json = None
            row.status = "transcribed"
            row.updated_at = datetime.now(timezone.utc)
            row = self.repo.save(row)
            return self._to_out(row)
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("intro analyze_audio unexpected error: %s", type(exc).__name__)
            row.status = "failed" if prev_status != "transcribed" else prev_status
            if row.status == "failed":
                row.transcript_text = prev_transcript
                row.expression_json = prev_expression
                row.duration_ms = prev_duration
            row.updated_at = datetime.now(timezone.utc)
            try:
                self.repo.save(row)
            except Exception:  # noqa: BLE001
                logger.warning("failed to persist intro analyze failure state")
            raise HTTPException(status_code=502, detail="语音分析失败，请稍后重试") from exc
        finally:
            for p in (src_path, wav_path):
                if p is None:
                    continue
                try:
                    if p.exists():
                        p.unlink()
                except OSError:
                    logger.warning("failed to remove temp intro audio file %s", p)
            if tmp_dir is not None:
                try:
                    tmp_dir.rmdir()
                except OSError:
                    try:
                        for child in tmp_dir.iterdir():
                            child.unlink(missing_ok=True)
                        tmp_dir.rmdir()
                    except OSError:
                        logger.warning("failed to remove temp intro audio dir %s", tmp_dir)

    def _owned(self, user: User, session_id: int) -> IntroPracticeSession:
        row = self.repo.get_owned(session_id, user.id)
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="训练记录不存在或无权访问")
        return row

    def _to_out(
        self,
        row: IntroPracticeSession,
        *,
        resume_title: str | None = None,
        job_title: str | None = None,
        company_name: str | None = None,
    ) -> IntroPracticeOut:
        r_title = resume_title if resume_title is not None else ""
        j_title = job_title if job_title is not None else ""
        company = company_name if company_name is not None else ""

        if resume_title is None and row.resume_id:
            resume = self.resumes.get_owned(row.resume_id, row.user_id)
            r_title = (resume.title if resume else "") or ""
        if job_title is None and row.job_id:
            job = self.jobs.get_owned(row.job_id, row.user_id)
            if job:
                j_title = job.title or ""
                company = job.company_name or ""

        score_obj = parse_score_json(row.score_json)
        overall = None
        if score_obj is not None:
            # P5.3: invalid attempts must not surface as a normal percentage.
            if score_obj.score_mode == "invalid":
                overall = None
            else:
                overall = float(score_obj.overall_score)
        else:
            overall = self._parse_overall_score(row.score_json)
        report_obj = self._parse_report_bundle(row.report_json)
        analysis_ready = bool(report_obj) or bool(row.score_json and str(row.score_json).strip())
        expression_obj, asr_obj = self._parse_expression_bundle(row.expression_json)
        expression_ready = bool(expression_obj) or bool(row.transcript_text and str(row.transcript_text).strip())
        behavior_obj = self._parse_behavior_bundle(row.behavior_events_json)

        return IntroPracticeOut(
            id=row.id,
            resume_id=row.resume_id,
            job_id=row.job_id,
            title=row.title,
            status=row.status,
            duration_ms=row.duration_ms,
            transcript_text=row.transcript_text,
            expression_json=row.expression_json,
            behavior_events_json=row.behavior_events_json,
            score_json=row.score_json,
            report_json=row.report_json,
            local_video_kept=bool(row.local_video_kept),
            resume_title=r_title,
            job_title=j_title,
            company_name=company,
            overall_score=overall,
            analysis_ready=analysis_ready,
            expression_ready=expression_ready,
            expression=expression_obj,
            asr=asr_obj,
            behavior=behavior_obj,
            report=report_obj,
            score=score_obj.model_dump() if score_obj else None,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    @staticmethod
    def _parse_overall_score(raw: str | None) -> float | None:
        if not raw or not str(raw).strip():
            return None
        try:
            data = json.loads(raw)
        except Exception:  # noqa: BLE001
            return None
        if not isinstance(data, dict):
            return None
        try:
            val = data.get("overall_score")
            if val is None:
                val = data.get("total_score")
            if val is None:
                return None
            return float(val)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _parse_expression_bundle(
        raw: str | None,
    ) -> tuple[dict | None, dict | None]:
        if not raw or not str(raw).strip():
            return None, None
        try:
            data = json.loads(raw)
        except Exception:  # noqa: BLE001
            return None, None
        if not isinstance(data, dict):
            return None, None
        asr = data.get("asr")
        asr_obj = asr if isinstance(asr, dict) else None
        expr = {k: v for k, v in data.items() if k != "asr"}
        return (expr or None), asr_obj

    @staticmethod
    def _parse_behavior_bundle(raw: str | None) -> dict | None:
        if not raw or not str(raw).strip():
            return None
        try:
            data = json.loads(raw)
        except Exception:  # noqa: BLE001
            return None
        if not isinstance(data, dict):
            return None
        events = data.get("events")
        if events is not None and not isinstance(events, list):
            return None
        return data

    @staticmethod
    def _parse_report_bundle(raw: str | None) -> dict | None:
        if not raw or not str(raw).strip():
            return None
        try:
            data = json.loads(raw)
        except Exception:  # noqa: BLE001
            return None
        if not isinstance(data, dict):
            return None
        # Minimal shape check — full validation happens at write time.
        if "overall_summary" not in data and "content_analysis" not in data:
            return None
        return data
