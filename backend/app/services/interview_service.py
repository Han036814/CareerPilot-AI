from __future__ import annotations

import json
import logging
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.ai.interview_evaluator import InterviewEvaluator
from app.models.interview import MockInterview, MockInterviewQuestion
from app.models.user import User
from app.repositories.interview_repository import InterviewRepository
from app.repositories.job_repository import JobRepository
from app.repositories.resume_repository import ResumeRepository
from app.schemas.interview import (
    DIFFICULTIES,
    INTERVIEW_TYPES,
    AnswerSubmit,
    BehaviorReport,
    BehaviorSaveRequest,
    InterviewCreate,
    InterviewDetail,
    InterviewListResponse,
    InterviewOut,
    InterviewReport,
    QuestionOut,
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
from app.services.behavior_analysis_service import (
    aggregate_behavior_reports,
    merge_behavior_json,
    normalize_behavior_metric,
    parse_behavior_json,
)
from app.services.expression_analysis_service import (
    aggregate_expression_reports,
    analyze_expression,
    count_fillers,
    fillers_ranking,
    parse_expression_json,
    speech_rate_label,
)
from app.services.interview_question_generator import generate_questions
from app.services.job_service import to_job_out
from app.services.resume_service import _loads_content

logger = logging.getLogger(__name__)


DISCLAIMER = (
    "若已配置 LLM_API_KEY，面试题与评价将优先使用阿里云百炼大模型；"
    "否则回退规则引擎。结果会标注来源。"
)


class InterviewService:
    def __init__(self, db: Session):
        self.repo = InterviewRepository(db)
        self.resumes = ResumeRepository(db)
        self.jobs = JobRepository(db)
        self.evaluator = InterviewEvaluator()

    def create(self, user: User, payload: InterviewCreate) -> InterviewDetail:
        if payload.interview_type not in INTERVIEW_TYPES:
            raise HTTPException(status_code=400, detail="无效的面试类型")
        if payload.difficulty not in DIFFICULTIES:
            raise HTTPException(status_code=400, detail="无效的面试难度")
        resume = self.resumes.get_owned(payload.resume_id, user.id)
        if not resume:
            raise HTTPException(status_code=404, detail="简历不存在或无权访问")
        job_row = self.jobs.get_owned(payload.job_id, user.id)
        if not job_row:
            raise HTTPException(status_code=404, detail="岗位不存在或无权访问")

        content = _loads_content(resume.structured_json)
        job = to_job_out(job_row)
        questions = generate_questions(
            content, job, payload.interview_type, payload.difficulty, payload.question_count
        )
        title = payload.title or f"{payload.interview_type} · {job.title}"
        q_source = (
            "llm_generated"
            if questions and all(q.question_source == "llm_generated" for q in questions)
            else (
                "mixed"
                if any(q.question_source == "llm_generated" for q in questions)
                else "rule_generated"
            )
        )

        row = MockInterview(
            user_id=user.id,
            resume_id=resume.id,
            job_id=job.id,
            title=title,
            interview_type=payload.interview_type,
            difficulty=payload.difficulty,
            question_count=len(questions),
            status="ready",
            evaluation_status="pending",
            resume_snapshot_json=json.dumps(
                {"resume_id": resume.id, "title": resume.title, "content": content.model_dump(mode="json")},
                ensure_ascii=False,
            ),
            job_snapshot_json=json.dumps(job.model_dump(mode="json"), ensure_ascii=False),
            question_source=q_source,
        )
        row = self.repo.add(row)
        q_rows = [
            MockInterviewQuestion(
                interview_id=row.id,
                user_id=user.id,
                sort_order=q.sort_order,
                question_type=q.question_type,
                difficulty=q.difficulty,
                question_source=q.question_source,
                content=q.content,
                basis=q.basis,
            )
            for q in questions
        ]
        self.repo.add_questions(q_rows)
        return self.get(user, row.id)

    def list(self, user: User, page: int = 1, page_size: int = 10) -> InterviewListResponse:
        page = max(page, 1)
        page_size = min(max(page_size, 1), 50)
        rows, total = self.repo.list_owned(user.id, page, page_size)
        items = [self._to_out(r) for r in rows]
        return InterviewListResponse(items=items, total=total, page=page, page_size=page_size)

    def get(self, user: User, interview_id: int) -> InterviewDetail:
        row = self._owned(user, interview_id)
        qs = self.repo.list_questions(row.id, user.id)
        out = self._to_out(row)
        evaluation = None
        if row.evaluation_json:
            try:
                evaluation = json.loads(row.evaluation_json)
            except Exception:  # noqa: BLE001
                evaluation = None
        if evaluation and isinstance(evaluation, dict):
            eval_msg = str(
                evaluation.get("disclaimer")
                or evaluation.get("summary")
                or self.evaluator.status_message()
            )
        else:
            eval_msg = self.evaluator.status_message()
        return InterviewDetail(
            **out.model_dump(),
            questions=[self._q_out(q) for q in qs],
            disclaimer=DISCLAIMER,
            evaluation=evaluation,
            evaluation_message=eval_msg,
        )

    def start(self, user: User, interview_id: int) -> InterviewDetail:
        row = self._owned(user, interview_id)
        if row.status in ("submitted",):
            raise HTTPException(status_code=400, detail="已提交的面试不可重新开始")
        if row.status == "ready":
            row.status = "in_progress"
            row.started_at = datetime.now(timezone.utc)
        elif row.status == "paused":
            row.status = "in_progress"
        self.repo.save(row)
        return self.get(user, interview_id)

    def pause(self, user: User, interview_id: int, behavior: BehaviorSaveRequest | None = None) -> InterviewDetail:
        row = self._owned(user, interview_id)
        if row.status != "in_progress":
            raise HTTPException(status_code=400, detail="仅进行中的面试可以暂停")
        if behavior is not None:
            self._save_question_behavior(user, interview_id, behavior.question_id, behavior.behavior)
        row.status = "paused"
        self.repo.save(row)
        return self.get(user, interview_id)

    def save_behavior(self, user: User, interview_id: int, payload: BehaviorSaveRequest) -> InterviewDetail:
        row = self._owned(user, interview_id)
        if row.status not in ("ready", "in_progress", "paused"):
            raise HTTPException(status_code=400, detail="当前面试状态不可保存行为数据")
        self._save_question_behavior(user, interview_id, payload.question_id, payload.behavior)
        return self.get(user, interview_id)

    def answer(self, user: User, interview_id: int, payload: AnswerSubmit) -> InterviewDetail:
        row = self._owned(user, interview_id)
        if row.status not in ("ready", "in_progress", "paused"):
            raise HTTPException(status_code=400, detail="当前面试状态不可作答")
        q = self.repo.get_question_owned(payload.question_id, interview_id, user.id)
        if not q:
            raise HTTPException(status_code=404, detail="题目不存在或无权访问")
        if row.status == "ready":
            row.status = "in_progress"
            row.started_at = row.started_at or datetime.now(timezone.utc)
            self.repo.save(row)
        q.answer_text = payload.answer_text
        q.answered_at = datetime.now(timezone.utc)
        if payload.behavior is not None:
            self._apply_behavior_to_question(q, payload.behavior, index=q.sort_order)
        # Keyboard / edited text: never invent rate/pause; refresh fillers only.
        try:
            prev = parse_expression_json(q.expression_json)
            if prev and prev.get("source") == "asr":
                counts = count_fillers(payload.answer_text or "")
                total_fillers = sum(counts.values())
                duration_ms = prev.get("duration_ms")
                per_min = None
                if isinstance(duration_ms, int) and duration_ms > 0:
                    per_min = round(total_fillers / (duration_ms / 60000.0), 2)
                refreshed = dict(prev)
                refreshed["fillers"] = {
                    "total": total_fillers,
                    "per_minute": per_min,
                    "counts": counts,
                    "ranking": fillers_ranking(counts),
                }
                # Keep frozen ASR rate/pause; label unchanged.
                if refreshed.get("speech_rate_cpm") is not None:
                    refreshed["speech_rate_label"] = speech_rate_label(
                        float(refreshed["speech_rate_cpm"])
                    )
                q.expression_json = json.dumps(refreshed, ensure_ascii=False)
            else:
                kb = analyze_expression(
                    text=payload.answer_text or "",
                    duration_ms=None,
                    source="keyboard_text",
                )
                q.expression_json = json.dumps(kb, ensure_ascii=False)
        except Exception:  # noqa: BLE001
            logger.warning("expression analysis on text answer failed; leaving prior expression_json")
        self.repo.save_question(q)
        return self.get(user, interview_id)

    async def answer_from_audio(
        self,
        user: User,
        interview_id: int,
        question_id: int,
        file: UploadFile,
    ) -> InterviewDetail:
        """Transcribe uploaded audio into answer_text. On failure, leave previous answer intact."""
        require_asr_configured()
        row = self._owned(user, interview_id)
        if row.status not in ("ready", "in_progress", "paused"):
            raise HTTPException(status_code=400, detail="当前面试状态不可作答")
        q = self.repo.get_question_owned(question_id, interview_id, user.id)
        if not q:
            raise HTTPException(status_code=404, detail="题目不存在或无权访问")

        raw = await file.read()
        filename = file.filename or "answer.webm"
        content_type = file.content_type
        validate_audio_upload(data=raw, filename=filename, content_type=content_type)

        tmp_dir: Path | None = None
        src_path: Path | None = None
        wav_path: Path | None = None
        try:
            tmp_dir = Path(tempfile.mkdtemp(prefix="cp_asr_"))
            kind = sniff_audio_kind(raw, filename, content_type)
            ext = Path(filename).suffix.lower() or (".wav" if kind == "wav" else ".webm")
            if ext not in {".webm", ".ogg", ".wav", ".mp3", ".m4a", ".aac", ".opus", ".mp4"}:
                ext = ".webm"
            src_path = tmp_dir / f"upload{ext}"
            wav_path = tmp_dir / "answer_16k_mono.wav"
            src_path.write_bytes(raw)

            try:
                convert_to_wav_16k_mono(src_path, wav_path)
                asr = transcribe_wav_file(
                    wav_path,
                    usage_meta={"user_id": user.id, "feature": "asr"},
                )
            except AsrError as exc:
                # Do not overwrite existing answer_text on ASR failure.
                raise asr_error_to_http(exc) from exc

            if row.status == "ready":
                row.status = "in_progress"
                row.started_at = row.started_at or datetime.now(timezone.utc)
                self.repo.save(row)

            q.answer_text = asr.text
            q.answered_at = datetime.now(timezone.utc)
            # Expression analysis must not block Phase-1 answer save.
            try:
                expr = analyze_expression(
                    text=asr.text,
                    duration_ms=asr.duration_ms,
                    sentences=list(asr.sentences),
                    words=list(asr.words),
                    source="asr",
                )
                q.expression_json = json.dumps(expr, ensure_ascii=False)
            except Exception:  # noqa: BLE001
                logger.warning("expression analysis after ASR failed; answer_text still saved")
            self.repo.save_question(q)
            return self.get(user, interview_id)
        finally:
            for p in (src_path, wav_path):
                if p is None:
                    continue
                try:
                    if p.exists():
                        p.unlink()
                except OSError:
                    logger.warning("failed to remove temp audio file %s", p)
            if tmp_dir is not None:
                try:
                    tmp_dir.rmdir()
                except OSError:
                    # Directory may still hold unexpected files; best-effort cleanup.
                    try:
                        for child in tmp_dir.iterdir():
                            child.unlink(missing_ok=True)
                        tmp_dir.rmdir()
                    except OSError:
                        logger.warning("failed to remove temp audio dir %s", tmp_dir)

    def submit(self, user: User, interview_id: int, behavior=None) -> InterviewDetail:
        row = self._owned(user, interview_id)
        if row.status == "submitted":
            return self.get(user, interview_id)
        qs = self.repo.list_questions(row.id, user.id)
        # Persist last snapshots from submit payload before aggregating from DB.
        if behavior is not None:
            self._persist_behavior_report(qs, behavior)
            qs = self.repo.list_questions(row.id, user.id)
        row.status = "submitted"
        row.submitted_at = datetime.now(timezone.utc)
        # Auto evaluation on submit so report always has content
        payload = [
            {
                "question_text": q.content,
                "answer_text": q.answer_text or "",
                "category": q.question_type or "general",
                "expression": parse_expression_json(q.expression_json),
            }
            for q in qs
        ]
        expression = self._build_expression_aggregate(qs)
        behavior_agg = self._build_behavior_aggregate(qs)
        evaluation = self.evaluator.evaluate(
            payload,
            behavior=behavior_agg,
            expression=expression,
            usage_meta={"user_id": user.id, "feature": "interview_evaluate"},
        )
        row.evaluation_status = evaluation.get("evaluation_status", "rule_evaluated")
        row.evaluation_json = json.dumps(evaluation, ensure_ascii=False)
        self.repo.save(row)
        return self.get(user, interview_id)

    def report(self, user: User, interview_id: int) -> InterviewReport:
        detail = self.get(user, interview_id)
        completed = sum(1 for q in detail.questions if (q.answer_text or "").strip())
        unanswered = len(detail.questions) - completed
        suggestions = [
            "请基于真实经历完善未回答题目。",
            "评价来源见 evaluation.provider / model 字段（llm 或 rule-engine）。",
        ]
        if unanswered:
            suggestions.insert(0, f"仍有 {unanswered} 道题未作答。")
        if isinstance(detail.evaluation, dict):
            suggestions = list(detail.evaluation.get("suggestions") or suggestions)
        return InterviewReport(
            interview=detail,
            completed_questions=completed,
            unanswered_questions=unanswered,
            evaluation_status=detail.evaluation_status,
            evaluation_message=detail.evaluation_message,
            suggestions=suggestions,
        )

    def evaluate(self, user: User, interview_id: int) -> InterviewDetail:
        """Evaluate answers via LLM when configured, else rules.

        Behavior is always restored from per-question behavior_json (Phase 3.0/3.1).
        """
        row = self._owned(user, interview_id)
        qs = self.repo.list_questions(row.id, user.id)
        payload = [
            {
                "question_text": q.content,
                "answer_text": q.answer_text or "",
                "category": q.question_type or "general",
                "expression": parse_expression_json(q.expression_json),
            }
            for q in qs
        ]
        expression = self._build_expression_aggregate(qs)
        behavior_agg = self._build_behavior_aggregate(qs)
        evaluation = self.evaluator.evaluate(
            payload,
            behavior=behavior_agg,
            expression=expression,
            usage_meta={"user_id": user.id, "feature": "interview_evaluate"},
        )
        row.evaluation_status = evaluation.get("evaluation_status", "rule_evaluated")
        row.evaluation_json = json.dumps(evaluation, ensure_ascii=False)
        if row.status != "submitted":
            row.status = "submitted"
            row.submitted_at = row.submitted_at or datetime.now(timezone.utc)
        self.repo.save(row)
        return self.get(user, interview_id)

    @staticmethod
    def _build_expression_aggregate(qs) -> dict | None:
        metrics: list[dict] = []
        for q in qs:
            data = parse_expression_json(getattr(q, "expression_json", None))
            if not data:
                continue
            row = dict(data)
            row["index"] = int(getattr(q, "sort_order", 0) or 0)
            row["question_id"] = int(getattr(q, "id", 0) or 0)
            metrics.append(row)
        if not metrics:
            return None
        return aggregate_expression_reports(metrics)

    @staticmethod
    def _build_behavior_aggregate(qs) -> dict | None:
        metrics: list[dict] = []
        for q in qs:
            data = parse_behavior_json(getattr(q, "behavior_json", None))
            if not data:
                continue
            row = dict(data)
            row["index"] = int(getattr(q, "sort_order", 0) or 0)
            row["question_id"] = int(getattr(q, "id", 0) or 0)
            metrics.append(row)
        if not metrics:
            return None
        return aggregate_behavior_reports(metrics)

    def _save_question_behavior(
        self,
        user: User,
        interview_id: int,
        question_id: int,
        behavior: Any,
    ) -> None:
        q = self.repo.get_question_owned(question_id, interview_id, user.id)
        if not q:
            raise HTTPException(status_code=404, detail="题目不存在或无权访问")
        if self._apply_behavior_to_question(q, behavior, index=q.sort_order):
            self.repo.save_question(q)

    def _persist_behavior_report(self, qs, behavior: Any) -> None:
        """Write BehaviorReport / dict questions into per-question behavior_json."""
        data = behavior.model_dump() if hasattr(behavior, "model_dump") else behavior
        if not isinstance(data, dict):
            return
        by_index: dict[int, Any] = {}
        by_qid: dict[int, Any] = {}
        for item in data.get("questions") or []:
            if hasattr(item, "model_dump"):
                item = item.model_dump()
            if not isinstance(item, dict):
                continue
            qid = item.get("question_id")
            idx = item.get("index")
            try:
                if qid is not None:
                    by_qid[int(qid)] = item
            except (TypeError, ValueError):
                pass
            try:
                if idx is not None:
                    by_index[int(idx)] = item
            except (TypeError, ValueError):
                pass
        for q in qs:
            incoming = by_qid.get(int(q.id)) or by_index.get(int(q.sort_order))
            if incoming is None:
                continue
            if "camera_on" not in incoming and data.get("camera_on") is not None:
                incoming = {**incoming, "camera_on": bool(data.get("camera_on"))}
            if self._apply_behavior_to_question(q, incoming, index=q.sort_order):
                self.repo.save_question(q)

    @staticmethod
    def _apply_behavior_to_question(q: MockInterviewQuestion, incoming: Any, *, index: int) -> bool:
        """Merge incoming snapshot into q.behavior_json. Returns True if changed."""
        if incoming is None:
            return False
        if hasattr(incoming, "model_dump"):
            incoming = incoming.model_dump()
        norm = normalize_behavior_metric(incoming, index=index, question_id=int(q.id))
        merged = merge_behavior_json(getattr(q, "behavior_json", None), norm)
        if merged is None:
            return False
        q.behavior_json = merged
        return True

    def _owned(self, user: User, interview_id: int) -> MockInterview:
        row = self.repo.get_owned(interview_id, user.id)
        if not row:
            raise HTTPException(status_code=404, detail="面试记录不存在或无权访问")
        return row

    def _to_out(self, row: MockInterview) -> InterviewOut:
        resume_title = ""
        job_title = ""
        company = ""
        try:
            resume_title = json.loads(row.resume_snapshot_json or "{}").get("title", "")
        except Exception:  # noqa: BLE001
            pass
        try:
            snap = json.loads(row.job_snapshot_json or "{}")
            job_title = snap.get("title", "")
            company = snap.get("company_name", "")
        except Exception:  # noqa: BLE001
            pass
        answered = self.repo.count_answers(row.id, row.user_id)
        return InterviewOut(
            id=row.id,
            resume_id=row.resume_id,
            job_id=row.job_id,
            title=row.title,
            interview_type=row.interview_type,
            difficulty=row.difficulty,
            question_count=row.question_count,
            status=row.status,
            evaluation_status=row.evaluation_status,
            question_source=row.question_source,
            started_at=row.started_at,
            submitted_at=row.submitted_at,
            created_at=row.created_at,
            updated_at=row.updated_at,
            resume_title=resume_title,
            job_title=job_title,
            company_name=company,
            answered_count=answered,
        )

    @staticmethod
    def _q_out(q: MockInterviewQuestion) -> QuestionOut:
        return QuestionOut(
            id=q.id,
            sort_order=q.sort_order,
            question_type=q.question_type,
            difficulty=q.difficulty,
            question_source=q.question_source,
            content=q.content,
            basis=q.basis,
            answer_text=q.answer_text,
            answered_at=q.answered_at,
            expression=parse_expression_json(getattr(q, "expression_json", None)),
            behavior=parse_behavior_json(getattr(q, "behavior_json", None)),
        )
