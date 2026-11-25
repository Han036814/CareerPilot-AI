"""Deterministic resume–job matching engine (rule-match-v1).

No randomness. No LLM. Missing resume info is marked insufficient, never assumed OK.
"""

from __future__ import annotations

import json
import re
from typing import Any

from app.core.matching_config import (
    ALGORITHM_VERSION,
    DIMENSION_MAX_SCORE,
    DISCLAIMER,
    EDUCATION_RANK,
    MATCH_WEIGHTS,
    SKILL_SYNONYMS,
    match_level_for_score,
    weights_snapshot,
)
from app.schemas.job import JobOut
from app.schemas.matching import (
    DimensionScore,
    MatchReport,
    SkillEvidence,
    SkillGapReport,
)
from app.schemas.resume import ResumeStructuredContent


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _build_synonym_index() -> dict[str, str]:
    """Map any alias/canonical -> canonical key."""
    idx: dict[str, str] = {}
    for canonical, aliases in SKILL_SYNONYMS.items():
        c = _norm(canonical)
        idx[c] = c
        for a in aliases:
            idx[_norm(a)] = c
    return idx


_SYN_INDEX = _build_synonym_index()


def canonicalize_skill(name: str) -> str:
    n = _norm(name)
    if not n:
        return ""
    if n in _SYN_INDEX:
        return _SYN_INDEX[n]
    # also try without punctuation
    compact = re.sub(r"[.\-_/]+", "", n)
    if compact in _SYN_INDEX:
        return _SYN_INDEX[compact]
    return n


def collect_resume_skill_mentions(content: ResumeStructuredContent) -> dict[str, list[str]]:
    """canonical -> list of evidence source labels."""
    found: dict[str, list[str]] = {}

    def add(raw: str, source: str) -> None:
        can = canonicalize_skill(raw)
        if not can:
            return
        found.setdefault(can, [])
        if source not in found[can]:
            found[can].append(source)

    for sk in content.skills:
        if sk.name:
            add(sk.name, "skills")
    for w in content.work_experience:
        blob = f"{w.title} {w.description}"
        for token in _tokenize_tech(blob):
            add(token, "work_experience")
    for p in content.projects:
        blob = f"{p.name} {p.role} {p.description}"
        for token in _tokenize_tech(blob):
            add(token, "projects")
    if content.self_evaluation:
        for token in _tokenize_tech(content.self_evaluation):
            add(token, "self_evaluation")
    return found


def _tokenize_tech(text: str) -> list[str]:
    # Split by common separators; also keep multi-word known skills via synonym keys
    parts = re.split(r"[,，、;/|｜\n]+|\s{2,}", text or "")
    tokens: list[str] = []
    for p in parts:
        t = p.strip()
        if 1 < len(t) <= 40:
            tokens.append(t)
    # also scan for known synonym strings inside free text
    lower = _norm(text)
    for alias, canonical in _SYN_INDEX.items():
        if alias and alias in lower:
            tokens.append(alias)
    return tokens


def _education_rank(text: str | None) -> int | None:
    if not text:
        return None
    t = _norm(text)
    best: int | None = None
    for key, rank in EDUCATION_RANK.items():
        if key in t:
            best = rank if best is None else max(best, rank)
    return best


def _estimate_years_from_resume(content: ResumeStructuredContent) -> tuple[float | None, list[str]]:
    """Best-effort years from work date ranges; None if insufficient."""
    evidence: list[str] = []
    total_months = 0
    dated = 0
    for w in content.work_experience:
        months = _span_months(w.start_date, w.end_date)
        if months is not None:
            dated += 1
            total_months += months
            evidence.append(f"{w.company or '未命名公司'}: {w.start_date}-{w.end_date} ≈ {months} 月")
    if dated == 0:
        return None, ["简历工作经历缺少可解析的起止时间，工作年限视为信息不足"]
    years = round(total_months / 12.0, 1)
    evidence.append(f"估算总工作年限约 {years} 年（基于 {dated} 段可解析经历）")
    return years, evidence


