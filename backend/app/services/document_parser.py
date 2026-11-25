"""Real PDF/DOCX text extraction. No OCR, no fabricated content."""

from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF
from docx import Document


class DocumentParseError(Exception):
    def __init__(self, message: str, *, scan_like: bool = False):
        super().__init__(message)
        self.message = message
        self.scan_like = scan_like


def extract_text_from_pdf(file_path: Path) -> str:
    if not file_path.exists() or file_path.stat().st_size == 0:
        raise DocumentParseError("PDF 文件为空或不可读")

    try:
        doc = fitz.open(file_path)
    except Exception as exc:  # noqa: BLE001
        raise DocumentParseError(f"PDF 文件损坏或无法打开：{exc}") from exc

    try:
        if doc.page_count == 0:
            raise DocumentParseError("PDF 不包含任何页面")

        parts: list[str] = []
        image_only_pages = 0
        for page in doc:
            text = (page.get_text("text") or "").strip()
            if text:
                parts.append(text)
            else:
                # Heuristic: page has images but no extractable text → likely scan
                if page.get_images():
                    image_only_pages += 1

        joined = "\n".join(parts).strip()
        if not joined:
            if image_only_pages > 0:
                raise DocumentParseError(
                    "该 PDF 疑似扫描件/图片简历，当前暂不支持 OCR 识别扫描图片中的文字。"
                    "请上传可选中文本的 PDF，或改用 DOCX。",
                    scan_like=True,
                )
            raise DocumentParseError("未能从 PDF 中提取到任何文本内容")
        return joined
    finally:
        doc.close()


def extract_text_from_docx(file_path: Path) -> str:
    if not file_path.exists() or file_path.stat().st_size == 0:
        raise DocumentParseError("DOCX 文件为空或不可读")

    try:
        document = Document(str(file_path))
    except Exception as exc:  # noqa: BLE001
        raise DocumentParseError(f"DOCX 文件损坏或无法打开：{exc}") from exc

    lines: list[str] = []
    for p in document.paragraphs:
        t = (p.text or "").strip()
        if t:
            lines.append(t)

    for table in document.tables:
        for row in table.rows:
            cells = [(c.text or "").strip() for c in row.cells]
            cell_line = " | ".join([c for c in cells if c])
            if cell_line:
                lines.append(cell_line)

    joined = "\n".join(lines).strip()
    if not joined:
        raise DocumentParseError("未能从 DOCX 中提取到任何文本内容")
    return joined


def extract_text_from_image(file_path: Path) -> str:
    """Image resumes are accepted for storage; OCR is not enabled yet."""
    if not file_path.exists() or file_path.stat().st_size == 0:
        raise DocumentParseError("图片文件为空或不可读")
    # No OCR in current stack — caller treats this as an image resume needing manual fill.
    raise DocumentParseError(
        "已接收图片简历。当前未启用 OCR 文字识别，请在编辑页手动完善姓名、经历等字段；原图已保存可下载查看。",
        scan_like=True,
    )


def extract_text(file_path: Path, ext: str) -> str:
    ext = ext.lower().lstrip(".")
    if ext == "pdf":
        return extract_text_from_pdf(file_path)
    if ext == "docx":
        return extract_text_from_docx(file_path)
    if ext in {"png", "jpg", "jpeg", "webp"}:
        return extract_text_from_image(file_path)
    raise DocumentParseError(f"不支持的文件类型：.{ext}")
