"""Deterministic rule engines used when LLM is not enabled.

All outputs are clearly labeled rule_generated — not fabricated LLM replies.
"""

from __future__ import annotations

import json
import re
from typing import Any


DISCLAIMER = "本结果由规则算法生成；会标注来源，不会伪称大模型输出。"


def rule_resume_analysis(*, raw_text: str, structured_json: str) -> dict[str, Any]:
    content: dict[str, Any] = {}
    try:
        content = json.loads(structured_json or "{}") or {}
    except Exception:  # noqa: BLE001
        content = {}

    basic = content.get("basic") or {}
    education = content.get("education") or []
    work = content.get("work_experience") or []
    projects = content.get("projects") or []
    skills = content.get("skills") or []
    certificates = content.get("certificates") or []
    self_eval = (content.get("self_evaluation") or "").strip()

    score = 20.0
    issues: list[str] = []
    suggestions: list[str] = []
    skill_feedback: list[str] = []
    work_feedback: list[str] = []
    project_feedback: list[str] = []
    expression_feedback: list[str] = []

    if basic.get("name"):
        score += 8
    else:
        issues.append("缺少姓名")
    if basic.get("email") or basic.get("phone"):
        score += 7
    else:
        issues.append("缺少联系方式（邮箱或手机）")
    if basic.get("target_position"):
        score += 5
    else:
        suggestions.append("补充目标岗位，便于匹配与优化")

    if education:
        score += 10
    else:
        issues.append("教育经历为空")
        suggestions.append("至少补充最高学历信息")

    if work:
        score += min(15, 5 * len(work))
        empty_desc = sum(1 for w in work if not (w.get("description") or "").strip())
        if empty_desc:
            work_feedback.append(f"有 {empty_desc} 段工作经历缺少成果描述，建议补充量化结果")
        else:
            work_feedback.append("工作经历已填写描述，可继续补充数据化成果（如提升 X%）")
    else:
        issues.append("工作经历为空")
        suggestions.append("补充实习或工作经历，哪怕是项目兼职")

    if projects:
        score += min(15, 5 * len(projects))
        project_feedback.append(f"已有 {len(projects)} 个项目，建议突出个人职责与技术栈")
    else:
        suggestions.append("增加 1–2 个能体现技能的项目经历")

    if skills:
        score += min(12, 2 * len(skills))
        skill_feedback.append(f"技能列表共 {len(skills)} 项：建议按岗位要求排序并标注掌握程度")
    else:
        issues.append("技能列表为空")
        suggestions.append("从目标 JD 中提取核心技能写入简历")

    if certificates:
        score += 4
    if self_eval:
        score += 4
        expression_feedback.append("已有自我评价，可再压缩为 3–5 句突出匹配度")
    else:
        expression_feedback.append("建议补充简短自我评价，聚焦目标岗位匹配点")

    text_len = len((raw_text or "").strip())
    if text_len < 80 and not (work or projects or skills):
        issues.append("简历内容过少，完整度偏低")

    score = max(0.0, min(100.0, round(score, 1)))
    if score < 60:
        suggestions.append("优先补齐联系方式、技能与至少一段经历，再做岗位匹配")
    elif score < 80:
        suggestions.append("内容已有基础，建议对照目标岗位补齐缺失技能与量化成果")
    else:
        suggestions.append("结构较完整，可进入岗位匹配与规则优化流程")

    return {
        "completeness_score": score,
        "skill_feedback": skill_feedback,
        "work_feedback": work_feedback,
        "project_feedback": project_feedback,
        "expression_feedback": expression_feedback,
        "issues": issues,
        "suggestions": suggestions,
        "provider": "rule-engine",
        "model": "resume-rule-v1",
        "disclaimer": DISCLAIMER,
        "source": "rule_generated",
    }