def _span_months(start: str, end: str) -> int | None:
    s = _parse_ym(start)
    e = _parse_ym(end) if end and end not in ("至今", "现在", "present", "Present", "now") else _now_ym()
    if not s or not e:
        return None
    months = (e[0] - s[0]) * 12 + (e[1] - s[1])
    return max(months, 0)


def _parse_ym(text: str) -> tuple[int, int] | None:
    if not text:
        return None
    m = re.search(r"(20\d{2}|19\d{2})[./年\-](\d{1,2})", text)
    if not m:
        m2 = re.search(r"(20\d{2}|19\d{2})", text)
        if m2:
            return int(m2.group(1)), 1
        return None
    return int(m.group(1)), int(m.group(2))


def _now_ym() -> tuple[int, int]:
    from datetime import date

    d = date.today()
    return d.year, d.month


def score_skills(
    content: ResumeStructuredContent, required: list[str], nice: list[str]
) -> tuple[DimensionScore, SkillGapReport]:
    mentions = collect_resume_skill_mentions(content)
    possessed: list[SkillEvidence] = []
    missing: list[SkillEvidence] = []
    nice_ok: list[SkillEvidence] = []
    nice_miss: list[SkillEvidence] = []

    req_cans: list[str] = []
    for raw in required:
        can = canonicalize_skill(raw)
        if not can:
            continue
        req_cans.append(can)
        if can in mentions:
            possessed.append(
                SkillEvidence(
                    skill=raw,
                    canonical=can,
                    matched=True,
                    sources=mentions[can],
                    note=f"在简历字段 {', '.join(mentions[can])} 中体现",
                )
            )
        else:
            missing.append(
                SkillEvidence(
                    skill=raw,
                    canonical=can,
                    matched=False,
                    sources=[],
                    note="简历未体现该技能（不等于用户一定不具备）",
                )
            )

    for raw in nice:
        can = canonicalize_skill(raw)
        if not can:
            continue
        if can in mentions:
            nice_ok.append(
                SkillEvidence(skill=raw, canonical=can, matched=True, sources=mentions[can], note="加分技能已体现")
            )
        else:
            nice_miss.append(
                SkillEvidence(skill=raw, canonical=can, matched=False, note="加分技能未体现")
            )

    req_total = len(req_cans)
    evidenced = len(possessed)
    if req_total == 0:
        score = 50.0
        status = "insufficient_info"
        summary = "岗位未填写必需技能，技能维度信息不足，给予中性分 50"
        evidence = ["岗位 required_skills 为空"]
        gaps = ["请补充岗位必需技能后再匹配"]
        coverage = 0.0
    else:
        coverage = evidenced / req_total
        # nice-to-have bonus up to +10
        bonus = 0.0
        if nice:
            bonus = min(10.0, 10.0 * (len(nice_ok) / max(len(nice), 1)))
        score = min(100.0, round(coverage * 90.0 + bonus, 2))
        status = "ok" if evidenced == req_total else ("partial" if evidenced else "ok")
        summary = f"必需技能覆盖 {evidenced}/{req_total}（{coverage:.0%}），加分技能 {len(nice_ok)}/{len(nice) if nice else 0}"
        evidence = [f"{e.skill}: {e.note}" for e in possessed]
        gaps = [f"{e.skill}: {e.note}" for e in missing]

    suggestions = []
    for m in missing:
        suggestions.append(
            f"岗位要求「{m.skill}」在简历中未体现：若实际使用过，请补充到技能或项目技术栈；"
            f"若尚未掌握，可安排相关学习与练习。"
        )

    gap = SkillGapReport(
        required_total=req_total,
        evidenced_count=evidenced,
        missing_count=len(missing),
        coverage_rate=round(coverage * 100.0, 2) if req_total else 0.0,
        possessed=possessed,
        missing_required=missing,
        nice_to_have_covered=nice_ok,
        nice_to_have_missing=nice_miss,
        needs_manual_confirm=missing[:],  # unproven ≠ incapable
        learning_suggestions=suggestions,
        disclaimer=DISCLAIMER,
    )

    weight = MATCH_WEIGHTS["skills"]
    dim = DimensionScore(
        key="skills",
        label="技能匹配",
        score=score,
        max_score=DIMENSION_MAX_SCORE,
        weight=weight,
        weighted_score=round(score * weight, 2),
        summary=summary,
        evidence=evidence,
        gaps=gaps,
        status=status,
    )
    return dim, gap


