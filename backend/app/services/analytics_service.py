from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from app.models.application import JobApplication
from app.models.interview import MockInterview, MockInterviewQuestion
from app.models.job import JobMatchRecord, JobPosition
from app.models.resume import Resume
from app.models.user import User
from app.schemas.analytics import (
    ApplicationAnalytics,
    InterviewAnalytics,
    MatchingAnalytics,
    NamedCount,
    OverviewStats,
    TrendPoint,
    TrendsBundle,
)


def _day_key(dt: datetime | date | None) -> str | None:
    if dt is None:
        return None
    if isinstance(dt, datetime):
        return dt.date().isoformat()
    return dt.isoformat()


def _in_range(d: date | None, start: date | None, end: date | None) -> bool:
    if d is None:
        return False
    if start and d < start:
        return False
    if end and d > end:
        return False
    return True


class AnalyticsService:
    def __init__(self, db: Session):
        self.db = db

    def overview(self, user: User) -> OverviewStats:
        resume_count = (
            self.db.query(Resume)
            .filter(Resume.user_id == user.id, Resume.is_deleted == 0)
            .count()
        )
        job_count = (
            self.db.query(JobPosition)
            .filter(JobPosition.user_id == user.id, JobPosition.is_deleted == 0)
            .count()
        )
        matches = (
            self.db.query(JobMatchRecord)
            .filter(JobMatchRecord.user_id == user.id, JobMatchRecord.is_deleted == 0)
            .all()
        )
        apps = self._apps(user.id)
        interviews = self._interviews(user.id)
        avg = round(sum(m.total_score for m in matches) / len(matches), 2) if matches else None
        return OverviewStats(
            resume_count=resume_count,
            job_count=job_count,
            match_count=len(matches),
            average_match_score=avg,
            application_count=len(apps),
            interview_count=len(interviews),
            offered_count=sum(1 for a in apps if a.status == "offered"),
            rejected_count=sum(1 for a in apps if a.status == "rejected"),
            metric_notes={
                "application_count": "未删除的投递记录总数（含待投递）",
                "offered_count": "状态为 offered 的投递记录数",
                "average_match_score": "历史匹配 total_score 算术平均",
            },
        )

    def applications(
        self, user: User, date_from: date | None = None, date_to: date | None = None
    ) -> ApplicationAnalytics:
        apps = [
            a
            for a in self._apps(user.id)
            if a.apply_date is None or _in_range(a.apply_date, date_from, date_to)
        ]
        status_counter = Counter(a.status for a in apps)
        company_counter = Counter(a.company_name for a in apps)
        channel_counter = Counter((a.channel or "未填写") for a in apps)
        trend_counter: Counter[str] = Counter()
        for a in apps:
            key = _day_key(a.apply_date) or _day_key(a.created_at)
            if key:
                trend_counter[key] += 1

        # Conversion denominators: applied+ (exclude pure pending/withdrawn as "已投递")
        submitted = [a for a in apps if a.status not in ("pending", "withdrawn")]
        offered = sum(1 for a in apps if a.status == "offered")
        interviewing = sum(
            1 for a in apps if a.status in ("interviewing", "written_test", "offered")
        )
        rejected = sum(1 for a in apps if a.status == "rejected")
        denom = len(submitted)
        offer_rate = round(offered / denom * 100, 2) if denom else None
        interview_rate = round(interviewing / denom * 100, 2) if denom else None

        return ApplicationAnalytics(
            total=len(apps),
            status_distribution=[NamedCount(name=k, value=v) for k, v in sorted(status_counter.items())],
            daily_trend=[TrendPoint(date=k, value=trend_counter[k]) for k in sorted(trend_counter)],
            company_distribution=[
                NamedCount(name=k, value=v) for k, v in company_counter.most_common(10)
            ],
            channel_distribution=[
                NamedCount(name=k, value=v) for k, v in channel_counter.most_common(10)
            ],
            interviewing_count=interviewing,
            offered_count=offered,
            rejected_count=rejected,
            offer_conversion_rate=offer_rate,
            interview_conversion_rate=interview_rate,
            denominator_notes={
                "offer_conversion_rate": "已录用数 ÷ 已进入投递流程记录数（排除 pending/withdrawn）",
                "interview_conversion_rate": "进入笔试/面试/录用的记录数 ÷ 已进入投递流程记录数",
            },
        )

    def matching(
        self, user: User, date_from: date | None = None, date_to: date | None = None
    ) -> MatchingAnalytics:
        matches = (
            self.db.query(JobMatchRecord)
            .filter(JobMatchRecord.user_id == user.id, JobMatchRecord.is_deleted == 0)
            .all()
        )
        filtered = []
        for m in matches:
            d = m.created_at.date() if m.created_at else None
            if d is None or _in_range(d, date_from, date_to):
                filtered.append(m)
        avg = round(sum(m.total_score for m in filtered) / len(filtered), 2) if filtered else None
        high = sum(1 for m in filtered if m.total_score >= 80)
        level_counter = Counter(m.match_level for m in filtered)
        trend: Counter[str] = Counter()
        skill_counter: Counter[str] = Counter()
        for m in filtered:
            key = _day_key(m.created_at)
            if key:
                trend[key] += 1
            try:
                for s in json.loads(m.matched_skills_json or "[]"):
                    skill_counter[str(s)] += 1
            except Exception:  # noqa: BLE001
                pass
        return MatchingAnalytics(
            match_count=len(filtered),
            average_score=avg,
            high_match_count=high,
            level_distribution=[NamedCount(name=k, value=v) for k, v in sorted(level_counter.items())],
            recent_trend=[TrendPoint(date=k, value=trend[k]) for k in sorted(trend)],
            top_matched_skills=[
                NamedCount(name=k, value=v) for k, v in skill_counter.most_common(10)
            ],
            metric_notes={
                "high_match_count": "total_score >= 80 的匹配次数",
                "average_score": "筛选范围内匹配总分算术平均",
            },
        )

    def interviews(
        self, user: User, date_from: date | None = None, date_to: date | None = None
    ) -> InterviewAnalytics:
        rows = self._interviews(user.id)
        filtered = []
        for r in rows:
            d = r.created_at.date() if r.created_at else None
            if d is None or _in_range(d, date_from, date_to):
                filtered.append(r)
        type_counter = Counter(r.interview_type for r in filtered)
        submitted = sum(1 for r in filtered if r.status == "submitted")
        evaluated = sum(
            1
            for r in filtered
            if r.evaluation_status in ("completed", "rule_evaluated")
        )
        ids = [r.id for r in filtered]
        answer_count = 0
        if ids:
            answer_count = (
                self.db.query(MockInterviewQuestion)
                .filter(
                    MockInterviewQuestion.interview_id.in_(ids),
                    MockInterviewQuestion.user_id == user.id,
                    MockInterviewQuestion.answer_text.isnot(None),
                    MockInterviewQuestion.answer_text != "",
                )
                .count()
            )
        trend: Counter[str] = Counter()
        for r in filtered:
            key = _day_key(r.created_at)
            if key:
                trend[key] += 1
        return InterviewAnalytics(
            interview_count=len(filtered),
            submitted_count=submitted,
            type_distribution=[NamedCount(name=k, value=v) for k, v in sorted(type_counter.items())],
            answer_count=answer_count,
            evaluated_count=evaluated,
            daily_trend=[TrendPoint(date=k, value=trend[k]) for k in sorted(trend)],
            metric_notes={
                "evaluated_count": "evaluation_status 为 completed 或 rule_evaluated 的数量",
                "answer_count": "有非空回答文本的题目数",
            },
        )

    def trends(
        self, user: User, date_from: date | None = None, date_to: date | None = None
    ) -> TrendsBundle:
        if date_from is None and date_to is None:
            date_to = date.today()
            date_from = date_to - timedelta(days=29)
        apps = self.applications(user, date_from, date_to)
        matches = self.matching(user, date_from, date_to)
        interviews = self.interviews(user, date_from, date_to)
        funnel = [
            NamedCount(name="投递记录", value=apps.total),
            NamedCount(
                name="已进入流程",
                value=sum(
                    c.value
                    for c in apps.status_distribution
                    if c.name not in ("pending", "withdrawn")
                ),
            ),
            NamedCount(name="面试相关", value=apps.interviewing_count),
            NamedCount(name="已录用", value=apps.offered_count),
        ]
        return TrendsBundle(
            application_trend=apps.daily_trend,
            match_trend=matches.recent_trend,
            interview_trend=interviews.daily_trend,
            funnel=funnel,
            status_pie=apps.status_distribution,
            match_level_pie=matches.level_distribution,
            range_start=date_from,
            range_end=date_to,
        )

    def _apps(self, user_id: int) -> list[JobApplication]:
        return (
            self.db.query(JobApplication)
            .filter(JobApplication.user_id == user_id, JobApplication.is_deleted == 0)
            .all()
        )

    def _interviews(self, user_id: int) -> list[MockInterview]:
        return (
            self.db.query(MockInterview)
            .filter(MockInterview.user_id == user_id, MockInterview.is_deleted == 0)
            .all()
        )
