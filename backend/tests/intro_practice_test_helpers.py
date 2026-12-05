"""Shared helpers for intro-practice tests (server-side expression seeding)."""

from __future__ import annotations

import json

from app.core.database import SessionLocal
from app.models.intro_practice import IntroPracticeSession


def seed_server_expression(
    sid: int,
    *,
    transcript: str,
    expression: dict,
    duration_ms: int = 90_000,
    status: str = "transcribed",
    score_json: str | None = None,
    report_json: str | None = None,
) -> None:
    """
    Write transcript/expression as the server ASR path would.
    Used because client PUT must not accept expression_json (P5.3.4).
    """
    db = SessionLocal()
    try:
        row = db.get(IntroPracticeSession, sid)
        assert row is not None
        row.transcript_text = transcript
        row.expression_json = json.dumps(expression, ensure_ascii=False)
        row.duration_ms = duration_ms
        row.status = status
        if score_json is not None:
            row.score_json = score_json
        if report_json is not None:
            row.report_json = report_json
        db.commit()
    finally:
        db.close()