def score_education(content: ResumeStructuredContent, job_edu: str | None) -> DimensionScore:
    weight = MATCH_WEIGHTS["education"]
    req = _education_rank(job_edu)
    # highest education from resume
    resume_rank: int | None = None
    evidence: list[str] = []
    for edu in content.education:
        blob = f"{edu.degree} {edu.school} {edu.major}"
        r = _education_rank(blob)
        if r is not None:
            resume_rank = r if resume_rank is None else max(resume_rank, r)
            evidence.append(f"教育经历：{blob.strip()} → 等级 {r}")

    if not job_edu:
        return DimensionScore(
            key="education",
            label="学历匹配",
            score=50.0,
            weight=weight,
            weighted_score=round(50.0 * weight, 2),
            summary="岗位未填写学历要求，信息不足，中性分 50",
            evidence=["education_requirement 为空"],
            gaps=["请补充岗位学历要求"],
            status="insufficient_info",
        )
    if resume_rank is None:
        return DimensionScore(
            key="education",
            label="学历匹配",
            score=0.0,
            weight=weight,
            weighted_score=0.0,
            summary="简历教育经历无法识别学历层次，记为信息不足（不计满足）",
            evidence=evidence or ["简历无教育经历或无法解析学历关键词"],
            gaps=[f"岗位要求：{job_edu}"],
            status="insufficient_info",
        )
    if resume_rank >= req:
        score = 100.0
        summary = f"简历学历等级 {resume_rank} ≥ 岗位要求等级 {req}（{job_edu}）"
        gaps: list[str] = []
        status = "ok"
    else:
        score = max(0.0, round(100.0 * resume_rank / req, 2))
        summary = f"简历学历等级 {resume_rank} < 岗位要求等级 {req}（{job_edu}）"
        gaps = [f"岗位要求 {job_edu}，简历未达到"]
        status = "partial"
    return DimensionScore(
        key="education",
        label="学历匹配",
        score=score,
        weight=weight,
        weighted_score=round(score * weight, 2),
        summary=summary,
        evidence=evidence,
        gaps=gaps,
        status=status,
    )


def score_work_experience(content: ResumeStructuredContent, years_min: int | None, years_max: int | None, years_text: str | None) -> DimensionScore:
    weight = MATCH_WEIGHTS["work_experience"]
    years, evidence = _estimate_years_from_resume(content)
    req_min = years_min
    if req_min is None and years_text:
        m = re.search(r"(\d+)\s*[-–—到至]?\s*(\d+)?", years_text)
        if m:
            req_min = int(m.group(1))
            if m.group(2):
                years_max = years_max or int(m.group(2))

    if req_min is None and not years_text:
        return DimensionScore(
            key="work_experience",
            label="工作经验",
            score=50.0,
            weight=weight,
            weighted_score=round(50.0 * weight, 2),
            summary="岗位未填写工作年限要求，信息不足，中性分 50",
            evidence=["years_min/years_text 为空"],
            gaps=[],
            status="insufficient_info",
        )
    if years is None:
        return DimensionScore(
            key="work_experience",
            label="工作经验",
            score=0.0,
            weight=weight,
            weighted_score=0.0,
            summary="无法从简历估算工作年限，记为信息不足（不计满足）",
            evidence=evidence,
            gaps=[f"岗位要求年限：{years_text or req_min}"],
            status="insufficient_info",
        )

    assert req_min is not None
    if years >= req_min:
        score = 100.0
        if years_max is not None and years > years_max + 5:
            score = 90.0  # overqualified mild penalty
        summary = f"估算年限 {years} 年，满足岗位最低 {req_min} 年"
        gaps: list[str] = []
        status = "ok"
    else:
        score = max(0.0, round(100.0 * years / max(req_min, 1), 2))
        summary = f"估算年限 {years} 年，低于岗位最低 {req_min} 年"
        gaps = [f"建议补充可验证的工作时间或相关实习经历（真实信息）"]
        status = "partial"
    return DimensionScore(
        key="work_experience",
        label="工作经验",
        score=score,
        weight=weight,
        weighted_score=round(score * weight, 2),
        summary=summary,
        evidence=evidence,
        gaps=gaps,
        status=status,
    )