def rule_advisor_reply(user_message: str, *, context: dict | None = None) -> str:
    text = (user_message or "").strip()
    lower = text.lower()
    ctx = context or {}
    tips: list[str] = []

    if any(k in text for k in ("简历", "resume", "CV", "cv")):
        tips.append(
            "简历建议：用「职责 + 动作 + 量化结果」写经历；技能按目标岗位排序；"
            "可在本平台用「规则简历优化」对照岗位补缺口。"
        )
    if any(k in text for k in ("面试", "interview", "自我介绍")):
        tips.append(
            "面试建议：准备 1 分钟自我介绍、2–3 个 STAR 项目故事；"
            "可在「AI 模拟面试」用规则题库先演练答题结构。"
        )
    if any(k in text for k in ("薪资", "谈薪", "offer", "涨薪")):
        tips.append(
            "谈薪建议：先对齐岗位级别与市场区间，再谈总包；"
            "用可验证成果支撑预期，避免只报一个数字。"
        )
    if any(k in text for k in ("技能", "学习", "转行", "提升")):
        tips.append(
            "技能提升：先做岗位匹配与技能差距分析，再生成学习路线；"
            "完成任务后请手动「确认掌握」，系统不会自动把技能标成已掌握。"
        )
    if any(k in lower for k in ("python", "fastapi", "java", "前端", "后端")):
        tips.append(
            "技术岗：简历与项目中体现可运行成果（接口、性能、线上问题排查），"
            "比罗列名词更有说服力。"
        )

    if not tips:
        tips.append(
            "我可以帮你梳理：简历完善、岗位匹配、面试准备、技能学习路径与投递节奏。"
            "请尽量说明目标岗位与当前卡点。"
        )

    target = ctx.get("target_position") or ""
    prefix = f"【规则顾问 · 针对「{target}」】\n" if target else "【规则顾问】\n"
    body = "\n\n".join(f"• {t}" for t in tips)
    return (
        f"{prefix}{body}\n\n"
        f"—\n{DISCLAIMER}\n"
        "如已配置 LLM_API_KEY，后续版本可切换为真实大模型对话。"
    )


def _score_answer(ans: str, cat: str) -> tuple[float, str, list[dict[str, Any]]]:
    """Return (score, comment, deductions). Start from 100 and deduct with reasons."""
    deductions: list[dict[str, Any]] = []
    if not ans.strip():
        return 0.0, "未作答，记 0 分", [{"reason": "未作答", "points": 100}]

    score = 100.0
    length = len(ans.strip())
    is_intro = "自我介绍" in str(cat)

    if length < 40:
        deductions.append({"reason": "回答过短（少于约 40 字），信息量不足", "points": 30})
        score -= 30
    elif length < 80:
        deductions.append({"reason": "回答偏短（少于约 80 字），细节不够", "points": 15})
        score -= 15
    elif length < 120 and is_intro:
        deductions.append({"reason": "自我介绍略短，建议讲满约 1–2 分钟的内容量", "points": 8})
        score -= 8

    if not re.search(r"\d", ans):
        deductions.append({"reason": "缺少量化结果（年限、规模、指标、百分比等）", "points": 12})
        score -= 12

    structure_keys = ("因为", "所以", "例如", "比如", "负责", "完成", "结果", "提升", "主导")
    if not any(k in ans for k in structure_keys):
        deductions.append({"reason": "缺少因果/行动/结果表述，结构偏散", "points": 10})
        score -= 10

    if is_intro:
        bg_keys = ("毕业", "学历", "大学", "专业", "目前", "之前", "工作", "实习", "年")
        if not any(k in ans for k in bg_keys):
            deductions.append({"reason": "自我介绍缺少背景铺垫（教育/工作经历）", "points": 12})
            score -= 12
        skill_keys = ("技能", "擅长", "熟悉", "掌握", "项目", "技术", "负责")
        if not any(k in ans for k in skill_keys):
            deductions.append({"reason": "未体现核心技能或项目亮点", "points": 12})
            score -= 12
        fit_keys = ("适合", "岗位", "应聘", "加入", "匹配", "希望", "目标", "贡献")
        if not any(k in ans for k in fit_keys):
            deductions.append({"reason": "未说明与目标岗位的匹配度/求职动机", "points": 12})
            score -= 12
        if length > 600:
            deductions.append({"reason": "篇幅过长，自我介绍建议控制在 2–3 分钟可说完", "points": 6})
            score -= 6
    else:
        if not any(k in ans.lower() for k in ("star", "situation", "task", "action", "result", "当时", "后来", "最终")):
            deductions.append({"reason": "缺少 STAR 结构要素（情境/任务/行动/结果）", "points": 8})
            score -= 8

    score = max(0.0, min(100.0, round(score, 1)))
    if score >= 85:
        comment = "表现较好：要点较完整。可再精炼表达、突出个人贡献。"
    elif score >= 70:
        comment = "中等偏上：有基础内容，但仍有扣分项需补强。"
    elif score >= 50:
        comment = "一般：信息不够完整，请按扣分原因逐项补齐。"
    else:
        comment = "偏弱：内容过短或关键要素缺失，建议按扣分原因重述。"
    if deductions:
        comment += " 主要扣分：" + "；".join(f"{d['reason']}（-{d['points']}）" for d in deductions[:3])
    return score, comment, deductions


