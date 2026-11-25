"""Deterministic resume structure extraction from raw text.

Rules:
- Only extract what can be matched by patterns / section headers.
- Never invent experience, skills, or personal info.
- Uncertain fields stay empty and are noted in extraction_notes.
"""

from __future__ import annotations

import re

from app.schemas.resume import (
    CertificateItem,
    EducationItem,
    ProjectItem,
    ResumeBasicInfo,
    ResumeStructuredContent,
    SkillItem,
    WorkItem,
)


EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?86[-\s]?)?1[3-9]\d{9}")
NAME_LABEL_RE = re.compile(
    r"(?:姓名|名字|Name)\s*[:：]\s*([^\s，,。；;|/]{2,20})",
    re.IGNORECASE,
)

SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "education": ("教育经历", "教育背景", "教育", "学历", "Education"),
    "work_experience": ("工作经历", "工作经验", "实习经历", "职业经历", "Work Experience", "Experience"),
    "projects": ("项目经历", "项目经验", "项目", "Projects", "Project Experience"),
    "skills": ("专业技能", "技能", "技术栈", "掌握技能", "Skills", "Technical Skills"),
    "certificates": ("证书", "资格证书", "荣誉证书", "Certificates", "Certifications"),
    "self_evaluation": ("自我评价", "个人评价", "自我介绍", "个人总结", "Summary", "Profile"),
}


def _normalize_lines(raw_text: str) -> list[str]:
    lines = []
    for line in raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        cleaned = re.sub(r"[ \t]+", " ", line).strip()
        if cleaned:
            lines.append(cleaned)
    return lines


def _match_section_header(line: str) -> str | None:
    compact = re.sub(r"[\s\-_|·•]+", "", line)
    for key, aliases in SECTION_ALIASES.items():
        for alias in aliases:
            alias_c = re.sub(r"[\s\-_|·•]+", "", alias)
            if compact.lower() == alias_c.lower():
                return key
            if compact.lower().startswith(alias_c.lower()) and len(compact) <= len(alias_c) + 4:
                return key
    return None


def _split_sections(lines: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"_preamble": []}
    current = "_preamble"
    for line in lines:
        header = _match_section_header(line)
        if header:
            current = header
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return sections


DEFAULT_RESUME_PHOTO = "/demo/resume-id-photo.jpg"


def _extract_basic(preamble: list[str], full_text: str, notes: list[str]) -> ResumeBasicInfo:
    basic = ResumeBasicInfo(photo_url=DEFAULT_RESUME_PHOTO)
    emails = EMAIL_RE.findall(full_text)
    phones = PHONE_RE.findall(full_text)
    if emails:
        basic.email = emails[0]
    else:
        notes.append("未可靠识别到邮箱")
    if phones:
        # normalize digits
        digits = re.sub(r"\D", "", phones[0])
        if digits.startswith("86") and len(digits) == 13:
            digits = digits[2:]
        basic.phone = digits
    else:
        notes.append("未可靠识别到手机号")

    for line in preamble[:8]:
        m = NAME_LABEL_RE.search(line)
        if m:
            basic.name = m.group(1).strip()
            break
    if not basic.name and preamble:
        candidate = preamble[0]
        # Only accept short Chinese name-like first line without email/phone/url
        if (
            2 <= len(candidate) <= 8
            and re.fullmatch(r"[\u4e00-\u9fff·]{2,8}", candidate)
            and "简历" not in candidate
        ):
            basic.name = candidate
        else:
            notes.append("未可靠识别到姓名，请手动完善")
    elif not basic.name:
        notes.append("未可靠识别到姓名，请手动完善")
    return basic


def _parse_dated_blocks(lines: list[str]) -> list[list[str]]:
    """Split section lines into blocks by blank-like separators / date patterns."""
    if not lines:
        return []
    blocks: list[list[str]] = []
    current: list[str] = []
    date_line = re.compile(
        r"(\d{4}[./年\-]\d{1,2}(?:[./月\-]\d{1,2})?\s*[-–—至到~]\s*(?:\d{4}[./年\-]\d{1,2}(?:[./月\-]\d{1,2})?|至今|现在|Present))",
        re.IGNORECASE,
    )
    for line in lines:
        if current and date_line.search(line) and len(current) >= 1:
            blocks.append(current)
            current = [line]
        else:
            current.append(line)
    if current:
        blocks.append(current)
    return blocks


def _extract_date_range(text: str) -> tuple[str, str]:
    m = re.search(
        r"(\d{4}[./年\-]\d{1,2}(?:[./月\-]\d{1,2})?)\s*[-–—至到~]\s*(\d{4}[./年\-]\d{1,2}(?:[./月\-]\d{1,2})?|至今|现在|Present)",
        text,
        re.IGNORECASE,
    )
    if not m:
        return "", ""
    return m.group(1), m.group(2)


