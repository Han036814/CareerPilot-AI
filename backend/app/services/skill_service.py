from __future__ import annotations

from collections import Counter

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.skill_taxonomy import infer_category
from app.models.skill import SkillHistory, UserSkill
from app.models.user import User
from app.repositories.skill_repository import SkillRepository
from app.schemas.skill import (
    CATEGORY_LABELS,
    SKILL_CATEGORIES,
    SKILL_SOURCES,
    SKILL_STATUSES,
    STATUS_LABELS,
    SkillConfirmRequest,
    SkillCreate,
    SkillHistoryOut,
    SkillOut,
    SkillOverview,
    SkillUpdate,
    SyncFromResumeRequest,
    SyncFromResumeResult,
)
from app.services.matching_engine import canonicalize_skill, collect_resume_skill_mentions
from app.services.resume_service import ResumeService


class SkillService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = SkillRepository(db)

    def list(
        self,
        user: User,
        *,
        category: str | None = None,
        status: str | None = None,
        source: str | None = None,
    ) -> list[SkillOut]:
        return [self._to_out(r) for r in self.repo.list_owned(user.id, category=category, status=status, source=source)]

    def get(self, user: User, skill_id: int) -> SkillOut:
        return self._to_out(self._owned(user, skill_id))

    def create(self, user: User, payload: SkillCreate) -> SkillOut:
        name = payload.skill_name.strip()
        canonical = canonicalize_skill(name)
        if not canonical:
            raise HTTPException(status_code=400, detail="技能名称无效")
        category = payload.category if payload.category in SKILL_CATEGORIES else infer_category(name)
        # confirmed is ONLY allowed via confirm(); create must never set it
        if payload.status == "confirmed":
            raise HTTPException(
                status_code=400,
                detail="不能通过创建直接设为已确认掌握，请先创建后再调用确认掌握接口",
            )
        status = payload.status if payload.status in SKILL_STATUSES and payload.status != "confirmed" else "to_learn"
        if status == "confirmed":
            raise HTTPException(status_code=400, detail="不能通过创建直接设为已确认掌握")
        source = "user_manual"

        existing = self.repo.get_by_canonical(user.id, canonical)
        if existing:
            raise HTTPException(status_code=400, detail="该技能已存在于当前技能画像中")

        row = UserSkill(
            user_id=user.id,
            skill_name=name,
            skill_canonical=canonical,
            category=category,
            status=status,
            source=source,
            resume_id=payload.resume_id,
            job_id=payload.job_id,
            note=payload.note,
        )
        try:
            row = self.repo.add(row)
        except IntegrityError as exc:
            self.db.rollback()
            raise HTTPException(status_code=400, detail="该技能已存在（有效技能唯一约束）") from exc

        self._history(row, None, status, None, source, "手动新增技能")
        return self._to_out(row)

    def update(self, user: User, skill_id: int, payload: SkillUpdate) -> SkillOut:
        row = self._owned(user, skill_id)
        from_status, from_source = row.status, row.source
        changed = False

        if payload.skill_name is not None:
            name = payload.skill_name.strip()
            can = canonicalize_skill(name)
            if not can:
                raise HTTPException(status_code=400, detail="技能名称无效")
            other = self.repo.get_by_canonical(user.id, can)
            if other and other.id != row.id:
                raise HTTPException(status_code=400, detail="目标技能名称与已有技能冲突")
            row.skill_name = name
            row.skill_canonical = can
            changed = True

        if payload.category is not None:
            if payload.category not in SKILL_CATEGORIES:
                raise HTTPException(status_code=400, detail="无效技能分类")
            row.category = payload.category
            changed = True

        if payload.status is not None:
            if payload.status not in SKILL_STATUSES:
                raise HTTPException(status_code=400, detail="无效技能状态")
            # Forbid elevating to confirmed via generic update — must use /confirm
            if payload.status == "confirmed" and row.status != "confirmed":
                raise HTTPException(
                    status_code=400,
                    detail="请使用「确认掌握」接口将技能标记为已确认，不能通过普通编辑直接设为已掌握",
                )
            row.status = payload.status
            changed = True

        if payload.note is not None:
            row.note = payload.note
            changed = True

        if not changed:
            return self._to_out(row)

        try:
            row = self.repo.save(row)
        except IntegrityError as exc:
            self.db.rollback()
            raise HTTPException(status_code=400, detail="技能更新冲突") from exc

        if row.status != from_status or row.source != from_source:
            self._history(row, from_status, row.status, from_source, row.source, "编辑技能")
        return self._to_out(row)

    def delete(self, user: User, skill_id: int) -> None:
        row = self._owned(user, skill_id)
        from_status, from_source = row.status, row.source
        self.repo.soft_delete(row)
        # History keeps canonical even after soft delete
        self.repo.add_history(
            SkillHistory(
                user_skill_id=row.id,
                user_id=user.id,
                skill_canonical=row.skill_canonical,
                from_status=from_status,
                to_status="deleted",
                from_source=from_source,
                to_source=from_source,
                note="软删除技能（历史保留）",
            )
        )

    def confirm(self, user: User, skill_id: int, payload: SkillConfirmRequest) -> SkillOut:
        """Only path that may set status=confirmed (user-initiated)."""
        row = self._owned(user, skill_id)
        # Idempotent: already confirmed → no duplicate history noise
        if row.status == "confirmed" and row.source == "user_confirmed":
            if payload.note and payload.note != row.note:
                row.note = payload.note
                row = self.repo.save(row)
            return self._to_out(row)

        from_status, from_source = row.status, row.source
        row.status = "confirmed"
        row.source = "user_confirmed"
        if payload.note:
            row.note = payload.note
        row = self.repo.save(row)
        self._history(
            row,
            from_status,
            "confirmed",
            from_source,
            "user_confirmed",
            payload.note or "用户主动确认掌握该技能",
        )
        return self._to_out(row)

    def history(self, user: User, skill_id: int | None = None) -> list[SkillHistoryOut]:
        if skill_id is not None:
            self._owned(user, skill_id)
        rows = self.repo.list_history(user.id, skill_id=skill_id)
        return [
            SkillHistoryOut(
                id=h.id,
                user_skill_id=h.user_skill_id,
                skill_canonical=h.skill_canonical,
                from_status=h.from_status,
                to_status=h.to_status,
                from_source=h.from_source,
                to_source=h.to_source,
                note=h.note,
                created_at=h.created_at,
            )
            for h in rows
        ]

    def overview(self, user: User) -> SkillOverview:
        rows = self.repo.list_owned(user.id)
        by_status = Counter(r.status for r in rows)
        by_cat = Counter(r.category for r in rows)
        learning = [r for r in rows if r.status == "learning"][:10]
        return SkillOverview(
            total=len(rows),
            evidenced_count=by_status.get("evidenced", 0),
            confirmed_count=by_status.get("confirmed", 0),
            learning_count=by_status.get("learning", 0),
            to_learn_count=by_status.get("to_learn", 0),
            insufficient_count=by_status.get("insufficient", 0),
            category_distribution=[
                {
                    "name": CATEGORY_LABELS.get(k, k),
                    "category": k,
                    "value": v,
                }
                for k, v in sorted(by_cat.items(), key=lambda x: (-x[1], x[0]))
            ],
            recent_learning=[self._to_out(r) for r in learning],
            metric_notes={
                "evidenced_count": "简历已体现技能数（不等于已验证掌握）",
                "confirmed_count": "用户主动确认掌握的技能数",
                "learning_count": "状态为学习中的技能数",
                "to_learn_count": "待学习技能数",
            },
        )

    def sync_from_resume(self, user: User, payload: SyncFromResumeRequest) -> SyncFromResumeResult:
        detail = ResumeService(self.db).get_detail(user, payload.resume_id)
        content = detail.content
        mentions = collect_resume_skill_mentions(content)
        created = updated = skipped = 0
        outs: list[SkillOut] = []

        for canonical, sources in mentions.items():
            display = canonical
            # Prefer original skill list name if present
            for sk in content.skills:
                if canonicalize_skill(sk.name) == canonical and sk.name:
                    display = sk.name
                    break

            existing = self.repo.get_by_canonical(user.id, canonical)
            note = f"简历字段体现：{', '.join(sources)}"
            if existing:
                # Never downgrade confirmed → evidenced automatically
                if existing.status == "confirmed":
                    skipped += 1
                    outs.append(self._to_out(existing))
                    continue
                from_status, from_source = existing.status, existing.source
                existing.skill_name = display
                existing.resume_id = payload.resume_id
                if existing.status not in ("learning", "to_learn"):
                    existing.status = "evidenced"
                existing.source = "resume_extracted"
                existing.note = note
                if not existing.category or existing.category == "other":
                    existing.category = infer_category(display)
                existing = self.repo.save(existing)
                if existing.status != from_status or existing.source != from_source:
                    self._history(
                        existing,
                        from_status,
                        existing.status,
                        from_source,
                        existing.source,
                        "从简历同步（已体现，未自动确认掌握）",
                    )
                updated += 1
                outs.append(self._to_out(existing))
            else:
                row = UserSkill(
                    user_id=user.id,
                    skill_name=display,
                    skill_canonical=canonical,
                    category=infer_category(display),
                    status="evidenced",
                    source="resume_extracted",
                    resume_id=payload.resume_id,
                    note=note,
                )
                try:
                    row = self.repo.add(row)
                except IntegrityError:
                    self.db.rollback()
                    skipped += 1
                    continue
                self._history(row, None, "evidenced", None, "resume_extracted", "从简历同步新增")
                created += 1
                outs.append(self._to_out(row))

        return SyncFromResumeResult(
            resume_id=payload.resume_id,
            created=created,
            updated=updated,
            skipped=skipped,
            skills=outs,
        )

    def _owned(self, user: User, skill_id: int) -> UserSkill:
        row = self.repo.get_owned(skill_id, user.id)
        if not row:
            raise HTTPException(status_code=404, detail="技能不存在或无权访问")
        return row

    def _history(
        self,
        row: UserSkill,
        from_status: str | None,
        to_status: str,
        from_source: str | None,
        to_source: str | None,
        note: str | None,
    ) -> None:
        self.repo.add_history(
            SkillHistory(
                user_skill_id=row.id,
                user_id=row.user_id,
                skill_canonical=row.skill_canonical,
                from_status=from_status,
                to_status=to_status,
                from_source=from_source,
                to_source=to_source,
                note=note,
            )
        )

    @staticmethod
    def _to_out(row: UserSkill) -> SkillOut:
        return SkillOut(
            id=row.id,
            skill_name=row.skill_name,
            skill_canonical=row.skill_canonical,
            category=row.category,
            category_label=CATEGORY_LABELS.get(row.category, row.category),
            status=row.status,
            status_label=STATUS_LABELS.get(row.status, row.status),
            source=row.source,
            resume_id=row.resume_id,
            job_id=row.job_id,
            note=row.note,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )


# silence unused import warning for type checkers
_ = SKILL_SOURCES
