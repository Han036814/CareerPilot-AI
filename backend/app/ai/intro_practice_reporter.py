"""Intro-practice comprehensive report via DashScope LLM (no scoring)."""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import HTTPException, status

from app.ai.json_utils import as_str_list, extract_json_object
from app.ai.provider import LLMCallError, LLMNotConfiguredError, get_llm_provider
from app.schemas.intro_practice_report import (
    IntroPracticeReport,
    IntroReportBehaviorAnalysis,
    IntroReportBehaviorEvent,
    IntroReportContentAnalysis,
    IntroReportExpressionAnalysis,
    IntroReportIssue,
    IntroReportMatchBlock,
)

logger = logging.getLogger(__name__)

TIMESTAMP_TOLERANCE_MS = 800


def collect_allowed_timestamps(
    *,
    asr: dict[str, Any] | None,
    behavior_events: list[dict[str, Any]],
) -> set[int]:
    allowed: set[int] = set()
    if isinstance(asr, dict):
        for key in ("sentences", "words"):
            items = asr.get(key)
            if not isinstance(items, list):
                continue
            for it in items:
                if not isinstance(it, dict):
                    continue
                for tkey in ("begin_time", "end_time"):
                    try:
                        if it.get(tkey) is not None:
                            allowed.add(int(it[tkey]))
                    except (TypeError, ValueError):
                        pass
    for ev in behavior_events:
        if not isinstance(ev, dict):
            continue
        for tkey in ("start_ms", "end_ms"):
            try:
                if ev.get(tkey) is not None:
                    allowed.add(int(ev[tkey]))
            except (TypeError, ValueError):
                pass
    return allowed


def timestamp_allowed(value: int | None, allowed: set[int]) -> bool:
    if value is None:
        return True
    if not allowed:
        return False
    v = int(value)
    return any(abs(v - a) <= TIMESTAMP_TOLERANCE_MS for a in allowed)


def sanitize_issue_timestamps(
    issue: IntroReportIssue,
    allowed: set[int],
) -> IntroReportIssue:
    start = issue.start_ms if timestamp_allowed(issue.start_ms, allowed) else None
    end = issue.end_ms if timestamp_allowed(issue.end_ms, allowed) else None
    if start is None or end is None:
        # Partial hallucinated pair → clear both.
        if (issue.start_ms is not None or issue.end_ms is not None) and (
            start is None or end is None
        ):
            start, end = None, None
    return issue.model_copy(update={"start_ms": start, "end_ms": end})


def build_behavior_section(
    *,
    behavior_bundle: dict[str, Any] | None,
    llm_suggestions: list[str] | None = None,
    llm_summary: str | None = None,
) -> IntroReportBehaviorAnalysis:
    if not isinstance(behavior_bundle, dict):
        return IntroReportBehaviorAnalysis(
            available=False,
            summary="视觉行为分析不可用。",
            events=[],
            suggestions=[],
            unavailable_reason="no_behavior_events_json",
        )
    coverage = behavior_bundle.get("coverage") if isinstance(behavior_bundle.get("coverage"), dict) else {}
    raw_events = behavior_bundle.get("events") if isinstance(behavior_bundle.get("events"), list) else []
    valid_face = int(coverage.get("valid_face_frames") or 0)
    events_out: list[IntroReportBehaviorEvent] = []
    for ev in raw_events:
        if not isinstance(ev, dict):
            continue
        typ = str(ev.get("type") or "").strip()
        if not typ:
            continue
        try:
            start = int(ev["start_ms"]) if ev.get("start_ms") is not None else None
            end = int(ev["end_ms"]) if ev.get("end_ms") is not None else None
        except (TypeError, ValueError):
            start, end = None, None
        events_out.append(
            IntroReportBehaviorEvent(
                type=typ,
                start_ms=start,
                end_ms=end,
                duration_ms=int(ev["duration_ms"]) if ev.get("duration_ms") is not None else None,
                count=int(ev["count"]) if ev.get("count") is not None else None,
                severity=str(ev.get("severity") or "") or None,
                suggestion=(str(ev.get("suggestion") or "").strip() or None),
                evidence_level=str(ev.get("evidence_level") or "observed"),
            )
        )

    if valid_face <= 0 and not events_out:
        return IntroReportBehaviorAnalysis(
            available=False,
            summary="本次训练无有效人脸检测数据，视觉行为部分不可用。",
            events=[],
            suggestions=as_str_list(llm_suggestions)[:6],
            unavailable_reason="no_valid_face_frames",
        )

    summary = (llm_summary or "").strip()
    if not summary:
        summary = (
            f"共记录 {len(events_out)} 条可观察行为事件。"
            if events_out
            else "有人脸检测覆盖，但未形成达标行为事件。"
        )
    return IntroReportBehaviorAnalysis(
        available=True,
        summary=summary,
        events=events_out,
        suggestions=as_str_list(llm_suggestions)[:6],
        unavailable_reason=None,
    )


