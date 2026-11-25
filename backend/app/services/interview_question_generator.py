"""Interview question generation: rule pool first, optional LLM rewrite/enrichment."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from app.core.config import settings
from app.schemas.job import JobOut
from app.schemas.resume import ResumeStructuredContent

logger = logging.getLogger(__name__)


@dataclass
class GeneratedQuestion:
    sort_order: int
    question_type: str
    difficulty: str
    content: str
    basis: str
    question_source: str = "rule_generated"


def generate_questions(
    content: ResumeStructuredContent,
    job: JobOut,
    interview_type: str,
    difficulty: str,
    count: int,
) -> list[GeneratedQuestion]:
    selected = _rule_generate(content, job, interview_type, difficulty, count)
    if settings.llm_configured:
        try:
            polished = _llm_enrich(content, job, interview_type, difficulty, count, selected)
            if polished:
                return polished
        except Exception as exc:  # noqa: BLE001
            logger.warning("LLM interview questions failed, using rules: %s", exc)
    return selected


def _rule_generate(
    content: ResumeStructuredContent,
    job: JobOut,
    interview_type: str,
    difficulty: str,
    count: int,
) -> list[GeneratedQuestion]:
    pool: list[GeneratedQuestion] = []
    skills = [s.name for s in content.skills if s.name] or list(job.required_skills[:6])
    projects = [p for p in content.projects if p.name]
    works = [w for w in content.work_experience if w.company or w.title]
    req_skills = job.required_skills or []

    if interview_type in ("自我介绍", "综合面试"):
        target = job.title or content.basic.target_position or "目标岗位"
        company = job.company_name or "目标公司"
        pool.append(
            GeneratedQuestion(
                0,
                "自我介绍",
                difficulty,
                f"请用约 2 分钟做完整自我介绍：包含教育/工作背景、1–2 个核心项目或技能亮点，"
                f"并说明你为什么适合「{company}」的「{target}」岗位。可用语音作答。",
                f"基于目标岗位「{target}」与简历基本信息生成",
            )
        )
        pool.append(
            GeneratedQuestion(
                0,
                "自我介绍",
                difficulty,
                "请用 60 秒版本再压缩一次自我介绍：只保留与本岗位最相关的 3 个卖点。",
                "自我介绍压缩表达训练",
            )
        )
        if content.self_evaluation:
            pool.append(
                GeneratedQuestion(
                    0,
                    "自我介绍",
                    difficulty,
                    "结合你简历中的自我评价，补充一个能量化证明优势的具体例子（尽量带数字）。",
                    "基于简历自我评价字段",
                )
            )
        else:
            pool.append(
                GeneratedQuestion(
                    0,
                    "自我介绍",
                    difficulty,
                    f"面试官追问：你认为自己与其他候选人相比，做「{target}」最大的差异化优势是什么？",
                    "自我介绍差异化追问",
                )
            )
        if interview_type == "自我介绍":
            # Dedicated intro session: keep intro-focused questions only
            for i, q in enumerate(pool[: max(count, 1)], start=1):
                q.sort_order = i
            return pool[: max(count, 1)]

    if interview_type in ("技术面试", "综合面试"):
        for sk in (req_skills or skills)[:8]:
            pool.append(
                GeneratedQuestion(
                    0,
                    "技术面试",
                    difficulty,
                    _tech_question(sk, difficulty),
                    f"岗位/简历技能「{sk}」",
                )
            )

    if interview_type in ("项目经验面试", "综合面试"):
        for p in projects[:5]:
            tech_hint = ""
            for sk in req_skills:
                if sk.lower() in (p.description or "").lower():
                    tech_hint = sk
                    break
            pool.append(
                GeneratedQuestion(
                    0,
                    "项目经验面试",
                    difficulty,
                    f"请介绍项目「{p.name}」中你负责的部分"
                    + (f"，以及其中与「{tech_hint}」相关的实践。" if tech_hint else "，以及遇到的主要挑战与解决方式。"),
                    f"基于简历项目「{p.name}」" + (f"与岗位技能「{tech_hint}」" if tech_hint else ""),
                )
            )
        if not projects and req_skills:
            pool.append(
                GeneratedQuestion(
                    0,
                    "项目经验面试",
                    difficulty,
                    f"简历中项目经历信息不足。若你有与「{req_skills[0]}」相关的真实项目经验，请如实描述；若无，请说明学习计划。",
                    "简历项目为空，基于岗位必需技能提示（不虚构经历）",
                )
            )

    if interview_type in ("行为面试", "综合面试"):
        if works:
            w = works[0]
            pool.append(
                GeneratedQuestion(
                    0,
                    "行为面试",
                    difficulty,
                    f"在「{w.company or '上一段工作'}」期间，请用 STAR 方法描述一次你解决复杂问题的经历。",
                    f"基于工作经历「{w.company or w.title}」",
                )
            )
        pool.append(
            GeneratedQuestion(
                0,
                "行为面试",
                difficulty,
                "描述一次你与同事意见不一致的情况，你如何沟通并推进结果？",
                "行为面试标准模板（与岗位协作要求相关）",
            )
        )
        if job.responsibilities:
            pool.append(
                GeneratedQuestion(
                    0,
                    "行为面试",
                    difficulty,
                    f"岗位职责中提到：{(job.responsibilities or '')[:80]}……请结合真实经历说明你如何完成类似工作。",
                    "基于岗位职责文本（请仅用真实经历回答）",
                )
            )

    if not pool:
        pool.append(
            GeneratedQuestion(
                0,
                interview_type or "综合面试",
                difficulty,
                "当前简历与岗位可用于出题的信息不足。请先完善简历技能/项目或岗位任职要求后再创建面试。",
                "信息不足提示",
            )
        )

    type_order = {"自我介绍": 0, "技术面试": 1, "项目经验面试": 2, "行为面试": 3, "综合面试": 4}
    pool.sort(key=lambda q: (type_order.get(q.question_type, 9), q.content))
    selected = pool[: max(count, 1)]
    for i, q in enumerate(selected, start=1):
        q.sort_order = i
    return selected


def _llm_enrich(
    content: ResumeStructuredContent,
    job: JobOut,
    interview_type: str,
    difficulty: str,
    count: int,
    seed: list[GeneratedQuestion],
) -> list[GeneratedQuestion] | None:
    from app.ai.json_utils import extract_json_object
    from app.ai.provider import get_llm_provider

    provider = get_llm_provider()
    seed_payload = [
        {"type": q.question_type, "content": q.content, "basis": q.basis, "difficulty": q.difficulty}
        for q in seed
    ]
    resume_bits = {
        "target": content.basic.target_position,
        "skills": [s.name for s in content.skills if s.name][:12],
        "projects": [p.name for p in content.projects if p.name][:6],
        "works": [f"{w.company}/{w.title}" for w in content.work_experience[:4]],
    }
    job_bits = {
        "title": job.title,
        "company": job.company_name,
        "required_skills": (job.required_skills or [])[:12],
    }
    system = (
        "你是中文模拟面试出题官。只根据简历与岗位已有信息出题，禁止假设未写明的经历。"
        "输出 JSON：{questions:[{question_type, difficulty, content, basis}]}"
    )
    user = f"""请生成 {count} 道「{interview_type}」面试题，难度「{difficulty}」。