def score_projects(content: ResumeStructuredContent, required: list[str], requirements: str | None) -> DimensionScore:
    weight = MATCH_WEIGHTS["projects"]
    if not content.projects:
        return DimensionScore(
            key="projects",
            label="项目经历",
            score=0.0,
            weight=weight,
            weighted_score=0.0,
            summary="简历无项目经历，记为信息不足/缺失",
            evidence=[],
            gaps=["请在简历中补充真实项目经历"],
            status="insufficient_info",
        )

    req_cans = [canonicalize_skill(s) for s in required if canonicalize_skill(s)]
    hits = 0
    evidence: list[str] = []
    for p in content.projects:
        blob = _norm(f"{p.name} {p.role} {p.description}")
        evidence.append(f"项目「{p.name or '未命名'}」已纳入匹配")
        for can in req_cans:
            if can and can in blob:
                hits += 1
                evidence.append(f"项目「{p.name}」描述中出现技能 {can}")
    # also keyword overlap with requirements text
    req_text = _norm(requirements or "")
    keyword_bonus = 0
    for p in content.projects:
        for kw in ("api", "mysql", "redis", "vue", "python", "微服务", "高并发", "优化"):
            if kw in _norm(p.description) and (kw in req_text or not req_text):
                keyword_bonus += 1

    if not req_cans and not req_text:
        score = 60.0
        status = "insufficient_info"
        summary = f"有 {len(content.projects)} 个项目，但岗位技能/要求文本不足，给予基础分 60"
        gaps = ["岗位要求信息不足，项目匹配参考性有限"]
    else:
        base = min(100.0, 40.0 + len(content.projects) * 10.0)  # presence
        skill_part = (hits / max(len(req_cans), 1)) * 50.0 if req_cans else 20.0
        score = min(100.0, round(base * 0.4 + skill_part + min(keyword_bonus * 2, 10), 2))
        status = "ok" if hits or content.projects else "partial"
        summary = f"项目数 {len(content.projects)}，与必需技能命中 {hits} 次"
        gaps = [] if hits else ["项目描述中较少体现岗位必需技能关键词"]

    return DimensionScore(
        key="projects",
        label="项目经历",
        score=score,
        weight=weight,
        weighted_score=round(score * weight, 2),
        summary=summary,
        evidence=evidence[:12],
        gaps=gaps,
        status=status,
    )


