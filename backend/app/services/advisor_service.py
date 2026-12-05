from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.ai.career_advisor import CareerAdvisor
from app.models.advisor import AdvisorConversation, AdvisorMessage
from app.models.application import JobApplication
from app.models.interview import MockInterview
from app.models.job import JobMatchRecord, JobPosition
from app.models.resume import Resume
from app.models.skill import UserSkill
from app.models.user import User
from app.repositories.advisor_repository import AdvisorRepository
from app.schemas.advisor import (
    AdvisorStatus,
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    ConversationUpdate,
    MessageCreate,
    MessageOut,
)

logger = logging.getLogger(__name__)


class AdvisorService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = AdvisorRepository(db)
        self.advisor = CareerAdvisor()

    def status(self) -> AdvisorStatus:
        return AdvisorStatus(**self.advisor.status())

    def create_conversation(self, user: User, payload: ConversationCreate) -> ConversationOut:
        row = self.repo.add_conversation(
            AdvisorConversation(user_id=user.id, title=payload.title.strip() or "新会话")
        )
        return self._conv_out(row, 0)

    def list_conversations(self, user: User) -> list[ConversationOut]:
        return [
            self._conv_out(r, self.repo.count_messages(r.id, user.id))
            for r in self.repo.list_conversations(user.id)
        ]

    def get_conversation(self, user: User, conv_id: int) -> ConversationDetail:
        row = self._owned(user, conv_id)
        messages = [self._msg_out(m) for m in self.repo.list_messages(row.id, user.id)]
        return ConversationDetail(
            **self._conv_out(row, len(messages)).model_dump(),
            messages=messages,
        )

    def rename(self, user: User, conv_id: int, payload: ConversationUpdate) -> ConversationOut:
        row = self._owned(user, conv_id)
        row.title = payload.title.strip()
        row = self.repo.save_conversation(row)
        return self._conv_out(row, self.repo.count_messages(row.id, user.id))

    def delete(self, user: User, conv_id: int) -> None:
        self.repo.soft_delete_conversation(self._owned(user, conv_id))

    def send_message(self, user: User, conv_id: int, payload: MessageCreate) -> MessageOut:
        row = self._owned(user, conv_id)
        content = payload.content.strip()
        if not content:
            raise HTTPException(status_code=400, detail="消息不能为空")

        user_msg = AdvisorMessage(
            conversation_id=row.id,
            user_id=user.id,
            role="user",
            content=content,
            status="received",
        )
        self.repo.add_message(user_msg)

        history_rows = self.repo.list_messages(row.id, user.id)
        history = [
            {"role": m.role, "content": m.content}
            for m in history_rows
            if m.role in ("user", "assistant") and m.id != user_msg.id
        ][-12:]

        context = self.build_context(user)

        try:
            reply = self.advisor.chat(
                content,
                context=context,
                history=history,
                usage_meta={"user_id": user.id, "feature": "advisor_chat"},
            )
            assistant = AdvisorMessage(
                conversation_id=row.id,
                user_id=user.id,
                role="assistant",
                content=reply["content"],
                status=reply.get("status") or "llm_generated",
                model_name=reply.get("model_name"),
                token_usage=reply.get("token_usage"),
            )
        except Exception as exc:  # noqa: BLE001
            assistant = AdvisorMessage(
                conversation_id=row.id,
                user_id=user.id,
                role="assistant",
                content="顾问暂时无法回复，请稍后重试。",
                status="error",
                error_message=str(exc)[:500],
                model_name=None,
            )
        assistant = self.repo.add_message(assistant)
        self.repo.save_conversation(row)
        return self._msg_out(assistant)

    def build_context(self, user: User) -> dict[str, Any]:
        """Assemble advisor context. Never raises; missing pieces become None/empty."""
        profile = getattr(user, "profile", None)
        context: dict[str, Any] = {
            "nickname": user.nickname,
            "target_position": getattr(profile, "target_position", None) if profile else None,
            "city": getattr(profile, "city", None) if profile else None,
            "years_of_experience": getattr(profile, "years_of_experience", None) if profile else None,
            "resume_title": None,
            "resume_text": None,
            "skill_names": None,
            "stats": {
                "applications": 0,
                "interviews": 0,
                "matches": 0,
                "latest_interview_score": None,
            },
            "related_jobs": [],
        }
        try:
            resume_title, resume_text = self._latest_resume_snippet(user.id)
            context["resume_title"] = resume_title
            context["resume_text"] = resume_text
        except Exception:  # noqa: BLE001
            logger.warning("advisor context resume failed", exc_info=True)

        skill_list: list[str] = []
        try:
            skill_list = self._skill_name_list(user.id)
            context["skill_names"] = ",".join(skill_list) if skill_list else None
        except Exception:  # noqa: BLE001
            logger.warning("advisor context skills failed", exc_info=True)

        try:
            context["stats"] = self._user_stats(user.id)
        except Exception:  # noqa: BLE001
            logger.warning("advisor context stats failed", exc_info=True)

        try:
            target = context.get("target_position")
            context["related_jobs"] = self._related_jobs(
                user.id,
                target_position=str(target) if target else None,
                skill_names=skill_list,
            )
        except Exception:  # noqa: BLE001
            logger.warning("advisor context related_jobs failed", exc_info=True)
            context["related_jobs"] = []

        return context

    def _latest_resume_snippet(self, user_id: int) -> tuple[str | None, str | None]:
        resume = (
            self.db.query(Resume)
            .filter(Resume.user_id == user_id, Resume.is_deleted == 0)
            .order_by(Resume.updated_at.desc(), Resume.id.desc())
            .first()
        )
        if not resume:
            return None, None
        title = (resume.title or "").strip() or None
        raw = (resume.raw_text or "").strip()
        if raw:
            return title, raw[:2000]
        structured = (resume.structured_json or "").strip()
        if structured:
            return title, structured[:2000]
        return title, None

    def _skill_name_list(self, user_id: int) -> list[str]:
        rows = (
            self.db.query(UserSkill.skill_name)
            .filter(UserSkill.user_id == user_id, UserSkill.is_deleted == 0)
            .order_by(UserSkill.id.asc())
            .all()
        )
        seen: set[str] = set()
        names: list[str] = []
        for (name,) in rows:
            n = (name or "").strip()
            if not n or n in seen:
                continue
            seen.add(n)
            names.append(n)
            if len(names) >= 30:
                break
        return names

    def _user_stats(self, user_id: int) -> dict[str, Any]:
        applications = (
            self.db.query(JobApplication)
            .filter(JobApplication.user_id == user_id, JobApplication.is_deleted == 0)
            .count()
        )
        interviews = (
            self.db.query(MockInterview)
            .filter(MockInterview.user_id == user_id, MockInterview.is_deleted == 0)
            .count()
        )
        matches = (
            self.db.query(JobMatchRecord)
            .filter(JobMatchRecord.user_id == user_id, JobMatchRecord.is_deleted == 0)
            .count()
        )
        latest_score = None
        latest = (
            self.db.query(MockInterview)
            .filter(
                MockInterview.user_id == user_id,
                MockInterview.is_deleted == 0,
                MockInterview.status == "submitted",
                MockInterview.evaluation_json.isnot(None),
            )
            .order_by(
                MockInterview.submitted_at.desc(),
                MockInterview.updated_at.desc(),
                MockInterview.id.desc(),
            )
            .first()
        )
        if latest and latest.evaluation_json:
            try:
                payload = json.loads(latest.evaluation_json)
                if isinstance(payload, dict) and payload.get("overall_score") is not None:
                    latest_score = payload.get("overall_score")
            except Exception:  # noqa: BLE001
                latest_score = None
        return {
            "applications": int(applications),
            "interviews": int(interviews),
            "matches": int(matches),
            "latest_interview_score": latest_score,
        }

    def _related_jobs(
        self,
        user_id: int,
        *,
        target_position: str | None,
        skill_names: list[str],
    ) -> list[dict[str, Any]]:
        # user_id 可空视为系统岗；当前 schema 多为用户自有岗位库，故含本人岗位。
        # source=demo/seed/system 且属本人的种子岗一并纳入。
        base = self.db.query(JobPosition).filter(
            JobPosition.is_deleted == 0,
            or_(
                JobPosition.user_id == user_id,
                JobPosition.user_id.is_(None),
            ),
        )
        collected: list[JobPosition] = []
        seen: set[int] = set()

        def _take(rows: list[JobPosition]) -> None:
            for row in rows:
                if row.id in seen:
                    continue
                seen.add(row.id)
                collected.append(row)
                if len(collected) >= 3:
                    return

        target = (target_position or "").strip()
        if target:
            rows = (
                base.filter(JobPosition.title.like(f"%{target}%"))
                .order_by(JobPosition.updated_at.desc(), JobPosition.id.desc())
                .limit(3)
                .all()
            )
            _take(rows)

        if len(collected) < 3:
            for skill in skill_names[:5]:
                if len(collected) >= 3:
                    break
                like = f"%{skill}%"
                rows = (
                    base.filter(
                        or_(
                            JobPosition.title.like(like),
                            JobPosition.required_skills_json.like(like),
                        )
                    )
                    .order_by(JobPosition.updated_at.desc(), JobPosition.id.desc())
                    .limit(3)
                    .all()
                )
                _take(rows)

        return [self._job_brief(j) for j in collected[:3]]

    @staticmethod
    def _job_brief(job: JobPosition) -> dict[str, Any]:
        salary = (job.salary_text or "").strip() or None
        if not salary and (job.salary_min is not None or job.salary_max is not None):
            lo = job.salary_min if job.salary_min is not None else "?"
            hi = job.salary_max if job.salary_max is not None else "?"
            salary = f"{lo}~{hi}"
        desc = (job.description or job.requirements or "").strip()
        return {
            "title": job.title,
            "company_name": job.company_name,
            "location": job.location,
            "salary_text": salary,
            "description": (desc[:500] if desc else None),
        }

    def _owned(self, user: User, conv_id: int) -> AdvisorConversation:
        row = self.repo.get_conversation(conv_id, user.id)
        if not row:
            raise HTTPException(status_code=404, detail="会话不存在或无权访问")
        return row

    @staticmethod
    def _conv_out(row: AdvisorConversation, message_count: int) -> ConversationOut:
        return ConversationOut(
            id=row.id,
            title=row.title,
            created_at=row.created_at,
            updated_at=row.updated_at,
            message_count=message_count,
        )

    @staticmethod
    def _msg_out(m: AdvisorMessage) -> MessageOut:
        return MessageOut(
            id=m.id,
            conversation_id=m.conversation_id,
            role=m.role,
            content=m.content,
            status=m.status,
            error_message=m.error_message,
            model_name=m.model_name,
            token_usage=m.token_usage,
            created_at=m.created_at,
        )
