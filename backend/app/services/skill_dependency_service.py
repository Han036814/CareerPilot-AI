"""Skill prerequisite graph: topo sort + cycle detection (rule-based)."""

from __future__ import annotations

from collections import defaultdict, deque

from sqlalchemy.orm import Session

from app.models.skill import SkillDependency
from app.services.matching_engine import canonicalize_skill


class DependencyCycleError(ValueError):
    """Raised when a skill or task dependency graph contains a cycle."""


class SkillDependencyService:
    def __init__(self, db: Session):
        self.db = db

    def active_edges(self) -> list[tuple[str, str]]:
        rows = (
            self.db.query(SkillDependency)
            .filter(SkillDependency.is_active == 1)
            .all()
        )
        edges = []
        for r in rows:
            a = canonicalize_skill(r.skill_canonical)
            b = canonicalize_skill(r.depends_on_canonical)
            if a and b and a != b:
                edges.append((a, b))  # a depends on b
        return edges

    def expand_with_prereqs(self, targets: list[str]) -> tuple[list[str], list[str]]:
        """Return ordered skills (prereqs first).

        Raises DependencyCycleError on direct or indirect cycles.
        Does not soft-skip cyclic edges.
        """
        edges = self.active_edges()
        prereq: dict[str, set[str]] = defaultdict(set)
        for skill, dep in edges:
            prereq[skill].add(dep)

        needed: set[str] = set()
        warnings: list[str] = []

        def dfs(node: str, stack: list[str]) -> None:
            can = canonicalize_skill(node)
            if not can:
                return
            if can in stack:
                cycle_path = " → ".join(stack[stack.index(can) :] + [can])
                raise DependencyCycleError(f"检测到技能依赖循环：{cycle_path}")
            if can in needed:
                return
            stack.append(can)
            for p in prereq.get(can, set()):
                dfs(p, stack)
            stack.pop()
            needed.add(can)

        for t in targets:
            dfs(t, [])

        # Kahn topo among needed — incomplete order also means a cycle
        indeg = {n: 0 for n in needed}
        children: dict[str, set[str]] = defaultdict(set)
        for skill in needed:
            for p in prereq.get(skill, set()):
                if p in needed:
                    indeg[skill] = indeg.get(skill, 0) + 1
                    children[p].add(skill)

        q = deque([n for n, d in indeg.items() if d == 0])
        ordered: list[str] = []
        while q:
            n = q.popleft()
            ordered.append(n)
            for ch in children.get(n, set()):
                indeg[ch] -= 1
                if indeg[ch] == 0:
                    q.append(ch)

        if len(ordered) < len(needed):
            leftovers = [n for n in needed if n not in ordered]
            raise DependencyCycleError(
                f"检测到技能依赖循环，无法完成拓扑排序：{', '.join(leftovers)}"
            )

        return ordered, warnings

    @staticmethod
    def would_create_cycle(edges: list[tuple[int, int]], new_edge: tuple[int, int]) -> bool:
        """Task-id edges: (task, depends_on). True if adding new_edge creates a cycle."""
        graph: dict[int, set[int]] = defaultdict(set)
        for a, b in edges:
            graph[a].add(b)
        a, b = new_edge
        graph[a].add(b)

        seen: set[int] = set()
        stack = [b]
        while stack:
            cur = stack.pop()
            if cur == a:
                return True
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(graph.get(cur, set()))
        return False

    @staticmethod
    def assert_no_cycle_in_batch(edges: list[tuple[int, int]]) -> None:
        """Fail if the full edge set contains any cycle (direct or indirect)."""
        nodes: set[int] = set()
        for a, b in edges:
            nodes.add(a)
            nodes.add(b)

        # edge a→b means a depends on b, so b must come before a.
        children: dict[int, set[int]] = defaultdict(set)
        indeg = {n: 0 for n in nodes}
        for a, b in edges:
            children[b].add(a)
            indeg[a] = indeg.get(a, 0) + 1
            indeg.setdefault(b, indeg.get(b, 0))

        q = deque([n for n, d in indeg.items() if d == 0])
        seen = 0
        while q:
            n = q.popleft()
            seen += 1
            for ch in children.get(n, set()):
                indeg[ch] -= 1
                if indeg[ch] == 0:
                    q.append(ch)
        if seen < len(nodes):
            raise DependencyCycleError("检测到任务依赖循环，整批依赖不能保存")
