"""Interview evaluation via DashScope LLM with rule fallback."""

from __future__ import annotations

import json
import logging
from typing import Any

from app.ai.json_utils import as_str_list, extract_json_object
from app.ai.provider import get_llm_provider
from app.ai.rule_engines import (
    DISCLAIMER,
    apply_behavior_to_evaluation,
    apply_expression_to_evaluation,
    rule_interview_evaluation,
)
from app.core.config import settings

logger = logging.getLogger(__name__)

LLM_DISCLAIMER = "本评价由阿里云百炼大模型生成，仅供练习参考，不代表真实面试官结论。"


def _serialize_behavior(behavior: Any) -> dict[str, Any] | None:
    if behavior is None:
        return None
    if hasattr(behavior, "model_dump"):
        return behavior.model_dump()
    if isinstance(behavior, dict):
        return behavior
    return None


def _behavior_prompt_block(behavior: Any) -> str:
    from app.services.behavior_analysis_service import has_valid_facial, has_valid_metrics

    data = _serialize_behavior(behavior)
    lines = ["线上面试行为监测数据（浏览器端 MediaPipe 检测，仅供 suggestions 参考）："]
    if not data or not data.get("camera_on"):
        lines.append("摄像头开启：否")
        lines.append("无行为监测数据。请勿编造行为描述。")
    else:
        lines.append(f"摄像头开启：{'是' if data.get('camera_on') else '否'}")
        any_valid = False
        any_facial = False
        for q in data.get("questions") or []:
            if not isinstance(q, dict):
                continue
            idx = q.get("index")
            if has_valid_metrics(q):
                any_valid = True
                ld = float(q.get("look_down_ratio") or 0) * 100
                hs = int(q.get("head_shake_count") or 0)
                hr = float(q.get("hand_ratio") or 0) * 100
                gc = int(q.get("gesture_change_count") or 0)
                lines.append(
                    f"第{idx}题：低头占比 {ld:.0f}%、晃头 {hs} 次、手势占比 {hr:.0f}%、手势变化 {gc} 次。"
                )
            facial = q.get("facial") if isinstance(q.get("facial"), dict) else None
            if has_valid_facial(facial):
                any_facial = True
                lines.append(
                    f"第{idx}题面部特征（仅动作强度，非情绪）："
                    f"微笑均值 {facial.get('smile_mean')}、"
                    f"眉部均值 {facial.get('brow_activity_mean')}、"
                    f"嘴部均值 {facial.get('mouth_activity_mean')}。"
                )
        if not any_valid:
            lines.append("无有效检测帧，请勿编造行为指标。")
        if not any_facial:
            lines.append("无面部 Blendshapes 采样，请勿编造表情数据。")
    lines.append(
        "重要：overall_score / items[].score / deductions 只评价问答内容，"
        "禁止因低头/晃头/手势/微笑/眉部/嘴部调整分数，"
        "禁止 category=behavior 或 category=facial 的 deductions。"
        "行为扣分由系统规则另行计算（且不含面部特征），切勿自行扣分。"
        "禁止将面部特征解读为紧张、焦虑、自信等心理状态。"
        "可在 suggestions 中给出仪态改进建议（勿做情绪诊断）。"
    )
    return "\n".join(lines)


def _expression_prompt_block(expression: Any) -> str:
    if not isinstance(expression, dict) or not expression.get("has_voice_metrics"):
        return (
            "语音表达指标：本场无可用的录音语速/停顿轨迹。"
            "请勿编造语速或停顿；overall_score 只评问答内容质量，不要因表达扣分；"
            "deductions 中禁止使用 category=expression。"
        )
    lines = ["语音表达能力指标（由 ASR 时间戳与文本统计，仅供 suggestions 参考，勿编造）："]
    rate = expression.get("avg_speech_rate_cpm")
    label = expression.get("speech_rate_label")
    if rate is not None:
        lines.append(f"平均语速：{rate} 字/分（{label or '—'}，参考 120–180）。")
    lines.append(
        f"停顿合计：{expression.get('pause_count_total') or 0} 次；"
        f"平均停顿 {expression.get('pause_avg_ms')} ms；"
        f"最长 {expression.get('pause_max_ms')} ms。"
    )
    lines.append(
        f"口头禅合计：{expression.get('filler_total') or 0} 次"
        + (
            f"，约 {expression.get('filler_per_minute')}/分"
            if expression.get("filler_per_minute") is not None
            else ""
        )
        + "。"
    )
    ranking = expression.get("filler_ranking") or []
    if isinstance(ranking, list) and ranking:
        top = "、".join(
            f"{x.get('word')}×{x.get('count')}"
            for x in ranking[:5]
            if isinstance(x, dict)
        )
        if top:
            lines.append(f"口头禅排行：{top}。")
    lines.append(
        "可在 suggestions 中给出表达改进建议。"
        "重要：overall_score / items[].score / deductions 只评价问答内容，"
        "禁止因语速/停顿/口头禅调整分数，禁止 category=expression 的 deductions。"
        "表达扣分由系统规则另行计算，切勿自行扣分。"
    )
    return "\n".join(lines)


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

    def evaluate(
        self,
        questions: list[dict[str, Any]] | None = None,
        behavior: Any = None,
        expression: Any = None,
        usage_meta: dict | None = None,
    ) -> dict:
        qs = questions or []
        if self.provider.is_configured():
            try:
                return self._evaluate_llm(
                    qs,
                    behavior=behavior,
                    expression=expression,
                    usage_meta=usage_meta,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("LLM interview evaluation failed: %s", exc)
                if not settings.llm_fallback_to_rules:
                    raise
        return rule_interview_evaluation(questions=qs, behavior=behavior, expression=expression)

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

    def _evaluate_llm(
        self,
        questions: list[dict[str, Any]],
        behavior: Any = None,
        expression: Any = None,
        usage_meta: dict | None = None,
    ) -> dict:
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
- 从满分 100 往下扣，每条 deductions 必须写清扣分原因与分数；
- 自我介绍重点检查：背景、技能/项目亮点、岗位匹配、量化结果、时长与结构；
- 禁止编造候选人未提到的经历。
- overall_score 只反映问答内容质量；禁止因语速/停顿/口头禅、仪态行为或面部特征调整 overall_score；
- deductions 禁止使用 category=expression、category=behavior 或 category=facial（表达/行为扣分由系统规则单独计算；面部特征不参与扣分）。

问答数据：
{json.dumps(compact, ensure_ascii=False)}

{_behavior_prompt_block(behavior)}

{_expression_prompt_block(expression)}
"""
        result = self.provider.chat(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.2,
            max_tokens=2200,
            usage_meta=usage_meta,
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
        evaluation = {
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
        # Independent behavior + expression rules (capped); strip any LLM rows first.
        evaluation = apply_behavior_to_evaluation(evaluation, behavior, apply_rule_deductions=True)
        return apply_expression_to_evaluation(evaluation, expression, apply_rule_deductions=True)
