"""P3 intro-practice: behavior-events save / isolation / replace / clear."""

from __future__ import annotations

import json
import uuid

from fastapi.testclient import TestClient


API = "/api/v1"


def _register(client: TestClient, suffix: str = "") -> dict:
    email = f"intro_beh_{uuid.uuid4().hex[:10]}{suffix}@example.com"
    phone = f"1{uuid.uuid4().int % 10**10:010d}"
    resp = client.post(
        f"{API}/auth/register",
        json={
            "email": email,
            "password": "Career123",
            "nickname": f"自介行为{suffix}",
            "phone": phone,
        },
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _create_session(client: TestClient, h: dict) -> int:
    resp = client.post(f"{API}/intro-practices", headers=h, json={})
    assert resp.status_code == 200, resp.text
    return int(resp.json()["data"]["id"])


def _sample_payload(events=None):
    return {
        "version": 1,
        "replace": True,
        "coverage": {
            "frames_total": 100,
            "valid_face_frames": 80,
            "coverage_ratio": 0.8,
            "gaze": {"available": False, "reason": "no_reliable_iris_gaze"},
        },
        "events": events
        or [
            {
                "type": "looking_down",
                "start_ms": 12000,
                "end_ms": 16500,
                "duration_ms": 4500,
                "count": 1,
                "severity": "medium",
                "signals": {"pitch_mean": -18.2, "pitch_max": -22.0, "yaw_range": 3.1, "valid_frames": 40},
                "evidence_level": "observed",
                "suggestion": "抬头面向镜头",
            }
        ],
    }


def test_behavior_events_unauthenticated(client: TestClient):
    resp = client.put(f"{API}/intro-practices/1/behavior-events", json=_sample_payload())
    assert resp.status_code in (401, 403)


def test_behavior_events_cross_user_denied(client: TestClient):
    ha = _register(client, "a")
    hb = _register(client, "b")
    sid = _create_session(client, ha)
    resp = client.put(
        f"{API}/intro-practices/{sid}/behavior-events",
        headers=hb,
        json=_sample_payload(),
    )
    assert resp.status_code == 404


def test_behavior_events_save_and_read(client: TestClient):
    h = _register(client, "ok")
    sid = _create_session(client, h)
    resp = client.put(
        f"{API}/intro-practices/{sid}/behavior-events",
        headers=h,
        json=_sample_payload(),
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["behavior"] is not None
    assert data["behavior"]["coverage"]["valid_face_frames"] == 80
    assert data["behavior"]["events"][0]["type"] == "looking_down"
    assert data["behavior"]["events"][0]["start_ms"] == 12000
    assert data["behavior"]["coverage"]["gaze"]["available"] is False

    got = client.get(f"{API}/intro-practices/{sid}", headers=h)
    assert got.status_code == 200
    body = got.json()["data"]
    assert body["behavior"]["events"][0]["duration_ms"] == 4500
    raw = json.loads(body["behavior_events_json"])
    assert raw["events"][0]["evidence_level"] == "observed"


def test_behavior_events_replace_no_duplicates(client: TestClient):
    h = _register(client, "dup")
    sid = _create_session(client, h)
    payload = _sample_payload(
        events=[
            {
                "type": "looking_down",
                "start_ms": 1000,
                "end_ms": 3000,
                "duration_ms": 2000,
                "count": 1,
                "severity": "low",
                "signals": {},
                "evidence_level": "observed",
            },
            {
                "type": "looking_down",
                "start_ms": 1000,
                "end_ms": 3000,
                "duration_ms": 2000,
                "count": 1,
                "severity": "low",
                "signals": {},
                "evidence_level": "observed",
            },
        ]
    )
    first = client.put(f"{API}/intro-practices/{sid}/behavior-events", headers=h, json=payload)
    assert first.status_code == 200
    assert len(first.json()["data"]["behavior"]["events"]) == 1

    second = client.put(
        f"{API}/intro-practices/{sid}/behavior-events",
        headers=h,
        json=_sample_payload(
            events=[
                {
                    "type": "lateral_scan",
                    "start_ms": 5000,
                    "end_ms": 8000,
                    "duration_ms": 3000,
                    "count": 4,
                    "severity": "medium",
                    "signals": {"turn_count": 4},
                    "evidence_level": "observed",
                }
            ]
        ),
    )
    assert second.status_code == 200
    events = second.json()["data"]["behavior"]["events"]
    assert len(events) == 1
    assert events[0]["type"] == "lateral_scan"


def test_behavior_events_reject_bad_type(client: TestClient):
    h = _register(client, "bad")
    sid = _create_session(client, h)
    payload = _sample_payload(
        events=[
            {
                "type": "fake_emotion",
                "start_ms": 0,
                "end_ms": 1000,
                "duration_ms": 1000,
                "count": 1,
                "severity": "low",
                "signals": {},
                "evidence_level": "observed",
            }
        ]
    )
    resp = client.put(f"{API}/intro-practices/{sid}/behavior-events", headers=h, json=payload)
    assert resp.status_code == 400


def test_behavior_events_clear_on_rerecord_api(client: TestClient):
    h = _register(client, "clr")
    sid = _create_session(client, h)
    assert (
        client.put(
            f"{API}/intro-practices/{sid}/behavior-events",
            headers=h,
            json=_sample_payload(),
        ).status_code
        == 200
    )
    cleared = client.delete(f"{API}/intro-practices/{sid}/behavior-events", headers=h)
    assert cleared.status_code == 200
    assert cleared.json()["data"]["behavior"] is None
    assert cleared.json()["data"]["behavior_events_json"] in (None, "")


def test_behavior_events_clear_cross_user_denied(client: TestClient):
    ha = _register(client, "ca")
    hb = _register(client, "cb")
    sid = _create_session(client, ha)
    client.put(f"{API}/intro-practices/{sid}/behavior-events", headers=ha, json=_sample_payload())
    resp = client.delete(f"{API}/intro-practices/{sid}/behavior-events", headers=hb)
    assert resp.status_code == 404
    still = client.get(f"{API}/intro-practices/{sid}", headers=ha)
    assert still.json()["data"]["behavior"] is not None

def test_behavior_accepts_gesture_and_natural_head_events(client: TestClient):
    h = _register(client, "gest")
    sid = _create_session(client, h)
    payload = {
        "version": 1,
        "replace": True,
        "coverage": {
            "frames_total": 120,
            "valid_face_frames": 100,
            "coverage_ratio": 0.83,
            "gaze": {"available": False, "reason": "no_reliable_iris_gaze"},
            "hands": {
                "available": True,
                "in_frame": True,
                "visible_ratio": 0.35,
                "gesture_change_count": 4,
            },
            "head_motion": {
                "available": True,
                "pitch_std": 4.2,
                "yaw_std": 6.1,
                "natural": True,
            },
        },
        "events": [
            {
                "type": "appropriate_gesture",
                "start_ms": 0,
                "end_ms": 30000,
                "duration_ms": 30000,
                "count": 4,
                "severity": "low",
                "signals": {"gesture_change_count": 4, "hand_visible_ratio": 0.35},
                "evidence_level": "observed",
                "suggestion": "手势适中",
            },
            {
                "type": "natural_head_motion",
                "start_ms": 0,
                "end_ms": 30000,
                "duration_ms": 30000,
                "count": 1,
                "severity": "low",
                "signals": {"pitch_std": 4.2, "yaw_std": 6.1, "valid_frames": 100},
                "evidence_level": "observed",
                "suggestion": "头部自然",
            },
        ],
    }
    resp = client.put(f"{API}/intro-practices/{sid}/behavior-events", headers=h, json=payload)
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    types = {e["type"] for e in data["behavior"]["events"]}
    assert "appropriate_gesture" in types
    assert "natural_head_motion" in types
    assert data["behavior"]["coverage"]["hands"]["in_frame"] is True
    assert data["behavior"]["coverage"]["head_motion"]["natural"] is True