def score_keywords(content: ResumeStructuredContent, job: JobOut) -> DimensionScore:
    weight = MATCH_WEIGHTS["keywords"]
    corpus = " ".join(
        [
            job.title or "",
            job.requirements or "",
            job.responsibilities or "",
            job.description or "",
            " ".join(job.required_skills),
        ]
    )
    keywords = _extract_keywords(corpus)
    if not keywords:
        return DimensionScore(
            key="keywords",
            label="关键词匹配",
            score=50.0,
            weight=weight,
            weighted_score=round(50.0 * weight, 2),
            summary="岗位文本无法提取关键词，信息不足，中性分 50",
            evidence=[],
            gaps=[],
            status="insufficient_info",
        )

    resume_blob = _norm(
        json.dumps(content.model_dump(), ensure_ascii=False)
        + " "
        + " ".join(s.name for s in content.skills)
    )
    hit = []
    miss = []
    for kw in keywords:
        if _norm(kw) in resume_blob:
            hit.append(kw)
        else:
            miss.append(kw)
    score = round(100.0 * len(hit) / len(keywords), 2)
    return DimensionScore(
        key="keywords",
        label="关键词匹配",
        score=score,
        weight=weight,
        weighted_score=round(score * weight, 2),
        summary=f"关键词命中 {len(hit)}/{len(keywords)}",
        evidence=[f"命中：{', '.join(hit[:15])}"] if hit else [],
        gaps=[f"未命中：{', '.join(miss[:15])}"] if miss else [],
        status="ok",
    )


def _extract_keywords(text: str) -> list[str]:
    lower = _norm(text)
    found: list[str] = []
    # known skills first
    for alias in sorted(_SYN_INDEX.keys(), key=len, reverse=True):
        if len(alias) >= 2 and alias in lower and _SYN_INDEX[alias] not in found:
            found.append(_SYN_INDEX[alias])
    # Chinese / English tokens from requirements-like phrases
    for m in re.findall(r"[A-Za-z][A-Za-z0-9.+#\-]{1,20}|[\u4e00-\u9fff]{2,8}", text or ""):
        n = _norm(m)
        if n in {"负责", "熟悉", "精通", "优先", "以上", "经验", "能力", "工作", "岗位", "要求"}:
            continue
        can = canonicalize_skill(m)
        if can and can not in found and len(found) < 25:
            # only keep if looks technical or in synonym table
            if can in _SYN_INDEX.values() or re.search(r"[a-z]", can):
                found.append(can)
    return found[:20]


def run_match(content: ResumeStructuredContent, job: JobOut) -> MatchReport:
    skills_dim, gap = score_skills(content, job.required_skills, job.nice_to_have_skills)
    edu_dim = score_education(content, job.education_requirement)
    work_dim = score_work_experience(content, job.years_min, job.years_max, job.years_text)
    proj_dim = score_projects(content, job.required_skills, job.requirements)
    kw_dim = score_keywords(content, job)

    dims = [skills_dim, work_dim, edu_dim, proj_dim, kw_dim]
    total = round(sum(d.weighted_score for d in dims), 2)
    # numerical safety
    total = max(0.0, min(100.0, total))

    advantages = [d.summary for d in dims if d.score >= 80]
    disadvantages = []
    for d in dims:
        disadvantages.extend(d.gaps)
    suggestions = list(gap.learning_suggestions)
    if edu_dim.status == "insufficient_info":
        suggestions.append("请完善简历教育经历中的学历信息，以便准确匹配。")
    if work_dim.status == "insufficient_info":
        suggestions.append("请为工作经历补充可解析的起止时间（真实信息）。")

    return MatchReport(
        total_score=total,
        match_level=match_level_for_score(total),
        dimensions=dims,
        matched_skills=[e.skill for e in gap.possessed],
        missing_skills=[e.skill for e in gap.missing_required],
        advantages=advantages or ["暂无明显高分维度"],
        disadvantages=disadvantages or ["暂无明确不足项"],
        suggestions=suggestions or ["持续用真实项目与技能完善简历表述"],
        skill_gap=gap,
        algorithm_version=ALGORITHM_VERSION,
        weights=weights_snapshot(),
        disclaimer=DISCLAIMER,
    )


def job_to_snapshot(job: JobOut) -> dict[str, Any]:
    return job.model_dump(mode="json")


def resume_to_snapshot(content: ResumeStructuredContent, title: str, resume_id: int) -> dict[str, Any]:
    return {
        "resume_id": resume_id,
        "title": title,
        "content": content.model_dump(mode="json"),
    }
