from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date

from sqlalchemy.orm import Session

from app.models.learning import LearningPath, LearningRecord, LearningTask
from app.models.user import User
from app.repositories.skill_repository import SkillRepository
from app.schemas.learning import (
    LearningAnalyticsOverview,
    LearningProgressBundle,
    LearningSkillGrowth,
    LearningTrends,
)


class LearningAnalyticsService:
    def __init__(self, db: Session):
        self.db = db
        self.skills = SkillRepository(db)

    def overview(self, user: User) -> LearningAnalyticsOverview:
        tasks = (
            self.db.query(LearningTask)
            .filter(LearningTask.user_id == user.id, LearningTask.is_deleted == 0)
            .all()
        )
        records = (
            self.db.query(LearningRecord).filter(LearningRecord.user_id == user.id).all()
        )
        paths = (
            self.db.query(LearningPath)
            .filter(LearningPath.user_id == user.id, LearningPath.is_deleted == 0)
            .all()
        )
        by_status = Counter(t.status for t in tasks)
        return LearningAnalyticsOverview(
            total_minutes=sum(r.duration_minutes for r in records),
            completed_tasks=by_status.get("completed", 0),
            learning_tasks=by_status.get("in_progress", 0) + by_status.get("learning", 0),
            pending_tasks=by_status.get("pending", 0),
            skipped_tasks=by_status.get("skipped", 0),
            active_paths=sum(1 for p in paths if p.status in ("in_progress", "paused", "not_started")),
            completed_paths=sum(1 for p in paths if p.status == "completed"),
            metric_notes={
                "completed_tasks": "仅统计 status=completed 的有效任务，不含 skipped",
                "total_minutes": "来自 learning_records.duration_minutes 求和",
                "learning_tasks": "统计 status=in_progress 的任务（历史 learning 状态一并计入）",
            },
        )

    def trends(
        self, user: User, date_from: date | None = None, date_to: date | None = None
    ) -> LearningTrends:
        records = (
            self.db.query(LearningRecord).filter(LearningRecord.user_id == user.id).all()
        )
        weekly: dict[str, int] = defaultdict(int)
        daily_done: dict[str, int] = defaultdict(int)
        for r in records:
            if date_from and r.study_date < date_from:
                continue
            if date_to and r.study_date > date_to:
                continue
            iso = r.study_date.isocalendar()
            key = f"{iso.year}-W{iso.week:02d}"
            weekly[key] += r.duration_minutes

        tasks = (
            self.db.query(LearningTask)
            .filter(
                LearningTask.user_id == user.id,
                LearningTask.is_deleted == 0,
                LearningTask.status == "completed",
            )
            .all()
        )
        for t in tasks:
            if not t.completed_at:
                continue
            d = t.completed_at.date()
            if date_from and d < date_from:
                continue
            if date_to and d > date_to:
                continue
            daily_done[d.isoformat()] += 1

        paths = (
            self.db.query(LearningPath)
            .filter(LearningPath.user_id == user.id, LearningPath.is_deleted == 0)
            .all()
        )
        return LearningTrends(
            weekly_minutes=[{"week": k, "value": weekly[k]} for k in sorted(weekly)],
            task_completion_trend=[
                {"date": k, "value": daily_done[k]} for k in sorted(daily_done)
            ],
            path_progress=[
                {
                    "name": p.name,
                    "total": p.total_tasks,
                    "completed": p.completed_tasks,
                    "progress": float(p.progress_percent or 0),
                }
                for p in paths
            ],
        )

    def skills_growth(self, user: User) -> LearningSkillGrowth:
        rows = self.skills.list_owned(user.id)
        by_cat = Counter(r.category for r in rows if r.status in ("learning", "confirmed"))
        return LearningSkillGrowth(
            category_growth=[
                {"name": k, "value": v} for k, v in sorted(by_cat.items(), key=lambda x: -x[1])
            ],
            confirmed_skills=sum(1 for r in rows if r.status == "confirmed"),
            learning_skills=sum(1 for r in rows if r.status == "learning"),
        )

    def progress_bundle(self, user: User) -> LearningProgressBundle:
        return LearningProgressBundle(
            overview=self.overview(user),
            trends=self.trends(user),
            skills=self.skills_growth(user),
        )
