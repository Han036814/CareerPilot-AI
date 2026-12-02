from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import HTTPException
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
    InterviewCreate,
    InterviewDetail,
    InterviewListResponse,
    InterviewOut,
    InterviewReport,
    QuestionOut,
)
from app.services.interview_question_generator import generate_questions
from app.services.job_service import to_job_out
from app.services.resume_service import _loads_content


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

    def pause(self, user: User, interview_id: int) -> InterviewDetail:
        row = self._owned(user, interview_id)
        if row.status != "in_progress":
            raise HTTPException(status_code=400, detail="仅进行中的面试可以暂停")
        row.status = "paused"
        self.repo.save(row)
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
        self.repo.save_question(q)
        return self.get(user, interview_id)

    def submit(self, user: User, interview_id: int, behavior=None) -> InterviewDetail:
        row = self._owned(user, interview_id)
        if row.status == "submitted":
            return self.get(user, interview_id)
        row.status = "submitted"
        row.submitted_at = datetime.now(timezone.utc)
        # Auto rule evaluation on submit so report always has content
        qs = self.repo.list_questions(row.id, user.id)
        payload = [
            {
                "question_text": q.content,
                "answer_text": q.answer_text or "",
                "category": q.question_type or "general",
            }
            for q in qs
        ]
        evaluation = self.evaluator.evaluate(payload, behavior=behavior)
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
        """Evaluate answers via LLM when configured, else rules."""
        row = self._owned(user, interview_id)
        qs = self.repo.list_questions(row.id, user.id)
        payload = [
            {
                "question_text": q.content,
                "answer_text": q.answer_text or "",
                "category": q.question_type or "general",
            }
            for q in qs
        ]
        evaluation = self.evaluator.evaluate(payload)
        row.evaluation_status = evaluation.get("evaluation_status", "rule_evaluated")
        row.evaluation_json = json.dumps(evaluation, ensure_ascii=False)
        if row.status != "submitted":
            row.status = "submitted"
            row.submitted_at = row.submitted_at or datetime.now(timezone.utc)
        self.repo.save(row)
        return self.get(user, interview_id)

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
        )
