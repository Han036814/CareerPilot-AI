from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.ai import ResumeAnalyzer
from app.core.config import settings
from app.models.resume import Resume, ResumeVersion
from app.models.user import User
from app.repositories.resume_repository import ResumeRepository
from app.schemas.resume import (
    AIAnalyzeStatus,
    ResumeCreateManual,
    ResumeDetail,
    ResumeListItem,
    ResumeStructuredContent,
    ResumeUpdateRequest,
    ResumeVersionDetail,
    ResumeVersionItem,
    RestoreVersionRequest,
    VersionCompareResult,
)
from app.services.document_parser import DocumentParseError, extract_text
from app.services.structure_extractor import extract_structured_content
from app.utils.files import ensure_upload_dir, save_bytes, validate_and_read_upload


def _loads_content(raw: str | None) -> ResumeStructuredContent:
    if not raw:
        return ResumeStructuredContent()
    try:
        return ResumeStructuredContent.model_validate_json(raw)
    except Exception:  # noqa: BLE001
        return ResumeStructuredContent(extraction_notes=["结构化 JSON 损坏，已回退为空结构"])


def _dumps_content(content: ResumeStructuredContent) -> str:
    return content.model_dump_json()


class ResumeService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = ResumeRepository(db)
        ensure_upload_dir()

    def list_resumes(self, user: User) -> list[ResumeListItem]:
        items = []
        for r in self.repo.list_by_user(user.id):
            content = _loads_content(r.structured_json)
            items.append(
                ResumeListItem(
                    id=r.id,
                    title=r.title,
                    source=r.source,
                    parse_status=r.parse_status,
                    parse_error=r.parse_error,
                    original_filename=r.original_filename,
                    file_ext=r.file_ext,
                    file_size=r.file_size,
                    current_version=r.current_version,
                    basic_name=content.basic.name,
                    basic_email=content.basic.email,
                    target_position=content.basic.target_position,
                    created_at=r.created_at,
                    updated_at=r.updated_at,
                )
            )
        return items

    def get_detail(self, user: User, resume_id: int) -> ResumeDetail:
        resume = self._owned(resume_id, user.id)
        return self._to_detail(resume)

    def create_manual(self, user: User, payload: ResumeCreateManual) -> ResumeDetail:
        content = payload.content or ResumeStructuredContent(
            extraction_notes=["手动创建的空白简历，请完善各字段"]
        )
        if not content.basic.photo_url:
            content.basic.photo_url = "/demo/resume-id-photo.jpg"
        resume = Resume(
            user_id=user.id,
            title=payload.title.strip(),
            source="manual",
            parse_status="parsed",
            raw_text="",
            structured_json=_dumps_content(content),
            current_version=1,
        )
        resume = self.repo.add(resume)
        self._create_version(
            resume,
            content=content,
            raw_text="",
            change_note="初始版本（手动创建）",
            version_number=1,
        )
        return self._to_detail(self.repo.get_owned(resume.id, user.id))  # type: ignore[arg-type]

    async def upload(self, user: User, file: UploadFile) -> ResumeDetail:
        data, original, stored, mime = await validate_and_read_upload(file)
        path = save_bytes(stored, data)
        ext = Path(stored).suffix.lower().lstrip(".")
        title = Path(original).stem[:180] or "未命名简历"

        resume = Resume(
            user_id=user.id,
            title=title,
            source="upload",
            original_filename=original,
            stored_filename=stored,
            file_path=str(path),
            file_ext=ext,
            file_size=len(data),
            mime_type=mime,
            parse_status="parsing",
            current_version=1,
        )
        resume = self.repo.add(resume)

        try:
            raw_text = extract_text(path, ext)
            content = extract_structured_content(raw_text)
            if not content.basic.photo_url:
                content.basic.photo_url = "/demo/resume-id-photo.jpg"
            resume.raw_text = raw_text
            resume.structured_json = _dumps_content(content)
            resume.parse_status = "parsed"
            resume.parse_error = None
        except DocumentParseError as exc:
            # Image / scan-like uploads：保存原件，标记为需手动完善（不算失败）
            if exc.scan_like or ext in {"png", "jpg", "jpeg", "webp"}:
                empty = ResumeStructuredContent(
                    extraction_notes=[
                        exc.message,
                        "原文件已保存，可在编辑页完善结构化信息后用于匹配 / 面试。",
                    ]
                )
                if not empty.basic.photo_url:
                    empty.basic.photo_url = "/demo/resume-id-photo.jpg"
                resume.raw_text = f"[图片/扫描简历] {original}"
                resume.structured_json = _dumps_content(empty)
                resume.parse_status = "parsed"
                resume.parse_error = None
                content = empty
            else:
                empty = ResumeStructuredContent(
                    extraction_notes=[exc.message, "解析失败，请重新上传或改为手动编辑"]
                )
                resume.raw_text = ""
                resume.structured_json = _dumps_content(empty)
                resume.parse_status = "failed"
                resume.parse_error = exc.message
                content = empty
        except Exception as exc:  # noqa: BLE001
            empty = ResumeStructuredContent(
                extraction_notes=[f"解析异常：{exc}", "请重新上传或改为手动编辑"]
            )
            resume.raw_text = ""
            resume.structured_json = _dumps_content(empty)
            resume.parse_status = "failed"
            resume.parse_error = str(exc)
            content = empty

        resume = self.repo.save(resume)
        self._create_version(
            resume,
            content=content,
            raw_text=resume.raw_text or "",
            change_note="初始版本（上传解析）",
            version_number=1,
        )
        return self._to_detail(resume)

    def update(self, user: User, resume_id: int, payload: ResumeUpdateRequest) -> ResumeDetail:
        resume = self._owned(resume_id, user.id)
        if payload.title:
            resume.title = payload.title.strip()
        resume.structured_json = _dumps_content(payload.content)
        # Keep raw_text as original extraction; edited structure is authoritative
        next_ver = resume.current_version + 1
        resume.current_version = next_ver
        if resume.parse_status == "failed" and payload.content:
            # Manual fix after failed parse is allowed
            resume.parse_status = "parsed"
            resume.parse_error = None
        resume = self.repo.save(resume)
        self._create_version(
            resume,
            content=payload.content,
            raw_text=resume.raw_text or "",
            change_note=payload.change_note or "手动保存",
            version_number=next_ver,
        )
        return self._to_detail(resume)

    def delete(self, user: User, resume_id: int) -> None:
        resume = self._owned(resume_id, user.id)
        self.repo.soft_delete(resume)

    def download_path(self, user: User, resume_id: int) -> tuple[Path, str, str]:
        resume = self._owned(resume_id, user.id)
        if not resume.stored_filename or not resume.file_path:
            raise HTTPException(status_code=404, detail="该简历没有可下载的原始文件")
        path = Path(resume.file_path)
        # Ensure path stays under upload dir
        base = Path(settings.upload_dir).resolve()
        resolved = path.resolve()
        if not str(resolved).startswith(str(base)) or not resolved.exists():
            raise HTTPException(status_code=404, detail="原始文件不存在或路径非法")
        filename = resume.original_filename or resolved.name
        media = resume.mime_type or "application/octet-stream"
        return resolved, filename, media

    def list_versions(self, user: User, resume_id: int) -> list[ResumeVersionItem]:
        resume = self._owned(resume_id, user.id)
        versions = self.repo.list_versions(resume.id, user.id)
        return [
            ResumeVersionItem(
                id=v.id,
                resume_id=v.resume_id,
                version_number=v.version_number,
                title=v.title,
                change_note=v.change_note,
                created_at=v.created_at,
                is_current=v.version_number == resume.current_version,
            )
            for v in versions
        ]

    def get_version(
        self, user: User, resume_id: int, version_number: int
    ) -> ResumeVersionDetail:
        resume = self._owned(resume_id, user.id)
        version = self.repo.get_version_owned(resume_id, version_number, user.id)
        if not version:
            raise HTTPException(status_code=404, detail="版本不存在")
        return ResumeVersionDetail(
            id=version.id,
            resume_id=version.resume_id,
            version_number=version.version_number,
            title=version.title,
            change_note=version.change_note,
            content=_loads_content(version.structured_json),
            raw_text=version.raw_text,
            created_at=version.created_at,
            is_current=version.version_number == resume.current_version,
        )

    def compare_versions(
        self, user: User, resume_id: int, left: int, right: int
    ) -> VersionCompareResult:
        self._owned(resume_id, user.id)
        lv = self.repo.get_version_owned(resume_id, left, user.id)
        rv = self.repo.get_version_owned(resume_id, right, user.id)
        if not lv or not rv:
            raise HTTPException(status_code=404, detail="对比版本不存在")
        left_c = _loads_content(lv.structured_json)
        right_c = _loads_content(rv.structured_json)
        changed: list[str] = []
        diffs: list[dict[str, Any]] = []

        def track(section: str, a: Any, b: Any) -> None:
            if a != b:
                changed.append(section)
                diffs.append({"section": section, "left": a, "right": b})

        track("title", lv.title, rv.title)
        track("basic", left_c.basic.model_dump(), right_c.basic.model_dump())
        track("education", [x.model_dump() for x in left_c.education], [x.model_dump() for x in right_c.education])
        track(
            "work_experience",
            [x.model_dump() for x in left_c.work_experience],
            [x.model_dump() for x in right_c.work_experience],
        )
        track("projects", [x.model_dump() for x in left_c.projects], [x.model_dump() for x in right_c.projects])
        track("skills", [x.model_dump() for x in left_c.skills], [x.model_dump() for x in right_c.skills])
        track(
            "certificates",
            [x.model_dump() for x in left_c.certificates],
            [x.model_dump() for x in right_c.certificates],
        )
        track("self_evaluation", left_c.self_evaluation, right_c.self_evaluation)

        return VersionCompareResult(
            resume_id=resume_id,
            left_version=left,
            right_version=right,
            title_changed=lv.title != rv.title,
            left_title=lv.title,
            right_title=rv.title,
            left_content=left_c,
            right_content=right_c,
            changed_sections=changed,
            diff_summary=diffs,
        )

    def restore_version(
        self, user: User, resume_id: int, version_number: int, payload: RestoreVersionRequest
    ) -> ResumeDetail:
        resume = self._owned(resume_id, user.id)
        version = self.repo.get_version_owned(resume_id, version_number, user.id)
        if not version:
            raise HTTPException(status_code=404, detail="版本不存在")

        content = _loads_content(version.structured_json)
        next_ver = resume.current_version + 1
        resume.title = version.title
        resume.structured_json = version.structured_json
        # Keep current raw_text unless version has its own snapshot
        if version.raw_text is not None:
            resume.raw_text = version.raw_text
        resume.current_version = next_ver
        resume.parse_status = "parsed"
        resume.parse_error = None
        resume = self.repo.save(resume)
        self._create_version(
            resume,
            content=content,
            raw_text=resume.raw_text or "",
            change_note=payload.change_note or f"从版本 v{version_number} 恢复",
            version_number=next_ver,
        )
        return self._to_detail(resume)

    def ai_status(self) -> AIAnalyzeStatus:
        data = ResumeAnalyzer().status()
        return AIAnalyzeStatus(**data)

    def ai_analyze(self, user: User, resume_id: int) -> dict:
        resume = self._owned(resume_id, user.id)
        from app.ai.schemas import ResumeAnalysisRequest

        from app.services.usage import make_usage_meta

        result = ResumeAnalyzer().analyze(
            ResumeAnalysisRequest(
                resume_id=resume.id,
                raw_text=resume.raw_text or "",
                structured_json=resume.structured_json or "",
            ),
            usage_meta=make_usage_meta(user.id, "resume_analyze"),
        )
        return result.model_dump()

    def _owned(self, resume_id: int, user_id: int) -> Resume:
        resume = self.repo.get_owned(resume_id, user_id)
        if not resume:
            raise HTTPException(status_code=404, detail="简历不存在或无权访问")
        return resume

    def _create_version(
        self,
        resume: Resume,
        *,
        content: ResumeStructuredContent,
        raw_text: str,
        change_note: str,
        version_number: int,
    ) -> ResumeVersion:
        version = ResumeVersion(
            resume_id=resume.id,
            user_id=resume.user_id,
            version_number=version_number,
            title=resume.title,
            structured_json=_dumps_content(content),
            raw_text=raw_text,
            change_note=change_note,
        )
        return self.repo.add_version(version)

    def _to_detail(self, resume: Resume) -> ResumeDetail:
        return ResumeDetail(
            id=resume.id,
            title=resume.title,
            source=resume.source,
            parse_status=resume.parse_status,
            parse_error=resume.parse_error,
            original_filename=resume.original_filename,
            stored_filename=resume.stored_filename,
            file_ext=resume.file_ext,
            file_size=resume.file_size,
            mime_type=resume.mime_type,
            raw_text=resume.raw_text,
            content=_loads_content(resume.structured_json),
            current_version=resume.current_version,
            created_at=resume.created_at,
            updated_at=resume.updated_at,
        )
