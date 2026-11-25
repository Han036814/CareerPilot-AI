import io
import uuid
from pathlib import Path

import fitz
import pytest
from docx import Document
from fastapi.testclient import TestClient

API = "/api/v1"


def _register(client: TestClient, suffix: str = "") -> tuple[str, str]:
    email = f"resume_{uuid.uuid4().hex[:10]}{suffix}@example.com"
    password = "Career123"
    resp = client.post(
        f"{API}/auth/register",
        json={"email": email, "password": password, "nickname": f"简历用户{suffix}"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["data"]["access_token"]
    return token, email


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _make_pdf_bytes(text: str) -> bytes:
    """Build a small text PDF with built-in fonts (ASCII / Latin).

    Chinese glyph embedding via system TTC fonts produces multi‑MB files and is
    unsuitable for unit fixtures. Chinese extraction is covered by DOCX tests.
    """
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    for line in text.splitlines() or [""]:
        page.insert_text((72, y), line if line else " ", fontsize=11)
        y += 14
    data = doc.tobytes()
    doc.close()
    return data


def _make_empty_pdf_bytes() -> bytes:
    doc = fitz.open()
    doc.new_page()
    data = doc.tobytes()
    doc.close()
    return data


def _make_docx_bytes(lines: list[str]) -> bytes:
    document = Document()
    for line in lines:
        document.add_paragraph(line)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


# PDF fixture uses English headers (built-in fonts). DOCX keeps Chinese content.
PDF_SAMPLE = """Alex Zhang
Phone: 13812345678
Email: zhangsan@example.com

Education
Peking University 2018.09-2022.06
Bachelor Computer Science

Work Experience
StarLab | Backend Engineer | 2022.07-Present
Built FastAPI services and resume parsing.

Projects
CareerPilot AI
Role: Full-stack developer
Implemented resume upload, parsing and versioning.

Skills
Python, FastAPI, Vue3, MySQL

Certificates
CET-6

Summary
Responsible engineer focused on delivery quality.
"""

DOCX_SAMPLE = """张三
手机：13812345678
邮箱：zhangsan@example.com

教育经历
北京大学 2018.09-2022.06
本科 计算机科学与技术

工作经历
星澜智能 | 后端工程师 | 2022.07-至今
负责 FastAPI 服务开发与简历解析模块。

项目经历
CareerPilot AI
角色：全栈开发
实现简历上传、解析与版本管理。

专业技能
Python, FastAPI, Vue3, MySQL

证书
CET-6

自我评价
认真负责，注重工程质量。
"""


def test_unauthenticated_resume_access(client: TestClient):
    assert client.get(f"{API}/resumes").status_code == 401


def test_upload_pdf_and_persist(client: TestClient):
    token, _ = _register(client, "pdf")
    pdf = _make_pdf_bytes(PDF_SAMPLE)
    files = {"file": ("zhangsan_resume.pdf", pdf, "application/pdf")}
    resp = client.post(f"{API}/resumes/upload", headers=_auth(token), files=files)
    assert resp.status_code == 200, resp.text
    body = resp.json()["data"]
    assert body["parse_status"] == "parsed"
    raw = body["raw_text"] or ""
    assert "zhangsan@example.com" in raw
    assert "13812345678" in raw
    assert body["content"]["basic"]["email"] == "zhangsan@example.com"
    assert body["content"]["basic"]["phone"] == "13812345678"
    assert body["current_version"] == 1
    assert body["content"]["education"] or "Education" in raw
    assert body["content"]["skills"]

    stored = body.get("stored_filename")
    assert stored
    from app.core.config import settings

    path = Path(settings.upload_dir) / stored
    assert path.exists() and path.stat().st_size > 0

    detail = client.get(f"{API}/resumes/{body['id']}", headers=_auth(token))
    assert detail.status_code == 200
    assert detail.json()["data"]["id"] == body["id"]


def test_upload_docx(client: TestClient):
    token, _ = _register(client, "docx")
    docx = _make_docx_bytes(DOCX_SAMPLE.splitlines())
    files = {
        "file": (
            "lisi.docx",
            docx,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    }
    resp = client.post(f"{API}/resumes/upload", headers=_auth(token), files=files)
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["parse_status"] == "parsed"
    assert data["file_ext"] == "docx"
    assert "张三" in (data["raw_text"] or "")
    assert data["content"]["basic"]["email"] == "zhangsan@example.com"
    assert data["content"]["basic"]["phone"] == "13812345678"
    assert data["content"]["basic"]["name"] == "张三"


def test_reject_unsupported_and_oversized(client: TestClient):
    token, _ = _register(client, "bad")
    bad = client.post(
        f"{API}/resumes/upload",
        headers=_auth(token),
        files={"file": ("note.txt", b"hello", "text/plain")},
    )
    assert bad.status_code == 400

    from app.core.config import settings

    huge = b"%PDF-1.4\n" + b"0" * (settings.max_resume_bytes + 10)
    oversized = client.post(
        f"{API}/resumes/upload",
        headers=_auth(token),
        files={"file": ("big.pdf", huge, "application/pdf")},
    )
    assert oversized.status_code == 400


def test_empty_pdf_fails_parse(client: TestClient):
    token, _ = _register(client, "empty")
    empty_pdf = _make_empty_pdf_bytes()

    resp = client.post(
        f"{API}/resumes/upload",
        headers=_auth(token),
        files={"file": ("empty.pdf", empty_pdf, "application/pdf")},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["parse_status"] == "failed"
    assert data["parse_error"]


def test_manual_edit_version_restore_compare(client: TestClient):
    token, _ = _register(client, "ver")
    created = client.post(
        f"{API}/resumes",
        headers=_auth(token),
        json={"title": "手动简历"},
    )
    assert created.status_code == 200
    rid = created.json()["data"]["id"]
    assert created.json()["data"]["current_version"] == 1

    content = created.json()["data"]["content"]
    content["basic"]["name"] = "李四"
    content["basic"]["email"] = "lisi@example.com"
    content["skills"] = [{"name": "Python", "level": ""}]

    updated = client.put(
        f"{API}/resumes/{rid}",
        headers=_auth(token),
        json={"title": "手动简历-修订", "content": content, "change_note": "补充技能"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["current_version"] == 2
    assert updated.json()["data"]["content"]["basic"]["name"] == "李四"

    versions = client.get(f"{API}/resumes/{rid}/versions", headers=_auth(token))
    assert versions.status_code == 200
    assert len(versions.json()["data"]) == 2

    cmp = client.get(
        f"{API}/resumes/{rid}/versions/compare",
        headers=_auth(token),
        params={"left": 1, "right": 2},
    )
    assert cmp.status_code == 200
    assert "basic" in cmp.json()["data"]["changed_sections"] or cmp.json()["data"]["title_changed"]

    restored = client.post(
        f"{API}/resumes/{rid}/versions/1/restore",
        headers=_auth(token),
        json={"change_note": "回退到初始"},
    )
    assert restored.status_code == 200
    assert restored.json()["data"]["current_version"] == 3
    # history kept
    versions2 = client.get(f"{API}/resumes/{rid}/versions", headers=_auth(token))
    assert len(versions2.json()["data"]) == 3


def test_list_detail_delete_download(client: TestClient):
    token, _ = _register(client, "crud")
    pdf = _make_pdf_bytes(PDF_SAMPLE)

    up = client.post(
        f"{API}/resumes/upload",
        headers=_auth(token),
        files={"file": ("dl.pdf", pdf, "application/pdf")},
    )
    assert up.status_code == 200, up.text
    rid = up.json()["data"]["id"]

    listed = client.get(f"{API}/resumes", headers=_auth(token))
    assert listed.status_code == 200
    assert any(i["id"] == rid for i in listed.json()["data"])

    detail = client.get(f"{API}/resumes/{rid}", headers=_auth(token))
    assert detail.status_code == 200

    dl = client.get(f"{API}/resumes/{rid}/download", headers=_auth(token))
    assert dl.status_code == 200
    assert dl.content[:4] == b"%PDF"

    deleted = client.delete(f"{API}/resumes/{rid}", headers=_auth(token))
    assert deleted.status_code == 200
    assert client.get(f"{API}/resumes/{rid}", headers=_auth(token)).status_code == 404


def test_user_isolation(client: TestClient):
    token_a, _ = _register(client, "a")
    token_b, _ = _register(client, "b")
    up = client.post(
        f"{API}/resumes/upload",
        headers=_auth(token_a),
        files={"file": ("a.pdf", _make_pdf_bytes(PDF_SAMPLE), "application/pdf")},
    )
    assert up.status_code == 200, up.text
    rid = up.json()["data"]["id"]

    assert client.get(f"{API}/resumes/{rid}", headers=_auth(token_b)).status_code == 404
    assert client.get(f"{API}/resumes/{rid}/download", headers=_auth(token_b)).status_code == 404
    assert client.delete(f"{API}/resumes/{rid}", headers=_auth(token_b)).status_code == 404
    assert (
        client.put(
            f"{API}/resumes/{rid}",
            headers=_auth(token_b),
            json={"content": up.json()["data"]["content"]},
        ).status_code
        == 404
    )


def test_ai_rule_engine_analyze(client: TestClient):
    token, _ = _register(client, "ai")
    status = client.get(f"{API}/resumes/ai/status", headers=_auth(token))
    assert status.status_code == 200
    assert status.json()["data"]["configured"] is True
    assert "规则" in status.json()["data"]["message"]

    up = client.post(
        f"{API}/resumes",
        headers=_auth(token),
        json={"title": "AI入口"},
    )
    rid = up.json()["data"]["id"]
    analyze = client.post(f"{API}/resumes/{rid}/analyze", headers=_auth(token))
    assert analyze.status_code == 200, analyze.text
    data = analyze.json()["data"]
    assert data["provider"] == "rule-engine"
    assert isinstance(data["completeness_score"], (int, float))
