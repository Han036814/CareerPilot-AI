"""Phase 5 skill-gap enrichment.

IMPORTANT: Reuses Phase 3 MatchingService / matching_engine / rule-match-v1 only.
Does NOT modify match weights, scoring, or overwrite historical match records.
When match_id is omitted, creates a NEW match via MatchingService.create.
"""

from __future__ import annotations

import json
from collections import Counter

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.skill import SkillGapAnalysis
from app.models.user import User
from app.repositories.job_repository import MatchRepository
from app.repositories.skill_repository import SkillRepository
from app.schemas.matching import MatchCreateRequest, SkillEvidence, SkillGapReport
from app.schemas.skill import (
    GapAnalysisCreate,
    GapAnalysisOut,
    GapAnalysisResult,
    PrioritizedSkill,
)
from app.services.matching_engine import canonicalize_skill
from app.services.matching_service import MatchingService
from app.services.job_service import JobService


class SkillGapService:
    def __init__(self, db: Session):
        self.db = db
        self.matching = MatchingService(db)
        self.skills = SkillRepository(db)
        self.matches = MatchRepository(db)
        self.jobs = JobService(db)

    def analyze(self, user: User, payload: GapAnalysisCreate) -> GapAnalysisOut:
        if payload.match_id:
            detail = self.matching.get(user, payload.match_id)
            if detail.resume_id != payload.resume_id or detail.job_id != payload.job_id:
                raise HTTPException(
                    status_code=400,
                    detail="match_id 与 resume_id/job_id 不匹配",
                )
        else:
            # New Phase 3 match record — never overwrites old ones
            detail = self.matching.create(
                user, MatchCreateRequest(resume_id=payload.resume_id, job_id=payload.job_id)
            )

        gap: SkillGapReport = detail.report.skill_gap
        if detail.report.algorithm_version != "rule-match-v1":
            # Soft warning only — still proceed with whatever Phase3 produced
            pass

        job_freq = self._required_skill_frequency(user)
        job_out = self.jobs.get(user, payload.job_id)
        job_label = f"{job_out.company_name}·{job_out.title}"

        confirmed_cans = {
            s.skill_canonical
            for s in self.skills.list_owned(user.id, status="confirmed")
        }

        evidenced: list[PrioritizedSkill] = []
        to_improve: list[PrioritizedSkill] = []
        insufficient: list[PrioritizedSkill] = []
        user_confirmed: list[PrioritizedSkill] = []

        for e in gap.possessed:
            item = self._prio(
                e,
                bucket="A",
                status="evidenced",
                priority="low",
                reason="简历已体现，与岗位必需技能对应",
                why="保持项目与简历中的相关描述即可",
                jobs=[job_label],
            )
            if e.canonical in confirmed_cans:
                item.category_bucket = "D"
                item.status = "confirmed"
                item.priority_reason = "用户已确认掌握，且简历亦有体现"
                user_confirmed.append(item)
            else:
                evidenced.append(item)

        for e in gap.missing_required:
            # Missing on resume ≠ incapable; classify as B or C
            freq = job_freq.get(e.canonical, 1)
            if freq >= 2:
                priority, reason = "high", f"岗位明确要求，且在你的目标岗位中出现 {freq} 次"
            else:
                priority, reason = "medium", "当前目标岗位必需技能，简历尚未体现"
            bucket = "B"
            status = "to_learn"
            # If user confirmed elsewhere, move to D
            if e.canonical in confirmed_cans:
                user_confirmed.append(
                    self._prio(
                        e,
                        bucket="D",
                        status="confirmed",
                        priority="low",
                        reason="用户已确认掌握（简历未体现，建议补充到简历）",
                        why="建议在简历技能或项目中补充该技能的真实使用经历",
                        jobs=[job_label],
                    )
                )
                continue
            # Information insufficient if resume overall thin on skills section
            if gap.required_total > 0 and gap.evidenced_count == 0 and not gap.possessed:
                bucket = "C"
                status = "insufficient"
                reason = "简历技能信息过少，无法充分判断是否具备该技能"
            to_improve.append(
                self._prio(
                    e,
                    bucket=bucket,
                    status=status,
                    priority=priority,
                    reason=reason,
                    why=f"岗位要求「{e.skill}」，简历未体现；不等于你一定不会，需学习或补充证明",
                    jobs=[job_label],
                )
            )

        for e in gap.nice_to_have_missing:
            if e.canonical in confirmed_cans:
                continue
            to_improve.append(
                self._prio(
                    e,
                    bucket="B",
                    status="to_learn",
                    priority="low",
                    reason="加分技能，岗位非强制要求",
                    why=f"掌握「{e.skill}」可提升竞争力，优先级较低",
                    jobs=[job_label],
                )
            )

        # Confirmed skills not in this job gap at all
        covered = {x.canonical for x in evidenced + to_improve + user_confirmed}
        for s in self.skills.list_owned(user.id, status="confirmed"):
            if s.skill_canonical in covered:
                continue
            user_confirmed.append(
                PrioritizedSkill(
                    skill=s.skill_name,
                    canonical=s.skill_canonical,
                    category_bucket="D",
                    status="confirmed",
                    priority="low",
                    priority_reason="用户确认掌握，但不在本岗位差距清单中",
                    why_learn="可按需写入简历",
                    source_jobs=[],
                    note=s.note or "",
                    matched=False,
                    sources=["user_confirmed"],
                )
            )

        suggestions = list(gap.learning_suggestions)
        for item in to_improve:
            if item.priority == "high":
                suggestions.append(
                    f"【高优先级】建议优先学习或补充证明「{item.skill}」（{item.priority_reason}）"
                )

        result = GapAnalysisResult(
            evidenced=evidenced,
            to_improve=to_improve,
            insufficient=[x for x in to_improve if x.category_bucket == "C"],
            user_confirmed=user_confirmed,
            learning_suggestions=suggestions,
            phase3_skill_gap=gap.model_dump(mode="json"),
            match_id=detail.id,
            match_total_score=detail.total_score,
            match_algorithm_version=detail.algorithm_version,
        )
        # Keep to_improve as B-only for cleaner API (C also listed in insufficient)
        result.to_improve = [x for x in to_improve if x.category_bucket == "B"]

        row = SkillGapAnalysis(
            user_id=user.id,
            resume_id=payload.resume_id,
            job_id=payload.job_id,
            match_id=detail.id,
            result_json=result.model_dump_json(),
            algorithm_note="gap from rule-match-v1 + Phase5 priority rules",
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return self._to_out(row, result)

    def get(self, user: User, analysis_id: int) -> GapAnalysisOut:
        row = (
            self.db.query(SkillGapAnalysis)
            .filter(
                SkillGapAnalysis.id == analysis_id,
                SkillGapAnalysis.user_id == user.id,
                SkillGapAnalysis.is_deleted == 0,
            )
            .first()
        )
        if not row:
            raise HTTPException(status_code=404, detail="差距分析不存在或无权访问")
        result = GapAnalysisResult.model_validate_json(row.result_json)
        return self._to_out(row, result)

    def _required_skill_frequency(self, user: User) -> dict[str, int]:
        """Count how often each required skill appears across user's active jobs + past matches."""
        counter: Counter[str] = Counter()
        jobs = self.jobs.list(user, page=1, page_size=50).items
        for j in jobs:
            for s in j.required_skills or []:
                can = canonicalize_skill(s)
                if can:
                    counter[can] += 1
        # Also peek recent match missing skills (does not change those records)
        rows, _ = self.matches.list_owned(user.id, page=1, page_size=20)
        for r in rows:
            try:
                for s in json.loads(r.missing_skills_json or "[]"):
                    can = canonicalize_skill(s)
                    if can:
                        counter[can] += 1
            except Exception:  # noqa: BLE001
                continue
        return dict(counter)

    @staticmethod
    def _prio(
        e: SkillEvidence,
        *,
        bucket: str,
        status: str,
        priority: str,
        reason: str,
        why: str,
        jobs: list[str],
    ) -> PrioritizedSkill:
        return PrioritizedSkill(
            skill=e.skill,
            canonical=e.canonical,
            category_bucket=bucket,
            status=status,
            priority=priority,
            priority_reason=reason,
            why_learn=why,
            source_jobs=jobs,
            note=e.note,
            matched=e.matched,
            sources=e.sources,
        )

    @staticmethod
    def _to_out(row: SkillGapAnalysis, result: GapAnalysisResult) -> GapAnalysisOut:
        return GapAnalysisOut(
            id=row.id,
            resume_id=row.resume_id,
            job_id=row.job_id,
            match_id=row.match_id,
            algorithm_note=row.algorithm_note,
            result=result,
            created_at=row.created_at,
        )
