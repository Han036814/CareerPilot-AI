from __future__ import annotations

import json
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.learning import (
    LearningPath,
    LearningRecord,
    LearningResource,
    LearningTask,
    LearningTaskDependency,
)
from app.models.user import User
from app.schemas.learning import (
    LearningPathCreate,
    LearningPathDetail,
    LearningPathOut,
    LearningPathUpdate,
    LearningRecordCreate,
    LearningRecordOut,
    LearningResourceCreate,
    LearningResourceOut,
    LearningResourceUpdate,
    LearningTaskOut,
    LearningTaskUpdate,
    TaskCompleteResult,
)
from app.schemas.skill import GapAnalysisCreate
from app.services.learning_path_generator import generate_plan
from app.services.skill_dependency_service import (
    DependencyCycleError,
    SkillDependencyService,
)
from app.services.skill_gap_service import SkillGapService
from app.repositories.skill_repository import SkillRepository


DISCLAIMER = "本学习路线由规则算法生成；结果会标注来源，不会伪称大模型输出。"


class LearningService:
    def __init__(self, db: Session):
        self.db = db
        self.deps = SkillDependencyService(db)
        self.gaps = SkillGapService(db)
        self.skills = SkillRepository(db)

    # ---------- paths ----------

    def create_path(self, user: User, payload: LearningPathCreate) -> LearningPathDetail:
        if payload.intensity not in ("light", "medium", "intense"):
            raise HTTPException(status_code=400, detail="intensity 必须是 light/medium/intense")

        try:
            if payload.gap_analysis_id:
                gap_out = self.gaps.get(user, payload.gap_analysis_id)
            else:
                gap_out = self.gaps.analyze(
                    user,
                    GapAnalysisCreate(resume_id=payload.resume_id, job_id=payload.job_id),
                )

            mastered = {
                s.skill_canonical
                for s in self.skills.list_owned(user.id)
                if s.status == "confirmed"
            }
            planned, warnings = generate_plan(
                gap_out.result,
                dep_service=self.deps,
                daily_minutes=payload.daily_minutes,
                intensity=payload.intensity,
                mastered_canonicals=mastered,
            )

            name = payload.name or f"通向岗位 #{payload.job_id} 的学习路线"
            path = LearningPath(
                user_id=user.id,
                name=name,
                job_id=payload.job_id,
                resume_id=payload.resume_id,
                gap_analysis_id=gap_out.id,
                start_date=payload.start_date or date.today(),
                end_date=payload.end_date,
                daily_minutes=payload.daily_minutes,
                intensity=payload.intensity,
                status="not_started",
                plan_source="rule_generated",
                disclaimer=DISCLAIMER,
                snapshot_json=json.dumps(
                    {
                        "gap_analysis_id": gap_out.id,
                        "match_id": gap_out.match_id,
                        "learning_goal": payload.learning_goal,
                        "warnings": warnings,
                    },
                    ensure_ascii=False,
                ),
            )
            self.db.add(path)
            self.db.flush()

            can_to_task: dict[str, LearningTask] = {}
            for i, p in enumerate(planned, start=1):
                task = LearningTask(
                    path_id=path.id,
                    user_id=user.id,
                    title=p.title,
                    skill_name=p.skill_name,
                    skill_canonical=p.skill_canonical,
                    description=p.description,
                    learning_goal=p.learning_goal,
                    sort_order=i,
                    priority=p.priority,
                    estimated_minutes=p.estimated_minutes,
                    completion_criteria=p.completion_criteria,
                    resources_json=json.dumps(p.resources, ensure_ascii=False),
                    status="pending",
                )
                self.db.add(task)
                self.db.flush()
                can_to_task[p.skill_canonical] = task

            self._persist_task_dependencies(path.id, planned, can_to_task)

            self._recalc_progress(path)
            self.db.commit()
            self.db.refresh(path)
        except DependencyCycleError as exc:
            self.db.rollback()
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return self.get_path(user, path.id, extra_warnings=warnings)

    def list_paths(self, user: User) -> list[LearningPathOut]:
        rows = (
            self.db.query(LearningPath)
            .filter(LearningPath.user_id == user.id, LearningPath.is_deleted == 0)
            .order_by(LearningPath.updated_at.desc())
            .all()
        )
        return [self._path_out(r) for r in rows]

    def get_path(
        self, user: User, path_id: int, *, extra_warnings: list[str] | None = None
    ) -> LearningPathDetail:
        path = self._owned_path(user, path_id)
        tasks = self._active_tasks(path.id, user.id)
        dep_map = self._deps_for_path(path.id)
        warnings = list(extra_warnings or [])
        try:
            snap = json.loads(path.snapshot_json or "{}")
            warnings.extend(snap.get("warnings") or [])
        except Exception:  # noqa: BLE001
            pass
        return LearningPathDetail(
            **self._path_out(path).model_dump(),
            tasks=[self._task_out(t, dep_map.get(t.id, [])) for t in tasks],
            dependency_warnings=warnings,
        )

    def update_path(self, user: User, path_id: int, payload: LearningPathUpdate) -> LearningPathOut:
        path = self._owned_path(user, path_id)
        if payload.name is not None:
            path.name = payload.name.strip()
        if payload.daily_minutes is not None:
            path.daily_minutes = payload.daily_minutes
        if payload.intensity is not None:
            if payload.intensity not in ("light", "medium", "intense"):
                raise HTTPException(status_code=400, detail="无效 intensity")
            path.intensity = payload.intensity
        if payload.start_date is not None:
            path.start_date = payload.start_date
        if payload.end_date is not None:
            path.end_date = payload.end_date
        self.db.add(path)
        self.db.commit()
        self.db.refresh(path)
        return self._path_out(path)

    def delete_path(self, user: User, path_id: int) -> None:
        path = self._owned_path(user, path_id)
        path.is_deleted = 1
        self.db.add(path)
        self.db.commit()

    def pause_path(self, user: User, path_id: int) -> LearningPathOut:
        path = self._owned_path(user, path_id)
        if path.status not in ("in_progress", "not_started"):
            raise HTTPException(status_code=400, detail="当前状态不可暂停")
        path.status = "paused"
        self.db.add(path)
        self.db.commit()
        self.db.refresh(path)
        return self._path_out(path)

    def resume_path(self, user: User, path_id: int) -> LearningPathOut:
        path = self._owned_path(user, path_id)
        if path.status not in ("paused", "not_started"):
            raise HTTPException(status_code=400, detail="当前状态不可继续")
        path.status = "in_progress"
        self.db.add(path)
        self.db.commit()
        self.db.refresh(path)
        return self._path_out(path)

    def complete_path(self, user: User, path_id: int) -> LearningPathOut:
        path = self._owned_path(user, path_id)
        self._recalc_progress(path)
        if path.total_tasks > 0 and path.completed_tasks < path.total_tasks:
            # allow complete only if all non-skipped are done? Spec: user can mark path complete
            pass
        path.status = "completed"
        self.db.add(path)
        self.db.commit()
        self.db.refresh(path)
        return self._path_out(path)

    def replan_path(self, user: User, path_id: int) -> LearningPathDetail:
        """Regenerate tasks from latest gap; soft-delete old tasks; recalc progress."""
        old = self._owned_path(user, path_id)
        if not old.resume_id or not old.job_id:
            raise HTTPException(status_code=400, detail="路线缺少简历/岗位，无法重规划")

        try:
            # soft-delete existing tasks
            for t in self._active_tasks(old.id, user.id):
                t.is_deleted = 1
                self.db.add(t)
            # remove deps
            self.db.query(LearningTaskDependency).filter(
                LearningTaskDependency.path_id == old.id
            ).delete()

            payload = LearningPathCreate(
                name=old.name,
                resume_id=old.resume_id,
                job_id=old.job_id,
                gap_analysis_id=None,  # force fresh gap + new Phase3 match
                start_date=old.start_date,
                end_date=old.end_date,
                daily_minutes=old.daily_minutes,
                intensity=old.intensity,
            )
            gap_out = self.gaps.analyze(
                user, GapAnalysisCreate(resume_id=payload.resume_id, job_id=payload.job_id)
            )
            mastered = {
                s.skill_canonical
                for s in self.skills.list_owned(user.id)
                if s.status == "confirmed"
            }
            planned, warnings = generate_plan(
                gap_out.result,
                dep_service=self.deps,
                daily_minutes=old.daily_minutes,
                intensity=old.intensity,
                mastered_canonicals=mastered,
            )
            old.gap_analysis_id = gap_out.id
            old.status = "not_started"
            old.plan_source = "rule_generated"
            old.disclaimer = DISCLAIMER
            old.snapshot_json = json.dumps(
                {
                    "gap_analysis_id": gap_out.id,
                    "match_id": gap_out.match_id,
                    "warnings": warnings,
                    "replanned": True,
                },
                ensure_ascii=False,
            )
            self.db.add(old)
            self.db.flush()

            can_to_task: dict[str, LearningTask] = {}
            for i, p in enumerate(planned, start=1):
                task = LearningTask(
                    path_id=old.id,
                    user_id=user.id,
                    title=p.title,
                    skill_name=p.skill_name,
                    skill_canonical=p.skill_canonical,
                    description=p.description,
                    learning_goal=p.learning_goal,
                    sort_order=i,
                    priority=p.priority,
                    estimated_minutes=p.estimated_minutes,
                    completion_criteria=p.completion_criteria,
                    resources_json="[]",
                    status="pending",
                )
                self.db.add(task)
                self.db.flush()
                can_to_task[p.skill_canonical] = task

            self._persist_task_dependencies(old.id, planned, can_to_task)

            self._recalc_progress(old)
            self.db.commit()
        except DependencyCycleError as exc:
            self.db.rollback()
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return self.get_path(user, old.id, extra_warnings=warnings)

    # ---------- tasks ----------

    def list_tasks(self, user: User, path_id: int | None = None) -> list[LearningTaskOut]:
        q = self.db.query(LearningTask).filter(
            LearningTask.user_id == user.id, LearningTask.is_deleted == 0
        )
        if path_id is not None:
            self._owned_path(user, path_id)
            q = q.filter(LearningTask.path_id == path_id)
        rows = q.order_by(LearningTask.path_id.asc(), LearningTask.sort_order.asc()).all()
        # batch deps
        path_ids = {r.path_id for r in rows}
        dep_map: dict[int, list[int]] = {}
        for pid in path_ids:
            dep_map.update(self._deps_for_path(pid))
        return [self._task_out(t, dep_map.get(t.id, [])) for t in rows]

    def get_task(self, user: User, task_id: int) -> LearningTaskOut:
        task = self._owned_task(user, task_id)
        deps = self._deps_for_path(task.path_id).get(task.id, [])
        return self._task_out(task, deps)

    def update_task(self, user: User, task_id: int, payload: LearningTaskUpdate) -> LearningTaskOut:
        task = self._owned_task(user, task_id)
        if payload.title is not None:
            task.title = payload.title.strip()
        if payload.description is not None:
            task.description = payload.description
        if payload.learning_goal is not None:
            task.learning_goal = payload.learning_goal
        if payload.estimated_minutes is not None:
            task.estimated_minutes = payload.estimated_minutes
        if payload.notes is not None:
            task.notes = payload.notes
        if payload.sort_order is not None:
            task.sort_order = payload.sort_order
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)
        return self.get_task(user, task.id)

    def start_task(self, user: User, task_id: int) -> LearningTaskOut:
        task = self._owned_task(user, task_id)
        if task.status in ("completed", "skipped"):
            raise HTTPException(status_code=400, detail="已结束的任务不能开始")
        # check deps completed
        deps = self._deps_for_path(task.path_id).get(task.id, [])
        if deps:
            unfinished = (
                self.db.query(LearningTask)
                .filter(
                    LearningTask.id.in_(deps),
                    LearningTask.is_deleted == 0,
                    LearningTask.status != "completed",
                )
                .count()
            )
            if unfinished:
                raise HTTPException(status_code=400, detail="请先完成前置任务")
        task.status = "learning"
        task.started_at = task.started_at or datetime.now(timezone.utc)
        path = self._owned_path(user, task.path_id)
        if path.status in ("not_started", "paused"):
            path.status = "in_progress"
            self.db.add(path)
        # optionally mark skill as learning — but NOT confirmed
        skill = self.skills.get_by_canonical(user.id, task.skill_canonical)
        if skill and skill.status not in ("confirmed", "learning"):
            from_status, from_source = skill.status, skill.source
            skill.status = "learning"
            self.skills.save(skill)
            from app.models.skill import SkillHistory

            self.skills.add_history(
                SkillHistory(
                    user_skill_id=skill.id,
                    user_id=user.id,
                    skill_canonical=skill.skill_canonical,
                    from_status=from_status,
                    to_status="learning",
                    from_source=from_source,
                    to_source=skill.source,
                    note="开始学习任务（未自动确认掌握）",
                )
            )
        self.db.add(task)
        self.db.commit()
        return self.get_task(user, task.id)

    def complete_task(self, user: User, task_id: int) -> TaskCompleteResult:
        task = self._owned_task(user, task_id)
        if task.status == "skipped":
            raise HTTPException(status_code=400, detail="已跳过的任务不能标记完成")
        task.status = "completed"
        task.completed_at = datetime.now(timezone.utc)
        if not task.started_at:
            task.started_at = task.completed_at
        self.db.add(task)
        path = self._owned_path(user, task.path_id)
        self._recalc_progress(path)
        self.db.commit()
        self.db.refresh(path)
        return TaskCompleteResult(
            task=self.get_task(user, task.id),
            path=self._path_out(path),
        )

    def skip_task(self, user: User, task_id: int) -> TaskCompleteResult:
        task = self._owned_task(user, task_id)
        task.status = "skipped"
        self.db.add(task)
        path = self._owned_path(user, task.path_id)
        self._recalc_progress(path)  # skipped NOT counted as completed
        self.db.commit()
        self.db.refresh(path)
        return TaskCompleteResult(
            task=self.get_task(user, task.id),
            path=self._path_out(path),
            confirm_skill_hint="任务已跳过，不计入已完成任务数。",
        )

    def add_record(self, user: User, task_id: int, payload: LearningRecordCreate) -> LearningRecordOut:
        task = self._owned_task(user, task_id)
        rec = LearningRecord(
            task_id=task.id,
            path_id=task.path_id,
            user_id=user.id,
            study_date=payload.study_date or date.today(),
            duration_minutes=payload.duration_minutes,
            notes=payload.notes,
            outcome=payload.outcome,
            self_rating=payload.self_rating,
            practice_url=payload.practice_url,
        )
        self.db.add(rec)
        task.actual_minutes = (task.actual_minutes or 0) + payload.duration_minutes
        if payload.notes:
            task.notes = ((task.notes or "") + "\n" + payload.notes).strip()
        self.db.add(task)
        self.db.commit()
        self.db.refresh(rec)
        return LearningRecordOut(
            id=rec.id,
            task_id=rec.task_id,
            path_id=rec.path_id,
            study_date=rec.study_date,
            duration_minutes=rec.duration_minutes,
            notes=rec.notes,
            outcome=rec.outcome,
            self_rating=rec.self_rating,
            practice_url=rec.practice_url,
            created_at=rec.created_at,
        )

    # ---------- resources ----------

    def list_resources(self, user: User) -> list[LearningResourceOut]:
        rows = (
            self.db.query(LearningResource)
            .filter(LearningResource.user_id == user.id, LearningResource.is_deleted == 0)
            .order_by(LearningResource.updated_at.desc())
            .all()
        )
        return [self._res_out(r) for r in rows]

    def create_resource(self, user: User, payload: LearningResourceCreate) -> LearningResourceOut:
        if payload.task_id is not None:
            self._owned_task(user, payload.task_id)
        row = LearningResource(
            user_id=user.id,
            task_id=payload.task_id,
            name=payload.name.strip(),
            resource_type=payload.resource_type,
            category=payload.category,
            url=payload.url,
            description=payload.description,
            source="user",
            is_favorite=1 if payload.is_favorite else 0,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return self._res_out(row)

    def update_resource(
        self, user: User, resource_id: int, payload: LearningResourceUpdate
    ) -> LearningResourceOut:
        row = self._owned_resource(user, resource_id)
        if payload.name is not None:
            row.name = payload.name.strip()
        if payload.resource_type is not None:
            row.resource_type = payload.resource_type
        if payload.category is not None:
            row.category = payload.category
        if payload.url is not None:
            row.url = payload.url
        if payload.description is not None:
            row.description = payload.description
        if payload.is_favorite is not None:
            row.is_favorite = 1 if payload.is_favorite else 0
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return self._res_out(row)

    def delete_resource(self, user: User, resource_id: int) -> None:
        row = self._owned_resource(user, resource_id)
        row.is_deleted = 1
        self.db.add(row)
        self.db.commit()

    def _persist_task_dependencies(
        self,
        path_id: int,
        planned: list,
        can_to_task: dict[str, LearningTask],
    ) -> None:
        """Insert all task deps atomically; any cycle fails the whole batch."""
        edges: list[tuple[int, int]] = []
        pending: list[tuple[int, int]] = []
        for p in planned:
            task = can_to_task[p.skill_canonical]
            for dep_can in p.depends_on_canonicals:
                dep_task = can_to_task.get(dep_can)
                if not dep_task:
                    continue
                edge = (task.id, dep_task.id)
                if self.deps.would_create_cycle(edges, edge):
                    raise DependencyCycleError(
                        f"检测到任务依赖循环：{task.title} → {dep_task.title}"
                    )
                edges.append(edge)
                pending.append(edge)

        self.deps.assert_no_cycle_in_batch(edges)
        for task_id, dep_id in pending:
            self.db.add(
                LearningTaskDependency(
                    path_id=path_id,
                    task_id=task_id,
                    depends_on_task_id=dep_id,
                )
            )

    # ---------- progress ----------

    def _recalc_progress(self, path: LearningPath) -> None:
        """Progress based on current active tasks only. Skipped ≠ completed."""
        tasks = (
            self.db.query(LearningTask)
            .filter(
                LearningTask.path_id == path.id,
                LearningTask.user_id == path.user_id,
                LearningTask.is_deleted == 0,
            )
            .all()
        )
        total = len(tasks)
        completed = sum(1 for t in tasks if t.status == "completed")
        path.total_tasks = total
        path.completed_tasks = completed
        path.progress_percent = (
            Decimal("0.00")
            if total == 0
            else Decimal(str(round(completed / total * 100, 2)))
        )
        self.db.add(path)

    def _owned_path(self, user: User, path_id: int) -> LearningPath:
        row = (
            self.db.query(LearningPath)
            .filter(
                LearningPath.id == path_id,
                LearningPath.user_id == user.id,
                LearningPath.is_deleted == 0,
            )
            .first()
        )
        if not row:
            raise HTTPException(status_code=404, detail="学习路线不存在或无权访问")
        return row

    def _owned_task(self, user: User, task_id: int) -> LearningTask:
        row = (
            self.db.query(LearningTask)
            .filter(
                LearningTask.id == task_id,
                LearningTask.user_id == user.id,
                LearningTask.is_deleted == 0,
            )
            .first()
        )
        if not row:
            raise HTTPException(status_code=404, detail="学习任务不存在或无权访问")
        return row

    def _owned_resource(self, user: User, resource_id: int) -> LearningResource:
        row = (
            self.db.query(LearningResource)
            .filter(
                LearningResource.id == resource_id,
                LearningResource.user_id == user.id,
                LearningResource.is_deleted == 0,
            )
            .first()
        )
        if not row:
            raise HTTPException(status_code=404, detail="学习资源不存在或无权访问")
        return row

    def _active_tasks(self, path_id: int, user_id: int) -> list[LearningTask]:
        return (
            self.db.query(LearningTask)
            .filter(
                LearningTask.path_id == path_id,
                LearningTask.user_id == user_id,
                LearningTask.is_deleted == 0,
            )
            .order_by(LearningTask.sort_order.asc())
            .all()
        )

    def _deps_for_path(self, path_id: int) -> dict[int, list[int]]:
        rows = (
            self.db.query(LearningTaskDependency)
            .filter(LearningTaskDependency.path_id == path_id)
            .all()
        )
        out: dict[int, list[int]] = {}
        for r in rows:
            out.setdefault(r.task_id, []).append(r.depends_on_task_id)
        return out

    def _path_out(self, path: LearningPath) -> LearningPathOut:
        return LearningPathOut(
            id=path.id,
            name=path.name,
            job_id=path.job_id,
            resume_id=path.resume_id,
            gap_analysis_id=path.gap_analysis_id,
            start_date=path.start_date,
            end_date=path.end_date,
            daily_minutes=path.daily_minutes,
            intensity=path.intensity,
            total_tasks=path.total_tasks,
            completed_tasks=path.completed_tasks,
            progress_percent=float(path.progress_percent or 0),
            status=path.status,
            plan_source=path.plan_source,
            disclaimer=path.disclaimer,
            created_at=path.created_at,
            updated_at=path.updated_at,
        )

    def _task_out(self, task: LearningTask, deps: list[int]) -> LearningTaskOut:
        try:
            embedded = json.loads(task.resources_json or "[]")
            if not isinstance(embedded, list):
                embedded = []
        except Exception:  # noqa: BLE001
            embedded = []

        linked_rows = (
            self.db.query(LearningResource)
            .filter(
                LearningResource.user_id == task.user_id,
                LearningResource.task_id == task.id,
                LearningResource.is_deleted == 0,
            )
            .order_by(LearningResource.created_at.asc())
            .all()
        )
        linked = [self._res_out(row).model_dump(mode="json") for row in linked_rows]

        seen_ids: set[int] = set()
        resources: list = []
        for item in linked + embedded:
            if isinstance(item, dict) and item.get("id") is not None:
                try:
                    rid = int(item["id"])
                except (TypeError, ValueError):
                    resources.append(item)
                    continue
                if rid in seen_ids:
                    continue
                seen_ids.add(rid)
            resources.append(item)

        return LearningTaskOut(
            id=task.id,
            path_id=task.path_id,
            title=task.title,
            skill_name=task.skill_name,
            skill_canonical=task.skill_canonical,
            description=task.description,
            learning_goal=task.learning_goal,
            sort_order=task.sort_order,
            priority=task.priority,
            estimated_minutes=task.estimated_minutes,
            actual_minutes=task.actual_minutes,
            completion_criteria=task.completion_criteria,
            resources=resources,
            status=task.status,
            notes=task.notes,
            started_at=task.started_at,
            completed_at=task.completed_at,
            depends_on_task_ids=deps,
            created_at=task.created_at,
            updated_at=task.updated_at,
        )

    @staticmethod
    def _res_out(row: LearningResource) -> LearningResourceOut:
        return LearningResourceOut(
            id=row.id,
            task_id=row.task_id,
            name=row.name,
            resource_type=row.resource_type,
            category=row.category,
            url=row.url,
            description=row.description,
            source=row.source,
            is_favorite=bool(row.is_favorite),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