def compact_resume(structured: dict[str, Any] | None, title: str) -> dict[str, Any]:
    if not isinstance(structured, dict):
        return {"available": False, "title": title}
    basic = structured.get("basic") if isinstance(structured.get("basic"), dict) else {}
    skills = structured.get("skills") if isinstance(structured.get("skills"), list) else []
    projects = structured.get("projects") if isinstance(structured.get("projects"), list) else []
    works = structured.get("work_experience") if isinstance(structured.get("work_experience"), list) else []
    skill_names = []
    for s in skills[:20]:
        if isinstance(s, dict) and s.get("name"):
            skill_names.append(str(s["name"]))
        elif isinstance(s, str):
            skill_names.append(s)
    proj_names = []
    for p in projects[:8]:
        if isinstance(p, dict) and p.get("name"):
            proj_names.append(str(p["name"])[:80])
    work_titles = []
    for w in works[:6]:
        if isinstance(w, dict):
            work_titles.append(
                f"{w.get('company') or ''}·{w.get('title') or ''}".strip("·")[:100]
            )
    return {
        "available": True,
        "title": title,
        "name": basic.get("name") or "",
        "target_position": basic.get("target_position") or "",
        "skills": skill_names,
        "projects": proj_names,
        "work_experience": work_titles,
        "self_evaluation": str(structured.get("self_evaluation") or "")[:500],
    }


def compact_job(job: Any) -> dict[str, Any]:
    if job is None:
        return {"available": False}
    skills = []
    try:
        raw = getattr(job, "required_skills_json", "[]") or "[]"
        parsed = json.loads(raw) if isinstance(raw, str) else raw
        if isinstance(parsed, list):
            skills = [str(x) for x in parsed[:30]]
    except Exception:  # noqa: BLE001
        skills = []
    return {
        "available": True,
        "title": getattr(job, "title", "") or "",
        "company_name": getattr(job, "company_name", "") or "",
        "location": getattr(job, "location", "") or "",
        "education_requirement": getattr(job, "education_requirement", "") or "",
        "years_text": getattr(job, "years_text", "") or "",
        "required_skills": skills,
        "responsibilities": str(getattr(job, "responsibilities", "") or "")[:800],
        "requirements": str(getattr(job, "requirements", "") or "")[:800],
    }


