from __future__ import annotations

import logging

from app.ai.json_utils import as_str_list, extract_json_object
from app.ai.provider import LLMCallError, get_llm_provider
from app.ai.rule_engines import DISCLAIMER, rule_resume_analysis
from app.ai.schemas import ResumeAnalysisRequest, ResumeAnalysisResult
from app.core.config import settings

logger = logging.getLogger(__name__)

LLM_DISCLAIMER = "本结果由阿里云百炼大模型生成，请结合真实经历核对，勿把建议当作已发生事实。"


class ResumeAnalyzer:
    """Prefer DashScope LLM analysis; fall back to deterministic rules."""

    def __init__(self) -> None:
        self.provider = get_llm_provider()

    def status(self) -> dict:
        configured = self.provider.is_configured()
        if configured:
            return {
                "configured": True,
                "message": f"已接入阿里云百炼（{self.provider.model}），简历分析将优先调用大模型。",
                "provider": self.provider.provider_name,
                "model": self.provider.model,
                "disclaimer": LLM_DISCLAIMER,
                "llm_key_present": True,
                "llm_provider": self.provider.provider_name,
                "llm_model": self.provider.model,
            }
        return {
            "configured": True,
            "message": "未配置 LLM_API_KEY，当前使用规则引擎分析简历（非大模型）。",
            "provider": "rule-engine",
            "model": "resume-rule-v1",
            "disclaimer": DISCLAIMER,
            "llm_key_present": False,
            "llm_provider": settings.llm_provider or None,
            "llm_model": settings.llm_model or None,
        }

    def analyze(
        self,
        request: ResumeAnalysisRequest,
        usage_meta: dict | None = None,
    ) -> ResumeAnalysisResult:
        if self.provider.is_configured():
            try:
                data = self._analyze_with_llm(request, usage_meta=usage_meta)
                return ResumeAnalysisResult(
                    completeness_score=data.get("completeness_score"),
                    skill_feedback=as_str_list(data.get("skill_feedback")),
                    work_feedback=as_str_list(data.get("work_feedback")),
                    project_feedback=as_str_list(data.get("project_feedback")),
                    expression_feedback=as_str_list(data.get("expression_feedback")),
                    issues=as_str_list(data.get("issues")),
                    suggestions=as_str_list(data.get("suggestions")),
                    provider=data.get("provider") or self.provider.provider_name,
                    model=data.get("model") or self.provider.model,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("LLM resume analysis failed: %s", exc)
                if not settings.llm_fallback_to_rules:
                    raise

        data = rule_resume_analysis(
            raw_text=request.raw_text or "",
            structured_json=request.structured_json or "",
        )
        return ResumeAnalysisResult(
            completeness_score=data["completeness_score"],
            skill_feedback=data["skill_feedback"],
            work_feedback=data["work_feedback"],
            project_feedback=data["project_feedback"],
            expression_feedback=data["expression_feedback"],
            issues=data["issues"],
            suggestions=data["suggestions"],
            provider=data["provider"],
            model=data["model"],
        )

    def _analyze_with_llm(
        self,
        request: ResumeAnalysisRequest,
        usage_meta: dict | None = None,
    ) -> dict:
        structured = (request.structured_json or "")[:12000]
        raw = (request.raw_text or "")[:8000]
        system = (
            "你是资深中文简历顾问。只根据用户提供的简历内容分析，禁止虚构经历、技能或成果。"
            "输出必须是单个 JSON 对象，不要 Markdown。"
        )
        user = f"""请分析以下简历，返回 JSON，字段：
completeness_score(0-100 数字),
skill_feedback(字符串数组),
work_feedback(字符串数组),
project_feedback(字符串数组),
expression_feedback(字符串数组),
issues(字符串数组，明显缺失),
suggestions(字符串数组，可执行建议，最多 8 条)。

结构化内容 JSON：
{structured or "{}"}

原始文本摘录：
{raw or "（无）"}
"""
        result = self.provider.chat(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.2,
            max_tokens=1800,
            usage_meta=usage_meta,
        )
        parsed = extract_json_object(result["content"])
        score = parsed.get("completeness_score")
        try:
            score_f = float(score) if score is not None else None
            if score_f is not None:
                score_f = max(0.0, min(100.0, round(score_f, 1)))
        except (TypeError, ValueError):
            score_f = None
        parsed["completeness_score"] = score_f
        parsed["provider"] = result["provider"]
        parsed["model"] = result["model"]
        parsed["source"] = "llm"
        parsed["disclaimer"] = LLM_DISCLAIMER
        return parsed