def _serialize_behavior(behavior: Any) -> dict[str, Any] | None:
    if behavior is None:
        return None
    if hasattr(behavior, "model_dump"):
        return behavior.model_dump()
    if isinstance(behavior, dict):
        return behavior
    return None


def apply_behavior_to_evaluation(result: dict[str, Any], behavior: Any, *, apply_rule_deductions: bool) -> dict[str, Any]:
    """Attach behavior fields; optionally apply deterministic behavior deductions (rule path)."""
    data = _serialize_behavior(behavior)
    camera_off_note = "未开启摄像头，无法评估线上面试表现"

    if not data or not data.get("camera_on"):
        result["behavior"] = data
        result["behavior_note"] = camera_off_note
        result["behavior_deductions"] = []
        return result

    if not apply_rule_deductions:
        result["behavior"] = data
        result["behavior_note"] = "已结合线上面试行为监测数据评价"
        result["behavior_deductions"] = [
            d
            for d in (result.get("deductions") or [])
            if isinstance(d, dict) and str(d.get("category") or "") == "behavior"
        ]
        return result

    questions = data.get("questions") or []
    n = len(questions)
    behavior_deds: list[dict[str, Any]] = []

    if n > 0:
        avg_look = sum(float(q.get("look_down_ratio") or 0) for q in questions) / n
        avg_hand = sum(float(q.get("hand_ratio") or 0) for q in questions) / n
        total_shake = sum(int(q.get("head_shake_count") or 0) for q in questions)
        total_frames = sum(int(q.get("frames") or 0) for q in questions)
        total_gesture = sum(int(q.get("gesture_change_count") or 0) for q in questions)

        if avg_look > 0.50:
            pct = int(round(avg_look * 100))
            behavior_deds.append(
                {
                    "index": 0,
                    "category": "behavior",
                    "reason": f"低头看稿占比 {pct}%，疑似照读",
                    "points": 8.0,
                }
            )
        elif avg_look > 0.30:
            pct = int(round(avg_look * 100))
            behavior_deds.append(
                {
                    "index": 0,
                    "category": "behavior",
                    "reason": f"低头看稿占比 {pct}%，建议抬头面向镜头",
                    "points": 5.0,
                }
            )

        minutes = (total_frames * 0.1) / 60.0
        shake_per_min = (total_shake / minutes) if minutes > 0 else 0.0
        if shake_per_min > 15:
            behavior_deds.append(
                {
                    "index": 0,
                    "category": "behavior",
                    "reason": f"晃头频率约 {shake_per_min:.1f} 次/分，超过 15 次/分",
                    "points": 5.0,
                }
            )

        if avg_hand < 0.20:
            pct = int(round(avg_hand * 100))
            behavior_deds.append(
                {
                    "index": 0,
                    "category": "behavior",
                    "reason": f"手势占比 {pct}%，肢体表达偏少",
                    "points": 5.0,
                }
            )

        if total_gesture < 3:
            behavior_deds.append(
                {
                    "index": 0,
                    "category": "behavior",
                    "reason": f"手势变化仅 {total_gesture} 次，表达略显机械",
                    "points": 3.0,
                }
            )

    # Keep each triggered deduction row; only the applied score delta is capped at 15
    raw_sum = round(sum(float(d["points"]) for d in behavior_deds), 1)
    applied_pts = min(raw_sum, 15.0)

    try:
        overall = float(result.get("overall_score") or 0)
    except (TypeError, ValueError):
        overall = 0.0
    new_overall = max(0.0, round(overall - applied_pts, 1))
    result["overall_score"] = new_overall

    if new_overall >= 80:
        result["level"] = "良好"
    elif new_overall >= 60:
        result["level"] = "一般"
    elif new_overall >= 40:
        result["level"] = "需改进"
    else:
        result["level"] = "待加强"

    all_deds = list(result.get("deductions") or [])
    all_deds.extend(behavior_deds)
    result["deductions"] = all_deds
    result["behavior_deductions"] = behavior_deds
    result["behavior"] = data
    pts_label = int(applied_pts) if applied_pts == int(applied_pts) else applied_pts
    result["behavior_note"] = (
        f"行为表现扣分 {pts_label} 分"
        if applied_pts > 0
        else "行为监测已计入，未触发行为扣分"
    )
    if applied_pts > 0:
        summary = str(result.get("summary") or "")
        result["summary"] = (summary + f" 行为表现扣分 {pts_label} 分。").strip()

    return result


