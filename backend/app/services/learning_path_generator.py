"""Deterministic learning-path planner (rule-generated, not LLM)."""

from __future__ import annotations

from dataclasses import dataclass

from app.schemas.skill import GapAnalysisResult
from app.services.matching_engine import canonicalize_skill
from app.services.skill_dependency_service import SkillDependencyService


PRACTICE_TEMPLATES: dict[str, list[str]] = {
    "python": [
        "编写数据处理脚本（读写 CSV/JSON）",
        "实现文件上传与异常处理逻辑",
    ],
    "fastapi": [
        "实现 CRUD REST 接口",
        "实现 JWT 认证中间件",
        "实现数据库关联查询接口",
    ],
    "mysql": [
        "编写多表关联查询",
        "创建索引并用 EXPLAIN 验证",
        "实现事务提交与回滚",
    ],
    "git": [
        "练习分支创建、合并与冲突解决",
    ],
    "docker": [
        "为现有服务编写 Dockerfile 并本地运行",
    ],
    "vue": [
        "实现列表页 + 表单提交的前端页面",
    ],
}


@dataclass
class PlannedTask:
    title: str
    skill_name: str
    skill_canonical: str
    description: str
    learning_goal: str
    priority: str
    estimated_minutes: int
    completion_criteria: str
    resources: list[dict]
    depends_on_canonicals: list[str]


def _minutes_for_intensity(base: int, intensity: str) -> int:
    if intensity == "light":
        return max(30, int(base * 0.75))
    if intensity == "intense":
        return int(base * 1.25)
    return base


def generate_plan(
    gap: GapAnalysisResult,
    *,
    dep_service: SkillDependencyService,
    daily_minutes: int,
    intensity: str,
    mastered_canonicals: set[str],
) -> tuple[list[PlannedTask], list[str]]:
    """Build ordered tasks from gap priorities + skill dependency graph."""
    warnings: list[str] = []
    candidates: list[tuple[str, str, str]] = []  # name, canonical, priority

    for item in gap.to_improve:
        if item.canonical in mastered_canonicals:
            continue
        candidates.append((item.skill, item.canonical, item.priority))
    for item in gap.insufficient:
        if item.canonical in mastered_canonicals:
            continue
        candidates.append((item.skill, item.canonical, "medium"))

    # dedupe by canonical keeping highest priority
    prio_rank = {"high": 0, "medium": 1, "low": 2}
    best: dict[str, tuple[str, str]] = {}
    for name, can, pr in candidates:
        can = canonicalize_skill(can)
        if not can:
            continue
        if can not in best or prio_rank.get(pr, 9) < prio_rank.get(best[can][1], 9):
            best[can] = (name, pr)

    if not best:
        warnings.append("当前差距分析没有待学习技能，未生成任务")
        return [], warnings

    ordered, dep_warnings = dep_service.expand_with_prereqs(list(best.keys()))
    warnings.extend(dep_warnings)

    # filter mastered prereqs out of task list but keep them as satisfied
    task_cans = [c for c in ordered if c not in mastered_canonicals]
    # ensure original targets present
    for can in best:
        if can not in mastered_canonicals and can not in task_cans:
            task_cans.append(can)

    base = 60 if daily_minutes >= 45 else 40
    est = _minutes_for_intensity(base, intensity)

    # map canonical -> depends_on among planned tasks
    edges = dep_service.active_edges()
    prereq_map: dict[str, list[str]] = {}
    for skill, dep in edges:
        if skill in task_cans and dep in task_cans:
            prereq_map.setdefault(skill, []).append(dep)

    planned: list[PlannedTask] = []
    seen: set[str] = set()
    for can in task_cans:
        if can in seen:
            continue
        seen.add(can)
        name, pr = best.get(can, (can, "medium"))
        practices = PRACTICE_TEMPLATES.get(can, [f"完成与「{name}」相关的小练习并记录笔记"])
        planned.append(
            PlannedTask(
                title=f"学习 {name}",
                skill_name=name,
                skill_canonical=can,
                description=(
                    f"规则建议：围绕岗位差距学习「{name}」。"
                    f"实践建议：{'；'.join(practices)}。"
                    "（规则模板，非大模型生成）"
                ),
                learning_goal=f"能够在简历或项目中真实体现「{name}」的使用",
                priority=pr,
                estimated_minutes=est,
                completion_criteria="完成实践练习并填写学习笔记；掌握确认需用户另行操作",
                resources=[],  # no fabricated URLs
                depends_on_canonicals=prereq_map.get(can, []),
            )
        )

    return planned, warnings
