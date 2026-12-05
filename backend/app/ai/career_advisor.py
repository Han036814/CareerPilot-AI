"""Career advisor: DashScope LLM chat with rule-engine fallback."""

from __future__ import annotations

import logging
from typing import Any

from app.ai.provider import LLMCallError, get_llm_provider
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
        ctx = context or {}
        profile_bits = []
        for k in ("nickname", "target_position", "city", "years_of_experience"):
            v = ctx.get(k)
            if v not in (None, ""):
                profile_bits.append(f"{k}={v}")
        profile_line = "；".join(profile_bits) or "暂无更多画像"

        system = (
            "你是 CareerPilot AI 求职顾问。用简体中文给出可执行建议。"
            "不要虚构用户没有提到的经历、offer 或技能。"
            "可覆盖：简历、匹配、面试、投递节奏、技能学习。"
            f"用户画像：{profile_line}"
        )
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