可参考种子题（可改写，勿偏离事实）：
{json.dumps(seed_payload, ensure_ascii=False)}

简历摘要：
{json.dumps(resume_bits, ensure_ascii=False)}

岗位摘要：
{json.dumps(job_bits, ensure_ascii=False)}
"""
    result = provider.chat(
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.35,
        max_tokens=1800,
    )
    parsed = extract_json_object(result["content"])
    items = parsed.get("questions") if isinstance(parsed.get("questions"), list) else []
    out: list[GeneratedQuestion] = []
    for i, it in enumerate(items[: max(count, 1)], start=1):
        if not isinstance(it, dict):
            continue
        text = str(it.get("content") or "").strip()
        if not text:
            continue
        out.append(
            GeneratedQuestion(
                sort_order=i,
                question_type=str(it.get("question_type") or interview_type),
                difficulty=str(it.get("difficulty") or difficulty),
                content=text,
                basis=str(it.get("basis") or "llm_enriched"),
                question_source="llm_generated",
            )
        )
    return out if out else None


def _tech_question(skill: str, difficulty: str) -> str:
    if difficulty == "初级":
        return f"请解释「{skill}」的基本概念，以及你在实际工作或学习中如何使用它。"
    if difficulty == "高级":
        return f"请深入说明「{skill}」在生产环境中的常见坑、性能优化手段，以及你亲历过的排查案例（请使用真实经历）。"
    return f"请结合你的项目经验，说明你如何使用「{skill}」解决具体问题，并给出可验证的细节。"