def _parse_education(lines: list[str]) -> list[EducationItem]:
    items: list[EducationItem] = []
    for block in _parse_dated_blocks(lines):
        joined = " ".join(block)
        start, end = _extract_date_range(joined)
        school = block[0]
        school = re.sub(
            r"\d{4}[./年\-].*",
            "",
            school,
        ).strip(" -|/")
        degree = ""
        major = ""
        for line in block[1:3]:
            if any(k in line for k in ("本科", "硕士", "博士", "专科", "学士", "研究生", "Bachelor", "Master", "PhD")):
                degree = line
            elif "专业" in line or major == "":
                major = line if "专业" in line or not degree else major
        items.append(
            EducationItem(
                school=school,
                degree=degree,
                major=major,
                start_date=start,
                end_date=end,
                description="\n".join(block[1:]) if len(block) > 1 else "",
            )
        )
    return items


def _parse_work(lines: list[str]) -> list[WorkItem]:
    items: list[WorkItem] = []
    for block in _parse_dated_blocks(lines):
        joined = " ".join(block)
        start, end = _extract_date_range(joined)
        head = block[0]
        company = re.sub(r"\d{4}[./年\-].*", "", head).strip(" -|/")
        title = block[1] if len(block) > 1 else ""
        # If head contains | separators: company | title | dates
        if "|" in head:
            parts = [p.strip() for p in head.split("|") if p.strip()]
            if parts:
                company = parts[0]
            if len(parts) > 1 and not re.search(r"\d{4}", parts[1]):
                title = parts[1]
        items.append(
            WorkItem(
                company=company,
                title=title,
                start_date=start,
                end_date=end,
                description="\n".join(block[1:]) if len(block) > 1 else "",
            )
        )
    return items


def _parse_projects(lines: list[str]) -> list[ProjectItem]:
    items: list[ProjectItem] = []
    for block in _parse_dated_blocks(lines):
        joined = " ".join(block)
        start, end = _extract_date_range(joined)
        name = re.sub(r"\d{4}[./年\-].*", "", block[0]).strip(" -|/")
        role = ""
        for line in block[1:3]:
            if "角色" in line or "职责" in line or "担任" in line:
                role = line
                break
        items.append(
            ProjectItem(
                name=name,
                role=role,
                start_date=start,
                end_date=end,
                description="\n".join(block[1:]) if len(block) > 1 else "",
            )
        )
    return items


def _parse_skills(lines: list[str]) -> list[SkillItem]:
    skills: list[SkillItem] = []
    seen: set[str] = set()
    for line in lines:
        # split by common separators
        parts = re.split(r"[,，、;/|｜]+", line)
        for part in parts:
            name = part.strip()
            name = re.sub(r"^(技能|掌握|熟悉|精通)[:：\s]*", "", name)
            if not name or len(name) > 40:
                continue
            if name.lower() in seen:
                continue
            seen.add(name.lower())
            skills.append(SkillItem(name=name, level=""))
    return skills


def _parse_certificates(lines: list[str]) -> list[CertificateItem]:
    items: list[CertificateItem] = []
    for line in lines:
        items.append(CertificateItem(name=line, issuer="", date=""))
    return items


def extract_structured_content(raw_text: str) -> ResumeStructuredContent:
    notes: list[str] = [
        "结构化结果由确定性文本规则提取，不是 AI 自动识别；请人工核对并完善。"
    ]
    if not raw_text or not raw_text.strip():
        notes.append("原始文本为空，无法提取结构")
        return ResumeStructuredContent(extraction_notes=notes)

    lines = _normalize_lines(raw_text)
    sections = _split_sections(lines)
    basic = _extract_basic(sections.get("_preamble", []), raw_text, notes)

    education = _parse_education(sections.get("education", []))
    work = _parse_work(sections.get("work_experience", []))
    projects = _parse_projects(sections.get("projects", []))
    skills = _parse_skills(sections.get("skills", []))
    certificates = _parse_certificates(sections.get("certificates", []))
    self_eval = "\n".join(sections.get("self_evaluation", [])).strip()

    if not education:
        notes.append("未识别到教育经历章节或内容为空")
    if not work:
        notes.append("未识别到工作经历章节或内容为空")
    if not projects:
        notes.append("未识别到项目经历章节或内容为空")
    if not skills:
        notes.append("未识别到技能章节或内容为空")

    return ResumeStructuredContent(
        basic=basic,
        education=education,
        work_experience=work,
        projects=projects,
        skills=skills,
        certificates=certificates,
        self_evaluation=self_eval,
        extraction_notes=notes,
    )
