"""Centralized rule-matching configuration (Phase 3).

Not an LLM. Algorithm version is snapshotted into each match record.
"""

from __future__ import annotations

from typing import Final


ALGORITHM_VERSION: Final[str] = "rule-match-v1"

# Weights must sum to 1.0
MATCH_WEIGHTS: Final[dict[str, float]] = {
    "skills": 0.35,
    "work_experience": 0.20,
    "education": 0.15,
    "projects": 0.20,
    "keywords": 0.10,
}

DIMENSION_MAX_SCORE: Final[float] = 100.0

MATCH_LEVELS: Final[list[tuple[float, float, str]]] = [
    (90.0, 100.0, "高度匹配"),
    (80.0, 89.999, "较高匹配"),
    (60.0, 79.999, "一般匹配"),
    (0.0, 59.999, "匹配度较低"),
]

# Canonical skill -> synonyms (lowercase keys). Explicitly maintained; no guessing.
SKILL_SYNONYMS: Final[dict[str, list[str]]] = {
    "python": ["python3", "py"],
    "fastapi": ["fast api"],
    "django": [],
    "flask": [],
    "vue": ["vue3", "vue.js", "vuejs"],
    "react": ["react.js", "reactjs"],
    "javascript": ["js", "es6"],
    "typescript": ["ts"],
    "mysql": ["mariadb"],
    "postgresql": ["postgres", "pgsql"],
    "redis": [],
    "mongodb": ["mongo"],
    "docker": [],
    "kubernetes": ["k8s"],
    "linux": [],
    "git": [],
    "langchain": ["lang chain"],
    "numpy": [],
    "pandas": [],
    "java": [],
    "spring": ["spring boot", "springboot"],
    "sql": [],
    "html": ["html5"],
    "css": ["css3"],
    "node.js": ["nodejs", "node"],
}

# Education rank for comparison (higher = stronger)
EDUCATION_RANK: Final[dict[str, int]] = {
    "初中": 1,
    "高中": 2,
    "中专": 2,
    "大专": 3,
    "专科": 3,
    "本科": 4,
    "学士": 4,
    "bachelor": 4,
    "硕士": 5,
    "研究生": 5,
    "master": 5,
    "博士": 6,
    "phd": 6,
    "博士后": 7,
}

DISCLAIMER: Final[str] = "本报告由规则匹配算法生成，不代表大模型 AI 分析结果。"


def match_level_for_score(score: float) -> str:
    for low, high, label in MATCH_LEVELS:
        if low <= score <= high + 1e-9:
            return label
    return "匹配度较低"


def weights_snapshot() -> dict[str, float]:
    return dict(MATCH_WEIGHTS)
