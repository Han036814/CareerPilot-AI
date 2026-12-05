"""Career advisor: DashScope LLM chat with rule-engine fallback."""

from __future__ import annotations

import logging
from typing import Any

from app.ai.provider import get_llm_provider
from app.ai.rule_engines import DISCLAIMER, rule_advisor_reply
from app.core.config import settings

logger = logging.getLogger(__name__)

LLM_DISCLAIMER = "本回答由阿里云百炼大模型生成，仅供求职参考，请结合自身真实情况判断。"


class CareerAdvisor:
    def __init__(self) -> None:
        self.provider = get_llm_provider()

    def status(self) -> dict:
        from app.ai.tools.registry import list_tool_names

        configured = self.provider.is_configured()
        if configured:
            return {
                "configured": True,
                "message": f"已接入阿里云百炼（{self.provider.model}），顾问对话将优先调用大模型。",
                "provider": self.provider.provider_name,
                "model": self.provider.model,
                "disclaimer": LLM_DISCLAIMER,
                "tools_available": list_tool_names(),
                "llm_key_present": True,
                "llm_provider": self.provider.provider_name,
                "llm_model": self.provider.model,
            }
        return {
            "configured": True,
            "message": "未配置 LLM_API_KEY，当前使用规则顾问回复（非大模型）。",
            "provider": "rule-engine",
            "model": "advisor-rule-v1",
            "disclaimer": DISCLAIMER,
            "tools_available": list_tool_names(),
            "llm_key_present": False,
            "llm_provider": settings.llm_provider or None,
            "llm_model": settings.llm_model or None,
        }

    def chat(
        self,
        user_message: str,
        context: dict | None = None,
        history: list[dict[str, str]] | None = None,
        usage_meta: dict | None = None,
    ) -> dict[str, Any]:
        """Return {content, status, model_name, token_usage}."""
        if self.provider.is_configured():
            try:
                return self._chat_llm(
                    user_message,
                    context=context,
                    history=history,
                    usage_meta=usage_meta,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("LLM advisor chat failed: %s", exc)
                if not settings.llm_fallback_to_rules:
                    raise

        text = rule_advisor_reply(user_message, context=context)
        return {
            "content": text,
            "status": "rule_generated",
            "model_name": "advisor-rule-v1",
            "token_usage": None,
        }

    def _chat_llm(
        self,
        user_message: str,
        *,
        context: dict | None,
        history: list[dict[str, str]] | None,
        usage_meta: dict | None = None,
    ) -> dict[str, Any]:
        system = self._build_system_prompt(context or {})
        messages: list[dict[str, str]] = [{"role": "system", "content": system}]
        for m in (history or [])[-12:]:
            role = m.get("role")
            content = (m.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content[:4000]})
        messages.append({"role": "user", "content": user_message.strip()[:4000]})

        result = self.provider.chat(
            messages=messages,
            temperature=0.4,
            max_tokens=1600,
            usage_meta=usage_meta,
        )
        content = result["content"].strip()
        if "百炼" not in content and "大模型" not in content:
            content = f"{content}\n\n—\n{LLM_DISCLAIMER}"
        return {
            "content": content,
            "status": "llm_generated",
            "model_name": result["model"],
            "token_usage": result.get("token_usage") or 0,
        }

    @staticmethod
    def _build_system_prompt(ctx: dict[str, Any]) -> str:
        blocks: list[str] = [
            "你是 CareerPilot AI 求职顾问。用简体中文给出可执行建议。",
            "不要虚构用户没有提到的经历、offer、技能或简历内容。",
            "可覆盖：简历、匹配、面试、投递节奏、技能学习。",
            "回答尽量引用下方提供的真实数据；用户询问岗位相关问题时，"
            "优先基于「相关岗位参考」作答，并注明岗位与公司名；"
            "数据里没有的信息请明确说不知道，不得编造。",
        ]

        profile_bits = []
        for k in ("nickname", "target_position", "city", "years_of_experience"):
            v = ctx.get(k)
            if v not in (None, ""):
                profile_bits.append(f"{k}={v}")
        if profile_bits:
            blocks.append("【用户画像】\n" + "；".join(profile_bits))

        resume_title = ctx.get("resume_title")
        resume_text = ctx.get("resume_text")
        if resume_text:
            title_line = f"标题：{resume_title}\n" if resume_title else ""
            blocks.append(f"【用户最新简历】\n{title_line}{resume_text}")

        skill_names = ctx.get("skill_names")
        if skill_names:
            blocks.append(f"【用户技能清单】\n{skill_names}")

        stats = ctx.get("stats") if isinstance(ctx.get("stats"), dict) else None
        if stats:
            score = stats.get("latest_interview_score")
            score_text = "无" if score is None else str(score)
            blocks.append(
                "【用户求职数据】\n"
                f"投递数={stats.get('applications', 0)}；"
                f"面试数={stats.get('interviews', 0)}；"
                f"匹配数={stats.get('matches', 0)}；"
                f"最近面试得分={score_text}"
            )

        jobs = ctx.get("related_jobs") if isinstance(ctx.get("related_jobs"), list) else []
        job_lines: list[str] = []
        for i, job in enumerate(jobs, start=1):
            if not isinstance(job, dict):
                continue
            title = job.get("title") or "未命名岗位"
            company = job.get("company_name") or "未知公司"
            location = job.get("location") or "地点未知"
            salary = job.get("salary_text") or "薪资面议"
            desc = (job.get("description") or "").strip()
            line = f"{i}. {title} @ {company}｜{location}｜{salary}"
            if desc:
                line += f"\n   简介：{desc}"
            job_lines.append(line)
        if job_lines:
            blocks.append("【相关岗位参考】\n" + "\n".join(job_lines))

        return "\n\n".join(blocks)
