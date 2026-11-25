from __future__ import annotations

import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from app.core.config import settings


ALLOWED_EXT = {".pdf", ".docx", ".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_MIME = {
    ".pdf": {"application/pdf", "application/x-pdf", "binary/octet-stream", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
        "binary/octet-stream",
    },
    ".png": {"image/png", "application/octet-stream", "binary/octet-stream"},
    ".jpg": {"image/jpeg", "image/jpg", "application/octet-stream", "binary/octet-stream"},
    ".jpeg": {"image/jpeg", "image/jpg", "application/octet-stream", "binary/octet-stream"},
    ".webp": {"image/webp", "application/octet-stream", "binary/octet-stream"},
}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def ensure_upload_dir() -> Path:
    path = Path(settings.upload_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def sanitize_original_filename(filename: str | None) -> str:
    name = (filename or "resume").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[\x00-\x1f]", "", name).strip()
    if not name:
        name = "resume"
    return name[:200]


def detect_extension(filename: str) -> str:
    return Path(filename).suffix.lower()


async def validate_and_read_upload(file: UploadFile) -> tuple[bytes, str, str, str]:
    original = sanitize_original_filename(file.filename)
    ext = detect_extension(original)
    if ext not in ALLOWED_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="仅支持 PDF、DOCX 或图片简历（PNG / JPG / WEBP）",
        )

    content_type = (file.content_type or "").lower()
    if content_type and content_type not in ALLOWED_MIME[ext]:
        # Some browsers send empty/odd MIME; allow empty, reject clearly wrong types
        if content_type not in ("", "application/octet-stream", "binary/octet-stream"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"文件 MIME 类型不被允许：{content_type}",
            )

    data = await file.read()
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="上传文件为空")
    if len(data) > settings.max_resume_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"文件大小超过限制（最大 {settings.max_resume_size_mb}MB）",
        )

    # Magic-byte checks
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="文件内容不是有效的 PDF")
    if ext == ".docx" and not data.startswith(b"PK"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="文件内容不是有效的 DOCX")
    if ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="文件内容不是有效的 PNG")
    if ext in {".jpg", ".jpeg"} and not data.startswith(b"\xff\xd8\xff"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="文件内容不是有效的 JPG")
    if ext == ".webp" and not (len(data) >= 12 and data[0:4] == b"RIFF" and data[8:12] == b"WEBP"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="文件内容不是有效的 WEBP")

    stored = f"{uuid.uuid4().hex}{ext}"
    return data, original, stored, content_type or next(iter(ALLOWED_MIME[ext]))


def resolve_safe_path(stored_filename: str) -> Path:
    base = ensure_upload_dir().resolve()
    # Prevent path traversal: only allow basename
    name = Path(stored_filename).name
    if name != stored_filename or ".." in stored_filename or "/" in stored_filename or "\\" in stored_filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="非法文件路径")
    path = (base / name).resolve()
    if not str(path).startswith(str(base)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="非法文件路径")
    return path


def save_bytes(stored_filename: str, data: bytes) -> Path:
    path = resolve_safe_path(stored_filename)
    path.write_bytes(data)
    return path