def expression_facts(expression: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(expression, dict):
        return {"available": False}
    pause = expression.get("pause") if isinstance(expression.get("pause"), dict) else {}
    fillers = expression.get("fillers") if isinstance(expression.get("fillers"), dict) else {}
    return {
        "available": True,
        "source": expression.get("source"),
        "duration_ms": expression.get("duration_ms"),
        "effective_char_count": expression.get("effective_char_count"),
        "speech_rate_cpm": expression.get("speech_rate_cpm"),
        "speech_rate_label": expression.get("speech_rate_label"),
        "pause": {
            "available": bool(pause.get("available")),
            "count": pause.get("count"),
            "avg_ms": pause.get("avg_ms"),
            "max_ms": pause.get("max_ms"),
            "source": pause.get("source"),
            "threshold_ms": pause.get("threshold_ms"),
        },
        "fillers": {
            "total": fillers.get("total"),
            "per_minute": fillers.get("per_minute"),
            "ranking": fillers.get("ranking") if isinstance(fillers.get("ranking"), list) else [],
        },
        "note": "以上指标由规则服务计算，禁止重新计算或篡改数值。",
    }


class IntroPracticeReporter:
    def __init__(self) -> None:
        self.provider = get_llm_provider()

    def require_configured(self) -> None:
        if not self.provider.is_configured():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="综合分析未配置：请设置 LLM_API_KEY",
            )

    def generate(
        self,
        *,
        transcript: str,
        expression: dict[str, Any] | None,
        asr: dict[str, Any] | None,
        behavior_bundle: dict[str, Any] | None,
        resume_info: dict[str, Any],
        job_info: dict[str, Any],
        usage_meta: dict[str, Any] | None = None,
    ) -> IntroPracticeReport:
        self.require_configured()
        behavior_events = []
        if isinstance(behavior_bundle, dict) and isinstance(behavior_bundle.get("events"), list):
            behavior_events = [e for e in behavior_bundle["events"] if isinstance(e, dict)]

        allowed_ts = collect_allowed_timestamps(asr=asr, behavior_events=behavior_events)
        expr_facts = expression_facts(expression)

        system = (
            "你是 CareerPilot AI 自我介绍训练教练。"
            "只根据给定证据做练习向反馈，禁止编造经历、项目、岗位要求和视觉事件。"
            "禁止重新计算语速/停顿/口头禅数值。"
            "禁止把头部朝向描述成眼球视线，禁止仅凭低头断定照稿念。"
            "只输出 JSON，不要 Markdown。"
        )
        user_payload = {
            "transcript": transcript[:6000],
            "expression_metrics": expr_facts,
            "behavior_events": [
                {
                    "type": e.get("type"),
                    "start_ms": e.get("start_ms"),
                    "end_ms": e.get("end_ms"),
                    "duration_ms": e.get("duration_ms"),
                    "count": e.get("count"),
                    "severity": e.get("severity"),
                    "suggestion": e.get("suggestion"),
                }
                for e in behavior_events[:40]
            ],
            "resume": resume_info,
            "job": job_info,
            "rules": [
                "problems[].start_ms/end_ms 只能引用提供的 ASR/行为时间戳，没有就填 null",
                "不得新增未提供的视觉事件类型或时间",
                "resume/job unavailable 时对应 match.available=false，不得编造",
                "本阶段不做 0-100 评分，不要输出 overall_score",
            ],
        }
        user = f"""请基于下列事实生成自我介绍训练综合报告 JSON，字段：
version="1.0",
overall_summary(字符串),
content_analysis: {{strengths[], problems[{{title,description,evidence,start_ms,end_ms,severity,suggestion}}], missing_points[], suggestions[]}},
expression_analysis: {{summary, problems[{{...}}], suggestions[]}},
behavior_analysis: {{available, summary, suggestions[]}}（events 由系统填入，你不要编造 events）,
resume_match: {{available, strengths[], gaps[], suggestions[], unavailable_reason?}},
job_match: {{available, strengths[], gaps[], suggestions[], unavailable_reason?}},
action_plan[]（最多6条可执行下一步）。

输入事实：
{json.dumps(user_payload, ensure_ascii=False)}
"""
        try:
            result = self.provider.chat(
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=0.2,
                max_tokens=3200,
                response_format={"type": "json_object"},
                usage_meta=usage_meta,
            )
        except LLMNotConfiguredError as exc:
            raise HTTPException(status_code=503, detail=exc.message) from exc
        except LLMCallError as exc:
            raise HTTPException(status_code=502, detail=exc.message) from exc
        except Exception as exc:  # noqa: BLE001
            logger.warning("intro report LLM failed: %s", type(exc).__name__)
            raise HTTPException(status_code=502, detail="综合分析调用失败，请稍后重试") from exc

        try:
            parsed = extract_json_object(result["content"])
        except ValueError as exc:
            raise HTTPException(status_code=502, detail="模型输出不是合法 JSON，未保存报告") from exc

        try:
            report = self._normalize(
                parsed,
                allowed_ts=allowed_ts,
                behavior_bundle=behavior_bundle,
                expr_facts=expr_facts,
                resume_info=resume_info,
                job_info=job_info,
                model=str(result.get("model") or ""),
                provider=str(result.get("provider") or ""),
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("intro report normalize failed: %s", exc)
            raise HTTPException(status_code=502, detail="模型输出结构校验失败，未保存报告") from exc

        return report

    def _normalize(
        self,
        parsed: dict[str, Any],
        *,
        allowed_ts: set[int],
        behavior_bundle: dict[str, Any] | None,
        expr_facts: dict[str, Any],
        resume_info: dict[str, Any],
        job_info: dict[str, Any],
        model: str,
        provider: str,
    ) -> IntroPracticeReport:
        def issues_from(raw: Any) -> list[IntroReportIssue]:
            out: list[IntroReportIssue] = []
            if not isinstance(raw, list):
                return out
            for it in raw[:12]:
                if not isinstance(it, dict):
                    continue
                title = str(it.get("title") or "").strip()
                if not title:
                    continue
                try:
                    start = int(it["start_ms"]) if it.get("start_ms") is not None else None
                except (TypeError, ValueError):
                    start = None
                try:
                    end = int(it["end_ms"]) if it.get("end_ms") is not None else None
                except (TypeError, ValueError):
                    end = None
                issue = IntroReportIssue(
                    title=title[:200],
                    description=str(it.get("description") or "")[:2000],
                    evidence=str(it.get("evidence") or "")[:2000],
                    start_ms=start,
                    end_ms=end,
                    severity=str(it.get("severity") or "medium"),
                    suggestion=str(it.get("suggestion") or "")[:1000],
                )
                out.append(sanitize_issue_timestamps(issue, allowed_ts))
            return out

        content_raw = parsed.get("content_analysis") if isinstance(parsed.get("content_analysis"), dict) else {}
        expr_raw = (
            parsed.get("expression_analysis")
            if isinstance(parsed.get("expression_analysis"), dict)
            else {}
        )
        beh_raw = (
            parsed.get("behavior_analysis") if isinstance(parsed.get("behavior_analysis"), dict) else {}
        )
        resume_raw = parsed.get("resume_match") if isinstance(parsed.get("resume_match"), dict) else {}
        job_raw = parsed.get("job_match") if isinstance(parsed.get("job_match"), dict) else {}

        content = IntroReportContentAnalysis(
            strengths=as_str_list(content_raw.get("strengths"))[:8],
            problems=issues_from(content_raw.get("problems")),
            missing_points=as_str_list(content_raw.get("missing_points"))[:8],
            suggestions=as_str_list(content_raw.get("suggestions"))[:8],
        )
        expression = IntroReportExpressionAnalysis(
            summary=str(expr_raw.get("summary") or "")[:2000],
            problems=issues_from(expr_raw.get("problems")),
            suggestions=as_str_list(expr_raw.get("suggestions"))[:8],
            metrics_ref=expr_facts if expr_facts.get("available") else None,
        )
        behavior = build_behavior_section(
            behavior_bundle=behavior_bundle,
            llm_suggestions=as_str_list(beh_raw.get("suggestions")),
            llm_summary=str(beh_raw.get("summary") or ""),
        )

        resume_available = bool(resume_info.get("available"))
        job_available = bool(job_info.get("available"))
        resume_match = IntroReportMatchBlock(
            available=resume_available,
            strengths=as_str_list(resume_raw.get("strengths"))[:8] if resume_available else [],
            gaps=as_str_list(resume_raw.get("gaps"))[:8] if resume_available else [],
            suggestions=as_str_list(resume_raw.get("suggestions"))[:8] if resume_available else [],
            unavailable_reason=None if resume_available else "未选择简历",
        )
        job_match = IntroReportMatchBlock(
            available=job_available,
            strengths=as_str_list(job_raw.get("strengths"))[:8] if job_available else [],
            gaps=as_str_list(job_raw.get("gaps"))[:8] if job_available else [],
            suggestions=as_str_list(job_raw.get("suggestions"))[:8] if job_available else [],
            unavailable_reason=None if job_available else "未选择目标岗位",
        )

        # Guard against LLM inventing match when unavailable.
        if not resume_available:
            resume_match = IntroReportMatchBlock(
                available=False, unavailable_reason="未选择简历"
            )
        if not job_available:
            job_match = IntroReportMatchBlock(
                available=False, unavailable_reason="未选择目标岗位"
            )

        report = IntroPracticeReport(
            version=str(parsed.get("version") or "1.0"),
            overall_summary=str(parsed.get("overall_summary") or "")[:3000],
            content_analysis=content,
            expression_analysis=expression,
            behavior_analysis=behavior,
            resume_match=resume_match,
            job_match=job_match,
            action_plan=as_str_list(parsed.get("action_plan"))[:6],
            meta={
                "provider": provider,
                "model": model,
                "has_scoring": False,
                "timestamp_tolerance_ms": TIMESTAMP_TOLERANCE_MS,
            },
        )
        # Final pydantic round-trip ensures structure.
        return IntroPracticeReport.model_validate(report.model_dump())
