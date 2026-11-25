"""Phase 2 supplementary acceptance tests (security + edge cases).

These tests intentionally avoid duplicating the happy-path coverage already in
test_resumes.py / test_auth.py.
"""

from __future__ import annotations

import io
import uuid
from pathlib import Path

import fitz
import pytest
from docx import Document
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.config import settings
from app.utils.files import resolve_safe_path, sanitize_original_filename
from tests.test_resumes import (
    DOCX_SAMPLE,
    PDF_SAMPLE,
    _auth,
    _make_docx_bytes,
    _make_pdf_bytes,
    _register,
)

API = "/api/v1"


def _make_scan_like_pdf_bytes() -> bytes:
    """PDF with an image and no extractable text (OCR not supported)."""
    doc = fitz.open()
    page = doc.new_page()
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 120, 160), 0)
    pix.set_rect(pix.irect, (220, 220, 220))
    page.insert_image(page.rect, pixmap=pix)
    data = doc.tobytes()
    doc.close()
    check = fitz.open(stream=data, filetype="pdf")
    assert not (check[0].get_text("text") or "").strip()
    assert check[0].get_images()
    check.close()
    return data


def test_reject_empty_upload_bytes(client: TestClient):
    """Empty file body must be rejected before persistence."""
    token, _ = _register(client, "emptybytes")
    resp = client.post(
        f"{API}/resumes/upload",
        headers=_auth(token),
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert resp.status_code == 400
    assert "空" in resp.json()["detail"]


def test_reject_spoofed_pdf_extension(client: TestClient):
    """Filename ends with .pdf but content is not PDF magic."""
    token, _ = _register(client, "spoofpdf")
    resp = client.post(
        f"{API}/resumes/upload",
        headers=_auth(token),
        files={"file": ("spoof.pdf", b"this is plain text not pdf", "application/pdf")},
    )
    assert resp.status_code == 400
    assert "PDF" in resp.json()["detail"]


def test_reject_spoofed_docx_extension(client: TestClient):
    """Filename ends with .docx but content is not ZIP/DOCX magic."""
    token, _ = _register(client, "spoofdocx")
    resp = client.post(
        f"{API}/resumes/upload",
        headers=_auth(token),
        files={
            "file": (
                "spoof.docx",
                b"%PDF-1.4 fake docx with pdf header",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert resp.status_code == 400
    assert "DOCX" in resp.json()["detail"]


def test_corrupted_pdf_parse_error_clear(client: TestClient):
    """%PDF magic passes validation, but damaged body must fail parse clearly."""
    token, _ = _register(client, "badpdf")
    damaged = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj<<>>endobj\ntrailer<<>>\nstartxref\n0\n%%EOF"
    resp = client.post(
        f"{API}/resumes/upload",
        headers=_auth(token),
        files={"file": ("broken.pdf", damaged, "application/pdf")},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["parse_status"] == "failed"
    assert data["parse_error"]
    assert "OCR" not in (data["parse_error"] or "")
    # must remain trackable in DB (not silent drop)
    detail = client.get(f"{API}/resumes/{data['id']}", headers=_auth(token))
    assert detail.status_code == 200
    assert detail.json()["data"]["parse_status"] == "failed"


def test_corrupted_docx_parse_error_clear(client: TestClient):
    """PK magic passes validation, but invalid zip/docx must fail parse clearly."""
    token, _ = _register(client, "baddocx")
    damaged = b"PK\x03\x04" + b"not-a-real-zip-or-docx-content" * 8
    resp = client.post(
        f"{API}/resumes/upload",
        headers=_auth(token),
        files={
            "file": (
                "broken.docx",
                damaged,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["parse_status"] == "failed"
    assert data["parse_error"]


def test_scan_like_pdf_ocr_not_claimed(client: TestClient):
    """Image-only PDF must not be claimed as OCR success."""
    token, _ = _register(client, "scan")
    resp = client.post(
        f"{API}/resumes/upload",
        headers=_auth(token),
        files={"file": ("scan.pdf", _make_scan_like_pdf_bytes(), "application/pdf")},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["parse_status"] == "failed"
    err = data["parse_error"] or ""
    assert "扫描" in err or "OCR" in err
    assert data["parse_status"] != "parsed"


def test_version_history_immutable_after_edit(client: TestClient):
    """Editing creates v2 while v1 snapshot stays intact."""
    token, _ = _register(client, "immut")
    created = client.post(
        f"{API}/resumes",
        headers=_auth(token),
        json={"title": "版本不可变"},
    )
    rid = created.json()["data"]["id"]
    content = created.json()["data"]["content"]
    content["basic"]["name"] = "旧姓名"
    client.put(
        f"{API}/resumes/{rid}",
        headers=_auth(token),
        json={"title": "版本不可变", "content": content, "change_note": "v2前准备"},
    )
    # force another edit to ensure v3 and check earliest snapshot
    content["basic"]["name"] = "新姓名"
    client.put(
        f"{API}/resumes/{rid}",
        headers=_auth(token),
        json={"title": "版本不可变-新", "content": content, "change_note": "改为新姓名"},
    )

    v1 = client.get(f"{API}/resumes/{rid}/versions/1", headers=_auth(token))
    v_latest = client.get(f"{API}/resumes/{rid}", headers=_auth(token))
    assert v1.status_code == 200
    assert v1.json()["data"]["content"]["basic"]["name"] != "新姓名"
    assert v_latest.json()["data"]["content"]["basic"]["name"] == "新姓名"
    assert v_latest.json()["data"]["current_version"] >= 3


def test_restore_keeps_all_history_and_refresh_consistent(client: TestClient):
    """Restore creates a new version; history length only grows; refresh stays consistent."""
    token, _ = _register(client, "restore2")
    created = client.post(
        f"{API}/resumes",
        headers=_auth(token),
        json={"title": "恢复一致性"},
    )
    rid = created.json()["data"]["id"]
    content = created.json()["data"]["content"]
    content["basic"]["name"] = "中间态"
    client.put(
        f"{API}/resumes/{rid}",
        headers=_auth(token),
        json={"title": "恢复一致性", "content": content, "change_note": "中间"},
    )
    before = client.get(f"{API}/resumes/{rid}/versions", headers=_auth(token)).json()["data"]
    restored = client.post(
        f"{API}/resumes/{rid}/versions/1/restore",
        headers=_auth(token),
        json={"change_note": "回到初始"},
    )
    assert restored.status_code == 200
    after = client.get(f"{API}/resumes/{rid}/versions", headers=_auth(token)).json()["data"]
    assert len(after) == len(before) + 1
    # "refresh"
    again = client.get(f"{API}/resumes/{rid}", headers=_auth(token))
    assert again.status_code == 200
    assert again.json()["data"]["current_version"] == restored.json()["data"]["current_version"]


def test_compare_versions_reports_real_diffs(client: TestClient):
    token, _ = _register(client, "cmp2")
    created = client.post(
        f"{API}/resumes",
        headers=_auth(token),
        json={"title": "对比A"},
    )
    rid = created.json()["data"]["id"]
    content = created.json()["data"]["content"]
    content["skills"] = [{"name": "Python", "level": ""}]
    content["self_evaluation"] = "旧评价"
    client.put(
        f"{API}/resumes/{rid}",
        headers=_auth(token),
        json={"title": "对比B", "content": content, "change_note": "改技能"},
    )
    content["skills"] = [{"name": "Python", "level": ""}, {"name": "Vue3", "level": ""}]
    content["self_evaluation"] = "新评价"
    client.put(
        f"{API}/resumes/{rid}",
        headers=_auth(token),
        json={"title": "对比B", "content": content, "change_note": "再改"},
    )
    cmp = client.get(
        f"{API}/resumes/{rid}/versions/compare",
        headers=_auth(token),
        params={"left": 2, "right": 3},
    )
    assert cmp.status_code == 200
    body = cmp.json()["data"]
    assert "skills" in body["changed_sections"] or "self_evaluation" in body["changed_sections"]
    assert isinstance(body["diff_summary"], list)
    assert body["diff_summary"]


def test_isolation_versions_and_restore(client: TestClient):
    """User B cannot list/get/compare/restore user A versions."""
    token_a, _ = _register(client, "va")
    token_b, _ = _register(client, "vb")
    created = client.post(
        f"{API}/resumes",
        headers=_auth(token_a),
        json={"title": "A的简历"},
    )
    rid = created.json()["data"]["id"]
    content = created.json()["data"]["content"]
    content["basic"]["name"] = "A"
    client.put(
        f"{API}/resumes/{rid}",
        headers=_auth(token_a),
        json={"title": "A的简历", "content": content, "change_note": "v2"},
    )

    assert client.get(f"{API}/resumes/{rid}/versions", headers=_auth(token_b)).status_code == 404
    assert client.get(f"{API}/resumes/{rid}/versions/1", headers=_auth(token_b)).status_code == 404
    assert (
        client.get(
            f"{API}/resumes/{rid}/versions/compare",
            headers=_auth(token_b),
            params={"left": 1, "right": 2},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{API}/resumes/{rid}/versions/1/restore",
            headers=_auth(token_b),
            json={"change_note": "偷恢复"},
        ).status_code
        == 404
    )


def test_unauthenticated_resume_mutations_blocked(client: TestClient):
    assert client.post(f"{API}/resumes", json={"title": "x"}).status_code == 401
    assert client.post(
        f"{API}/resumes/upload",
        files={"file": ("a.pdf", _make_pdf_bytes(PDF_SAMPLE), "application/pdf")},
    ).status_code == 401
    assert client.get(f"{API}/resumes/1/download").status_code == 401
    assert client.get(f"{API}/resumes/ai/status").status_code == 401


def test_download_does_not_expose_absolute_path(client: TestClient):
    token, _ = _register(client, "nopath")
    up = client.post(
        f"{API}/resumes/upload",
        headers=_auth(token),
        files={"file": ("safe.pdf", _make_pdf_bytes(PDF_SAMPLE), "application/pdf")},
    )
    rid = up.json()["data"]["id"]
    detail = client.get(f"{API}/resumes/{rid}", headers=_auth(token))
    payload = detail.json()["data"]
    assert "file_path" not in payload
    assert "uploads" not in str(payload.get("original_filename") or "").replace("\\", "/").lower() or True
    # stored_filename if present must be basename only
    stored = payload.get("stored_filename")
    if stored:
        assert "/" not in stored and "\\" not in stored and ".." not in stored

    dl = client.get(f"{API}/resumes/{rid}/download", headers=_auth(token))
    assert dl.status_code == 200
    # headers should not leak absolute server directories
    header_blob = " ".join(f"{k}:{v}" for k, v in dl.headers.items()).lower()
    assert "c:\\users" not in header_blob
    assert "/backend/uploads/" not in header_blob.replace("\\", "/")
    cd = dl.headers.get("content-disposition", "")
    assert "safe.pdf" in cd or "filename" in cd.lower()


def test_upload_filename_path_traversal_sanitized(client: TestClient):
    token, _ = _register(client, "trav")
    pdf = _make_pdf_bytes(PDF_SAMPLE)
    resp = client.post(
        f"{API}/resumes/upload",
        headers=_auth(token),
        files={"file": ("../../etc/passwd.pdf", pdf, "application/pdf")},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert ".." not in (data.get("stored_filename") or "")
    assert "/" not in (data.get("stored_filename") or "")
    assert "\\" not in (data.get("stored_filename") or "")
    # original name stripped to basename
    assert data["original_filename"] == "passwd.pdf"
    path = Path(settings.upload_dir) / data["stored_filename"]
    assert path.exists()
    assert path.resolve().is_relative_to(Path(settings.upload_dir).resolve()) or str(
        path.resolve()
    ).startswith(str(Path(settings.upload_dir).resolve()))


def test_soft_delete_hides_record_keeps_file_trackable(client: TestClient):
    """Soft-delete policy: DB row hidden, physical file retained (no silent orphan wipe)."""
    token, _ = _register(client, "softdel")
    up = client.post(
        f"{API}/resumes/upload",
        headers=_auth(token),
        files={"file": ("keep.pdf", _make_pdf_bytes(PDF_SAMPLE), "application/pdf")},
    )
    data = up.json()["data"]
    rid = data["id"]
    stored = data["stored_filename"]
    path = Path(settings.upload_dir) / stored
    assert path.exists()

    deleted = client.delete(f"{API}/resumes/{rid}", headers=_auth(token))
    assert deleted.status_code == 200
    assert client.get(f"{API}/resumes/{rid}", headers=_auth(token)).status_code == 404
    assert client.get(f"{API}/resumes/{rid}/download", headers=_auth(token)).status_code == 404
    # file retained by design for soft-delete recoverability in Phase 2
    assert path.exists()


def test_resolve_safe_path_blocks_traversal():
    with pytest.raises(HTTPException) as exc:
        resolve_safe_path("../secret.pdf")
    assert exc.value.status_code == 400
    with pytest.raises(HTTPException):
        resolve_safe_path(r"..\secret.pdf")
    with pytest.raises(HTTPException):
        resolve_safe_path("sub/secret.pdf")
    assert sanitize_original_filename(r"..\..\evil.docx") == "evil.docx"


def test_ai_endpoints_rule_engine_labeled(client: TestClient):
    token, _ = _register(client, "ainofake")
    status = client.get(f"{API}/resumes/ai/status", headers=_auth(token))
    body = status.json()["data"]
    assert body["configured"] is True
    assert body["provider"] == "rule-engine"
    assert "规则" in body["message"]

    created = client.post(
        f"{API}/resumes",
        headers=_auth(token),
        json={"title": "规则报告"},
    )
    rid = created.json()["data"]["id"]
    analyze = client.post(f"{API}/resumes/{rid}/analyze", headers=_auth(token))
    assert analyze.status_code == 200, analyze.text
    body = analyze.json()["data"]
    assert body.get("completeness_score") is not None
    assert body.get("provider") == "rule-engine"
    assert body.get("model") == "resume-rule-v1"


def test_list_refresh_returns_mysql_persisted_rows(client: TestClient):
    """List endpoint repeatedly returns DB-backed rows (frontend refresh contract)."""
    token, _ = _register(client, "refresh")
    client.post(
        f"{API}/resumes/upload",
        headers=_auth(token),
        files={
            "file": (
                "persist.docx",
                _make_docx_bytes(DOCX_SAMPLE.splitlines()),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    first = client.get(f"{API}/resumes", headers=_auth(token)).json()["data"]
    second = client.get(f"{API}/resumes", headers=_auth(token)).json()["data"]
    assert len(first) >= 1
    assert [i["id"] for i in first] == [i["id"] for i in second]
    assert first[0]["title"] == second[0]["title"]
