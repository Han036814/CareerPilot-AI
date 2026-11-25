"""Deterministic skill category mapping for Phase 5 (rule-based, not LLM)."""

from __future__ import annotations

from app.services.matching_engine import canonicalize_skill


# canonical (or substring keyword) -> category
_CATEGORY_MAP: dict[str, str] = {
    "python": "programming_language",
    "java": "programming_language",
    "javascript": "programming_language",
    "typescript": "programming_language",
    "go": "programming_language",
    "rust": "programming_language",
    "c++": "programming_language",
    "c#": "programming_language",
    "fastapi": "backend",
    "django": "backend",
    "flask": "backend",
    "spring": "backend",
    "node.js": "backend",
    "restful api": "backend",
    "vue": "frontend",
    "react": "frontend",
    "html": "frontend",
    "css": "frontend",
    "mysql": "database",
    "postgresql": "database",
    "mongodb": "database",
    "redis": "database",
    "sql": "database",
    "数据库基础": "database",
    "索引和事务": "database",
    "数据库性能优化": "database",
    "git": "devtools",
    "git分支管理": "devtools",
    "团队协作": "devtools",
    "docker": "devops",
    "kubernetes": "devops",
    "linux": "devops",
    "pytest": "testing",
    "junit": "testing",
    "敏捷": "project_mgmt",
    "scrum": "project_mgmt",
    "沟通": "soft_skill",
    "团队合作": "soft_skill",
}


def infer_category(skill_name: str) -> str:
    can = canonicalize_skill(skill_name)
    if can in _CATEGORY_MAP:
        return _CATEGORY_MAP[can]
    for key, cat in _CATEGORY_MAP.items():
        if key in can or can in key:
            return cat
    return "other"
