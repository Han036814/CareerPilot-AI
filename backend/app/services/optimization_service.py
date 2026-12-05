"""Rule-based resume optimization. Never invents skills/experience/outcomes."""

from __future__ import annotations

import json

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.matching_config import DISCLAIMER
from app.models.job import ResumeOptimizationRecord
from app.models.user import User
from app.repositories.job_repository import MatchRepository, OptimizationRepository
from app.repositories.resume_repository import ResumeRepository
from app.schemas.optimization import (
    OptimizationApplyRequest,
    OptimizationCreateRequest,
    OptimizationOut,
    OptimizationUpdateRequest,
    SectionSuggestion,
)
from app.schemas.resume import ResumeStructuredContent, ResumeUpdateRequest
from app.services.job_service import JobService
from app.services.matching_engine import canonicalize_skill, collect_resume_skill_mentions
from app.services.resume_service import ResumeService, _loads_content


METHOD = "rule-optimize-v1"
LLM_METHOD = "llm-optimize-v1"


class OptimizationService:
    def __init__(self, db: Session):
        self.db = db
        self.opts = OptimizationRepository(db)
        self.resumes = ResumeRepository(db)
        self.jobs = JobService(db)
        self.matches = MatchRepository(db)
        self.resume_service = ResumeService(db)

    def create(self, user: User, resume_id: int, payload: OptimizationCreateRequest) -> OptimizationOut:
        resume = self.resumes.get_owned(resume_id, user.id)
        if not resume:
            raise HTTPException(status_code=404, detail="简历不存在或无权访问")
        job = self.jobs.get(user, payload.job_id)
        if payload.match_id is not None:
            m = self.matches.get_owned(payload.match_id, user.id)
            if not m or m.resume_id != resume_id or m.job_id != payload.job_id:
                raise HTTPException(status_code=400, detail="match_id 与简历/岗位不匹配或无权访问")

        original = _loads_content(resume.structured_json)
        suggestions, optimized = self._build_suggestions(
            original,
            job.required_skills,
            job.nice_to_have_skills,
            job.title,
            focus=payload.focus,
        )
        method = METHOD
        try:
            from app.core.config import settings

            if settings.llm_configured:
                suggestions, optimized = self._llm_polish(
                    original,
                    optimized,
                    suggestions,
                    job.title,
                    job.required_skills or [],
                    usage_meta={"user_id": user.id, "feature": "resume_optimize"},
                )
                method = LLM_METHOD
        except Exception:  # noqa: BLE001
            method = METHOD

        focus_saved = (payload.focus or "").strip()[:2000] or None
        row = ResumeOptimizationRecord(
            user_id=user.id,
            resume_id=resume_id,
            job_id=payload.job_id,
            match_id=payload.match_id,
            status="draft",
            original_content_json=original.model_dump_json(),
            suggestions_json=json.dumps([s.model_dump() for s in suggestions], ensure_ascii=False),
            optimized_content_json=optimized.model_dump_json(),
            method=method,
            focus=focus_saved,
        )
        row = self.opts.add(row)
        return self._to_out(row)

    def list(self, user: User, resume_id: int) -> list[OptimizationOut]:
        if not self.resumes.get_owned(resume_id, user.id):
            raise HTTPException(status_code=404, detail="简历不存在或无权访问")
        return [self._to_out(r) for r in self.opts.list_for_resume(resume_id, user.id)]

    def get(self, user: User, resume_id: int, opt_id: int) -> OptimizationOut:
        row = self.opts.get_owned(resume_id, opt_id, user.id)
        if not row:
            raise HTTPException(status_code=404, detail="优化记录不存在或无权访问")
        return self._to_out(row)

    def update(
        self, user: User, resume_id: int, opt_id: int, payload: OptimizationUpdateRequest
    ) -> OptimizationOut:
        row = self.opts.get_owned(resume_id, opt_id, user.id)
        if not row:
            raise HTTPException(status_code=404, detail="优化记录不存在或无权访问")
        if row.status == "applied":
            raise HTTPException(status_code=400, detail="已应用的优化记录不可再修改，请新建优化")
        # safety: optimized content must not introduce skills absent from original+candidates warnings
        original = ResumeStructuredContent.model_validate_json(row.original_content_json)
        self._assert_no_invented_skills(original, payload.optimized_content)
        row.optimized_content_json = payload.optimized_content.model_dump_json()
        if payload.suggestions is not None:
            row.suggestions_json = json.dumps(
                [s.model_dump() for s in payload.suggestions], ensure_ascii=False
            )
        row.status = "draft"
        return self._to_out(self.opts.save(row))

    def apply(
        self, user: User, resume_id: int, opt_id: int, payload: OptimizationApplyRequest
    ) -> OptimizationOut:
        row = self.opts.get_owned(resume_id, opt_id, user.id)
        if not row:
            raise HTTPException(status_code=404, detail="优化记录不存在或无权访问")
        if row.status == "discarded":
            raise HTTPException(status_code=400, detail="已放弃的优化不可应用")
        content = ResumeStructuredContent.model_validate_json(row.optimized_content_json)
        original = ResumeStructuredContent.model_validate_json(row.original_content_json)
        self._assert_no_invented_skills(original, content)

        updated = self.resume_service.update(
            user,
            resume_id,
            ResumeUpdateRequest(
                content=content,
                change_note=payload.change_note or "应用规则化简历优化",
            ),
        )
        row.status = "applied"
        row.applied_version_number = updated.current_version
        return self._to_out(self.opts.save(row))

    def discard(self, user: User, resume_id: int, opt_id: int) -> OptimizationOut:
        row = self.opts.get_owned(resume_id, opt_id, user.id)
        if not row:
            raise HTTPException(status_code=404, detail="优化记录不存在或无权访问")
        row.status = "discarded"
        return self._to_out(self.opts.save(row))

    @staticmethod
    def _char_overlap_ratio(a: str, b: str) -> float:
        stop = set("的了是在和与及或等其被把对从到为有无这那也就都而及以之与于并按将很非常")
        punct = set("，。！？、；：""''\"'（）【】[]()《》\n\t\r ·-—_/\\")

        def chars(s: str) -> set[str]:
            out: set[str] = set()
            for c in s:
                if c.isspace() or c in punct or c in stop:
                    continue
                out.add(c.lower())
            return out

        sa, sb = chars(a or ""), chars(b or "")
        if not sa and not sb:
            return 1.0
        if not sa or not sb:
            return 0.0
        return len(sa & sb) / len(sa | sb)

    @staticmethod
    def _normalize_llm_indices(
        items: list,
        length: int,
    ) -> list[tuple[int, int, dict]]:
        """Return list of (ordinal_1based, normalized_0based_idx, item)."""
        raw: list[tuple[int, dict]] = []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            try:
                idx = int(item.get("index", -1))
            except (TypeError, ValueError):
                continue
            raw.append((idx, item))

        idxs = [i for i, _ in raw]
        one_based = False
        if idxs and max(idxs) >= 1 and all(i >= 1 for i in idxs) and max(idxs) <= length:
            # All indices look 1-based and fit length after -1
            one_based = True
        if any(i == 0 for i in idxs):
            one_based = False

        out: list[tuple[int, int, dict]] = []
        for n, (idx, item) in enumerate(raw, start=1):
            norm = idx - 1 if one_based else idx
            out.append((n, norm, item))
        return out

    def _apply_llm_section_polish(
        self,
        *,
        kind: str,
        suggestions: list[SectionSuggestion],
        items: list,
        length: int,
        get_orig_desc,
        set_polished_desc,
    ) -> None:
        seen: set[int] = set()
        ordered = [s for s in suggestions if s.section.startswith(f"{kind}_")]

        def resolve_target(idx: int, n: int) -> SectionSuggestion | None:
            section_key = f"{kind}_{idx}"
            target = next((s for s in suggestions if s.section == section_key), None)
            if target is None and 0 <= n - 1 < len(ordered):
                target = ordered[n - 1]
            return target

        def keep_original_with_warning(target: SectionSuggestion | None, msg: str) -> None:
            if not target:
                return
            section_idx = None
            if target.section.startswith(f"{kind}_"):
                try:
                    section_idx = int(target.section.split("_", 1)[1])
                except (TypeError, ValueError):
                    section_idx = None
            if section_idx is not None and 0 <= section_idx < length:
                keep = (get_orig_desc(section_idx) or "").strip() or target.original
            else:
                keep = target.original if target.original != "（空）" else target.candidate
            target.candidate = keep
            warns = list(target.warnings or [])
            warns.append(msg)
            target.warnings = warns

        for n, idx, item in self._normalize_llm_indices(items, length):
            desc = str(item.get("description") or "").strip()
            target = resolve_target(idx, n)
            if idx < 0 or idx >= length or idx in seen or not desc:
                keep_original_with_warning(
                    target, f"第 {n} 条润色未匹配到原文段落，已保留原文"
                )
                continue
            seen.add(idx)
            orig_desc = (get_orig_desc(idx) or "").strip()
            if not orig_desc:
                keep_original_with_warning(
                    target, f"第 {n} 条润色未匹配到原文段落，已保留原文"
                )
                continue
            if self._char_overlap_ratio(orig_desc, desc) < 0.15:
                keep_original_with_warning(
                    target, f"第 {n} 条润色与原文关联度过低，已保留原文"
                )
                continue

            set_polished_desc(idx, desc)
            section_key = f"{kind}_{idx}"
            for s in suggestions:
                if s.section == section_key:
                    s.candidate = desc
                    s.suggestion = "大模型润色：在不新增事实的前提下优化表达。"
                    s.rules_applied = list(dict.fromkeys([*(s.rules_applied or []), "llm_polish"]))

    def _llm_polish(
        self,
        original: ResumeStructuredContent,
        optimized: ResumeStructuredContent,
        suggestions: list[SectionSuggestion],
        job_title: str,
        required: list[str],
        usage_meta: dict | None = None,
    ) -> tuple[list[SectionSuggestion], ResumeStructuredContent]:
        """Ask LLM to polish wording only; never invent skills/experience."""
        from app.ai.json_utils import extract_json_object
        from app.ai.provider import get_llm_provider

        provider = get_llm_provider()
        payload = {
            "job_title": job_title,
            "required_skills": required[:16],
            "self_evaluation": original.self_evaluation or "",
            "work": [
                {"index": i, "company": w.company, "title": w.title, "description": w.description or ""}
                for i, w in enumerate(original.work_experience[:4])
            ],
            "projects": [
                {"index": i, "name": p.name, "role": p.role, "description": p.description or ""}
                for i, p in enumerate(original.projects[:4])
            ],
        }
        system = (
            "你是中文简历润色助手。只能改写已有表述，禁止新增技能、公司、项目、数字成果。"
            "index 必须从 0 开始，对应输入 work/projects 数组的下标（与输入中的 index 字段一致）。"
            "输出 JSON：{self_evaluation, work:[{index, description}], projects:[{index, description}], notes:[]}"
        )
        result = provider.chat(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            temperature=0.25,
            max_tokens=1800,
            usage_meta=usage_meta,
        )
        parsed = extract_json_object(result["content"])
        polished = ResumeStructuredContent.model_validate(optimized.model_dump())

        se = str(parsed.get("self_evaluation") or "").strip()
        if se and (original.self_evaluation or "").strip():
            if self._char_overlap_ratio(original.self_evaluation or "", se) < 0.15:
                for s in suggestions:
                    if s.section == "self_evaluation":
                        s.candidate = original.self_evaluation or s.original
                        warns = list(s.warnings or [])
                        warns.append("自我评价润色与原文关联度过低，已保留原文")
                        s.warnings = warns
            else:
                polished.self_evaluation = se
                for s in suggestions:
                    if s.section == "self_evaluation":
                        s.candidate = se
                        s.suggestion = "大模型润色：在不新增事实的前提下优化表达。"
                        s.rules_applied = list(dict.fromkeys([*(s.rules_applied or []), "llm_polish"]))

        self._apply_llm_section_polish(
            kind="work",
            suggestions=suggestions,
            items=list(parsed.get("work") or []),
            length=len(polished.work_experience),
            get_orig_desc=lambda i: original.work_experience[i].description,
            set_polished_desc=lambda i, d: setattr(polished.work_experience[i], "description", d),
        )
        self._apply_llm_section_polish(
            kind="project",
            suggestions=suggestions,
            items=list(parsed.get("projects") or []),
            length=len(polished.projects),
            get_orig_desc=lambda i: original.projects[i].description,
            set_polished_desc=lambda i, d: setattr(polished.projects[i], "description", d),
        )

        # Safety: still never invent skills beyond original+evidenced reorder already applied
        self._assert_no_invented_skills(original, polished)
        return suggestions, polished

    @staticmethod
    def _section_matches_focus(section: str, focus_text: str) -> bool:
        text = focus_text.lower()
        if section == "self_evaluation":
            keys = ("自我评价", "自我介绍", "总结", "评价", "表达")
        elif section == "skills":
            keys = ("技能", "专业技能", "技术栈", "能力")
        elif section.startswith("work_"):
            keys = ("工作", "经历", "职责", "成果", "量化", "工作经历")
        elif section.startswith("project_"):
            keys = ("项目", "项目经历", "技术")
        else:
            return False
        return any(k.lower() in text or k in focus_text for k in keys)

    def _build_suggestions(
        self,
        original: ResumeStructuredContent,
        required: list[str],
        nice: list[str],
        job_title: str,
        focus: str | None = None,
    ) -> tuple[list[SectionSuggestion], ResumeStructuredContent]:
        optimized = ResumeStructuredContent.model_validate(original.model_dump())
        suggestions: list[SectionSuggestion] = []
        mentions = collect_resume_skill_mentions(original)
        focus_text = (focus or "").strip()

        # Skills section: reorder evidenced required skills first; NEVER add missing ones
        evidenced_required = []
        for s in required:
            can = canonicalize_skill(s)
            if can and can in mentions:
                evidenced_required.append(s)
        missing_required = [
            s for s in required if canonicalize_skill(s) and canonicalize_skill(s) not in mentions
        ]

        orig_skill_text = "、".join(x.name for x in original.skills if x.name) or "（空）"
        from app.schemas.resume import SkillItem

        new_skills: list[SkillItem] = []
        seen: set[str] = set()
        for name in evidenced_required + [x.name for x in original.skills if x.name]:
            key = canonicalize_skill(name) or name.lower()
            if key in seen:
                continue
            seen.add(key)
            new_skills.append(SkillItem(name=name, level=""))
        optimized.skills = new_skills

        skill_warnings = [
            f"岗位要求「{s}」在简历中未体现，优化稿不会自动写入；请确认真实掌握后再手动补充。"
            for s in missing_required
        ]
        suggestions.append(
            SectionSuggestion(
                section="skills",
                title="专业技能",
                original=orig_skill_text,
                suggestion="将岗位已体现的必需技能前置展示；未体现技能仅作提示，不写入简历。",
                candidate="、".join(s.name for s in optimized.skills) or orig_skill_text,
                rules_applied=["reorder_evidenced_required_skills", "never_invent_skills"],
                warnings=skill_warnings,
            )
        )

        # Self evaluation: rephrase using only existing text + job title mention if already related
        orig_eval = original.self_evaluation or ""
        if orig_eval.strip():
            candidate = orig_eval.strip()
            if job_title and job_title not in candidate:
                candidate = f"{candidate}\n（投递方向可强调与「{job_title}」相关的已有项目与技能表达，请勿添加未发生经历。）"
            optimized.self_evaluation = original.self_evaluation  # keep original content; suggestion only
            suggestions.append(
                SectionSuggestion(
                    section="self_evaluation",
                    title="自我评价",
                    original=orig_eval,
                    suggestion="在不新增事实的前提下，可突出与目标岗位相关的已有表述。",
                    candidate=candidate,
                    rules_applied=["no_fabricated_claims"],
                    warnings=["候选文本仅供参考，保存前请确认全部为真实信息。"],
                )
            )
        else:
            suggestions.append(
                SectionSuggestion(
                    section="self_evaluation",
                    title="自我评价",
                    original="（空）",
                    suggestion="建议基于真实优势撰写自我评价；系统不会代写虚构内容。",
                    candidate="",
                    rules_applied=["empty_section_prompt_only"],
                    warnings=["请填写真实自我评价，勿复制岗位 JD 冒充经历。"],
                )
            )

        # Work / projects: prompt for quantified outcomes without inventing numbers
        for idx, w in enumerate(original.work_experience):
            orig = w.description or ""
            cand = orig
            warn = []
            if orig and not any(ch.isdigit() for ch in orig):
                warn.append("建议补充可量化成果（用户数、接口量、性能数据等），请填写真实数据。")
                cand = orig + "\n【待补充真实数据】例如：接口数量、耗时优化比例、服务调用量等。"
            suggestions.append(
                SectionSuggestion(
                    section=f"work_{idx}",
                    title=f"工作经历 · {w.company or '未命名'}",
                    original=orig or "（空）",
                    suggestion="优化表达结构，保留原事实；缺失量化指标时仅提示补充。",
                    candidate=cand,
                    rules_applied=["prompt_quantified_outcomes", "keep_original_facts"],
                    warnings=warn,
                )
            )

        for idx, p in enumerate(original.projects):
            orig = p.description or ""
            tech_hint = ""
            for s in evidenced_required:
                if canonicalize_skill(s) in (orig.lower() + " " + (p.name or "").lower()):
                    tech_hint += f"已体现 {s}；"
            cand = orig
            warn = []
            if missing_required:
                warn.append("以下岗位技能未在该项目中体现，不会自动写入：" + "、".join(missing_required[:8]))
            if orig and not any(ch.isdigit() for ch in orig):
                warn.append("建议补充项目真实规模或结果数据。")
                cand = (orig + "\n【待补充真实数据】项目规模/性能/业务结果。").strip()
            suggestions.append(
                SectionSuggestion(
                    section=f"project_{idx}",
                    title=f"项目经历 · {p.name or '未命名'}",
                    original=orig or "（空）",
                    suggestion=f"围绕真实职责与技术栈优化表述。{tech_hint}",
                    candidate=cand,
                    rules_applied=["keep_original_facts", "never_add_missing_skills"],
                    warnings=warn,
                )
            )

        # Apply candidate self_eval only if user later edits; keep optimized content = original facts
        # For skills we already reordered evidenced ones only.
        if focus_text:
            matched_titles: list[str] = []
            for s in suggestions:
                if self._section_matches_focus(s.section, focus_text):
                    s.suggestion = f"【重点】针对你提出的问题：{focus_text}\n{s.suggestion}"
                    s.rules_applied = list(dict.fromkeys([*(s.rules_applied or []), "user_focus"]))
                    matched_titles.append(s.title)
            if matched_titles:
                focus_body = (
                    f"本次聚焦问题：{focus_text}。"
                    f"已在以下板块强化改写提示：{'、'.join(matched_titles)}。"
                )
            else:
                focus_body = (
                    f"本次聚焦问题：{focus_text}。"
                    "该问题未明确对应某一板块，建议优先在工作/项目描述中补充可量化成果与岗位关键词，"
                    "并核对自我评价是否覆盖匹配点。"
                )
            suggestions.insert(
                0,
                SectionSuggestion(
                    section="focus",
                    title="本次聚焦",
                    original="",
                    suggestion=focus_body,
                    candidate="",
                    rules_applied=["user_focus"],
                    warnings=[],
                ),
            )
        return suggestions, optimized

    def _assert_no_invented_skills(
        self, original: ResumeStructuredContent, optimized: ResumeStructuredContent
    ) -> None:
        allowed = set(collect_resume_skill_mentions(original).keys())
        for sk in optimized.skills:
            can = canonicalize_skill(sk.name)
            if can and can not in allowed:
                # also allow exact names that appear in original skill list text variants
                orig_names = {canonicalize_skill(x.name) for x in original.skills}
                if can not in orig_names:
                    raise HTTPException(
                        status_code=400,
                        detail=f"优化内容包含原简历未体现的技能「{sk.name}」，已拒绝保存（禁止编造技能）",
                    )

    def _to_out(self, row: ResumeOptimizationRecord) -> OptimizationOut:
        suggestions = [
            SectionSuggestion.model_validate(x) for x in json.loads(row.suggestions_json or "[]")
        ]
        return OptimizationOut(
            id=row.id,
            resume_id=row.resume_id,
            job_id=row.job_id,
            match_id=row.match_id,
            status=row.status,
            method=row.method,
            focus=getattr(row, "focus", None),
            original_content=ResumeStructuredContent.model_validate_json(row.original_content_json),
            suggestions=suggestions,
            optimized_content=ResumeStructuredContent.model_validate_json(row.optimized_content_json),
            applied_version_number=row.applied_version_number,
            disclaimer=self._disclaimer_for(row.method, suggestions),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    @staticmethod
    def _disclaimer_for(method: str, suggestions: list[SectionSuggestion]) -> str:
        used_llm = method == LLM_METHOD or any(
            "llm_polish" in (s.rules_applied or []) for s in suggestions
        )
        if used_llm:
            return (
                "本结果由规则匹配与模型润色共同生成，仅改写已有表述，未新增事实，"
                "不代表独立大模型分析结论。"
            )
        return "当前为规则化简历优化，暂未接入大模型服务。" + " " + DISCLAIMER
