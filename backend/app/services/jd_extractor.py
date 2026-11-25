"""Rule-based JD field hints. Uncertain fields stay empty — no guessing."""

from __future__ import annotations

import re

from app.core.matching_config import SKILL_SYNONYMS
from app.schemas.job import JdExtractResult
from app.services.matching_engine import _SYN_INDEX, _norm


def extract_jd_fields(raw: str) -> JdExtractResult:
    notes = ["字段由规则提取，请人工核对后再保存；不确定处已留空。"]
    text = raw or ""
    lines = [ln.strip() for ln in text.replace("\r\n", "\n").split("\n") if ln.strip()]

    title = ""
    company = ""
    location = ""
    education = ""
    years_text = ""

    for ln in lines[:12]:
        if not title and re.search(r"(工程师|开发|经理|专员|实习|岗)", ln) and len(ln) <= 40:
            if "公司" not in ln and "要求" not in ln:
                title = ln
        m_co = re.search(r"(?:公司|招聘方)[:：]\s*(.+)$", ln)
        if m_co and not company:
            company = m_co.group(1).strip()[:100]
        m_loc = re.search(r"(?:地点|工作地点|城市)[:：]\s*(.+)$", ln)
        if m_loc and not location:
            location = m_loc.group(1).strip()[:100]
        if re.search(r"(本科|硕士|大专|博士)", ln) and not education:
            for k in ("博士", "硕士", "本科", "大专", "专科"):
                if k in ln:
                    education = k
                    break
        m_y = re.search(r"(\d+\s*[-–—到至]?\s*\d*\s*年)", ln)
        if m_y and ("经验" in ln or "工作" in ln) and not years_text:
            years_text = m_y.group(1)

    required: list[str] = []
    nice: list[str] = []
    lower = _norm(text)
    for alias, canonical in _SYN_INDEX.items():
        if alias and alias in lower:
            display = next((k for k in SKILL_SYNONYMS if _norm(k) == canonical), canonical)
            # classify by nearby "优先" for nice-to-have
            idx = lower.find(alias)
            window = lower[max(0, idx - 8) : idx + len(alias) + 8]
            if "优先" in window or "加分" in window:
                if display not in nice and display not in required:
                    nice.append(display)
            else:
                if display not in required:
                    required.append(display)

    if not title:
        notes.append("未可靠识别岗位名称")
    if not company:
        notes.append("未可靠识别公司名称")
    if not required:
        notes.append("未从文本中匹配到已知技能词表中的必需技能")

    return JdExtractResult(
        title=title,
        company_name=company,
        location=location,
        education_requirement=education,
        years_text=years_text,
        required_skills=required[:20],
        nice_to_have_skills=nice[:15],
        notes=notes,
    )
