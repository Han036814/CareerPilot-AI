"""Interview evaluation via DashScope LLM with rule fallback."""

from __future__ import annotations

import json
import logging
from typing import Any

from app.ai.json_utils import as_str_list, extract_json_object
from app.ai.provider import get_llm_provider
from app.ai.rule_engines import DISCLAIMER, rule_interview_evaluation
from app.core.config import settings

logger = logging.getLogger(__name__)

LLM_DISCLAIMER = "本评价由阿里云百炼大模型生成，仅供练习参考，不代表真实面试官结论。"


class InterviewEvaluator:
    def __init__(self) -> None:
        self.provider = get_llm_provider()

    def is_configured(self) -> bool:
        return True

    def status_message(self) -> str:
        if self.provider.is_configured():
            return f"已接入阿里云百炼（{self.provider.model}），面试评价将优先调用大模型。"
        return "当前使用规则引擎评价面试作答（非大模型）。"

    def evaluation_status_when_unconfigured(self) -> str:
        return "rule_pending"

    def evaluate(self, questions: list[dict[str, Any]] | None = None) -> dict:
        qs = questions or []
        if self.provider.is_configured():
            try:
                return self._evaluate_llm(qs)
            except Exception as exc:  # noqa: BLE001
                logger.warning("LLM interview evaluation failed: %s", exc)
                if not settings.llm_fallback_to_rules:
                    raise
        return rule_interview_evaluation(questions=qs)

    def status(self) -> dict:
        configured = self.provider.is_configured()
        return {
            "configured": True,
            "message": self.status_message(),
            "provider": self.provider.provider_name if configured else "rule-engine",
            "model": self.provider.model if configured else "interview-rule-v1",
            "disclaimer": LLM_DISCLAIMER if configured else DISCLAIMER,
            "llm_key_present": configured,
            "llm_provider": settings.llm_provider or None,
            "llm_model": settings.llm_model or None,
        }

    def _evaluate_llm(self, questions: list[dict[str, Any]]) -> dict:
        compact = []
        for i, q in enumerate(questions, start=1):
            compact.append(
                {
                    "index": i,
                    "category": q.get("category") or "general",
                    "question": (q.get("question_text") or "")[:800],
                    "answer": (q.get("answer_text") or "")[:2000],
                }
            )
        system = (
            "你是资深技术面试官。根据问答给出练习向评价，禁止编造候选人未提到的经历。"
            "只输出 JSON。"
        )
        user = f"""请评价以下模拟面试作答，返回 JSON：
overall_score(0-100),
level(良好|一般|需改进|待加强),
answered_count,
total_questions,
items: [{{index, category, score(0-100), comment, deductions:[{{reason, points}}]}}],
deductions: [{{index, category, reason, points}}],
summary(字符串),
suggestions(字符串数组，最多6条)。

评分要求：
- 从满分往下扣，每条 deductions 必须写清扣分原因与分数；
- 自我介绍重点检查：背景、技能/项目亮点、岗位匹配、量化结果、时长与结构；
- 禁止编造候选人未提到的经历。

问答数据：
{json.dumps(compact, ensure_ascii=False)}
"""
        result = self.provider.chat(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.2,
            max_tokens=2200,
        )
        parsed = extract_json_object(result["content"])
        try:
            overall = float(parsed.get("overall_score") or 0)
        except (TypeError, ValueError):
            overall = 0.0
        overall = max(0.0, min(100.0, round(overall, 1)))
        items = parsed.get("items") if isinstance(parsed.get("items"), list) else []
        norm_items = []
        for i, it in enumerate(items, start=1):
            if not isinstance(it, dict):
                continue
            try:
                sc = float(it.get("score") or 0)
            except (TypeError, ValueError):
                sc = 0.0
            raw_deds = it.get("deductions") if isinstance(it.get("deductions"), list) else []
            deds = []
            for d in raw_deds:
                if not isinstance(d, dict):
                    continue
                try:
                    pts = float(d.get("points") or 0)
                except (TypeError, ValueError):
                    pts = 0.0
                reason = str(d.get("reason") or "").strip()
                if reason:
                    deds.append({"reason": reason, "points": max(0.0, round(pts, 1))})
            norm_items.append(
                {
                    "index": int(it.get("index") or i),
                    "category": str(it.get("category") or "general"),
                    "score": max(0.0, min(100.0, round(sc, 1))),
                    "comment": str(it.get("comment") or ""),
                    "deductions": deds,
                }
            )
        flat_deds = []
        raw_flat = parsed.get("deductions") if isinstance(parsed.get("deductions"), list) else []
        for d in raw_flat:
            if not isinstance(d, dict):
                continue
            reason = str(d.get("reason") or "").strip()
            if not reason:
                continue
            try:
                pts = float(d.get("points") or 0)
            except (TypeError, ValueError):
                pts = 0.0
            flat_deds.append(
                {
                    "index": int(d.get("index") or 0),
                    "category": str(d.get("category") or ""),
                    "reason": reason,
                    "points": max(0.0, round(pts, 1)),
                }
            )
        if not flat_deds:
            for it in norm_items:
                for d in it.get("deductions") or []:
                    flat_deds.append(
                        {
                            "index": it["index"],
                            "category": it["category"],
                            "reason": d["reason"],
                            "points": d["points"],
                        }
                    )
        return {
            "overall_score": overall,
            "level": str(parsed.get("level") or "一般"),
            "answered_count": int(parsed.get("answered_count") or sum(1 for q in questions if (q.get("answer_text") or "").strip())),
            "total_questions": int(parsed.get("total_questions") or len(questions)),
            "items": norm_items,
            "deductions": flat_deds,
            "summary": str(parsed.get("summary") or f"大模型综合分 {overall}"),
            "suggestions": as_str_list(parsed.get("suggestions")) or ["结合真实项目补充量化结果。"],
            "provider": result["provider"],
            "model": result["model"],
            "disclaimer": LLM_DISCLAIMER,
            "source": "llm",
            "evaluation_status": "llm_evaluated",
            "token_usage": result.get("token_usage") or 0,
        }