def rule_interview_evaluation(
    *,
    questions: list[dict[str, Any]],
    behavior: Any = None,
) -> dict[str, Any]:
    """questions: [{question_text, answer_text, category?}]"""
    scored: list[dict[str, Any]] = []
    total = 0.0
    answered = 0
    all_deductions: list[dict[str, Any]] = []
    for i, q in enumerate(questions, start=1):
        ans = (q.get("answer_text") or "").strip()
        cat = str(q.get("category") or "general")
        if ans:
            answered += 1
        item_score, comment, deductions = _score_answer(ans, cat)
        total += item_score
        for d in deductions:
            all_deductions.append({"index": i, "category": cat, **d})
        scored.append(
            {
                "index": i,
                "category": cat,
                "score": round(item_score, 1),
                "comment": comment,
                "deductions": deductions,
            }
        )

    n = max(len(questions), 1)
    overall = round(total / n, 1)
    level = "待加强"
    if overall >= 80:
        level = "良好"
    elif overall >= 60:
        level = "一般"
    elif overall >= 40:
        level = "需改进"

    suggestions = [
        "按每题「扣分原因」逐项补全后再提交评价。",
        "自我介绍建议覆盖：背景 → 技能/项目亮点 → 与岗位匹配 → 求职动机。",
        "技术/行为题尽量用 STAR，并加入可验证的量化结果。",
    ]
    if any("自我介绍" in str(q.get("category") or "") for q in questions):
        suggestions.insert(
            0,
            "自我介绍可控制在 1.5–3 分钟：先背景，再 1–2 个亮点，最后落到岗位匹配。",
        )

    result: dict[str, Any] = {
        "overall_score": overall,
        "level": level,
        "answered_count": answered,
        "total_questions": len(questions),
        "items": scored,
        "deductions": all_deductions,
        "summary": (
            f"共 {len(questions)} 题，已答 {answered} 题；综合分 {overall}（{level}）。"
            + (f"共记录 {len(all_deductions)} 条扣分说明。" if all_deductions else "无明显扣分。")
        ),
        "suggestions": suggestions,
        "provider": "rule-engine",
        "model": "interview-rule-v2",
        "disclaimer": DISCLAIMER,
        "source": "rule_generated",
        "evaluation_status": "rule_evaluated",
    }
    return apply_behavior_to_evaluation(result, behavior, apply_rule_deductions=True)
