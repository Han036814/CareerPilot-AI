"""End-to-end smoke against live backend http://127.0.0.1:8001"""

from __future__ import annotations

import sys
import uuid

import httpx

BASE = "http://127.0.0.1:8001/api/v1"


def main() -> int:
    email = f"e2e_{uuid.uuid4().hex[:10]}@example.com"
    c = httpx.Client(timeout=60.0)
    fails: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        mark = "OK" if ok else "FAIL"
        print(f"[{mark}] {name} {detail}")
        if not ok:
            fails.append(name)

    # health
    r = c.get("http://127.0.0.1:8001/health")
    check("health", r.status_code == 200)

    # auth
    r = c.post(f"{BASE}/auth/register", json={"email": email, "password": "Career123", "nickname": "E2E"})
    check("register", r.status_code == 200, r.text[:120])
    token = r.json()["data"]["access_token"]
    h = {"Authorization": f"Bearer {token}"}

    # profile
    check("profile", c.get(f"{BASE}/auth/me", headers=h).status_code == 200)

    # resume
    r = c.post(
        f"{BASE}/resumes",
        headers=h,
        json={
            "title": "E2E简历",
            "content": {
                "basic": {"name": "测", "email": email, "phone": "13800000000", "city": "上海", "target_position": "后端"},
                "education": [{"school": "某大学", "degree": "本科", "major": "CS", "start_date": "2018", "end_date": "2022", "description": ""}],
                "work_experience": [{"company": "A", "title": "Dev", "start_date": "2022", "end_date": "至今", "description": "Python FastAPI 提升接口性能 30%"}],
                "projects": [{"name": "P", "role": "Dev", "start_date": "2023", "end_date": "2024", "description": "Vue MySQL"}],
                "skills": [{"name": "Python", "level": ""}, {"name": "FastAPI", "level": ""}, {"name": "MySQL", "level": ""}],
                "certificates": [],
                "self_evaluation": "热爱后端",
                "extraction_notes": [],
            },
        },
    )
    check("resume_create", r.status_code == 200, r.text[:160])
    rid = r.json()["data"]["id"]

    r = c.post(f"{BASE}/resumes/{rid}/analyze", headers=h)
    check("resume_analyze", r.status_code == 200 and r.json()["data"].get("provider") == "rule-engine", r.text[:160])

    # job
    r = c.post(
        f"{BASE}/jobs",
        headers=h,
        json={
            "title": "后端工程师",
            "company_name": "E2ECo",
            "required_skills": ["Python", "FastAPI", "MySQL"],
            "nice_to_have_skills": ["Docker"],
        },
    )
    check("job_create", r.status_code == 200, r.text[:160])
    jid = r.json()["data"]["id"]

    # match
    r = c.post(f"{BASE}/matching", headers=h, json={"resume_id": rid, "job_id": jid})
    check("match", r.status_code == 200 and r.json()["data"]["report"]["algorithm_version"] == "rule-match-v1", r.text[:160])
    mid = r.json()["data"]["id"]

    # optimize
    r = c.post(f"{BASE}/resumes/{rid}/optimization", headers=h, json={"job_id": jid, "match_id": mid})
    check("optimize", r.status_code == 200, r.text[:160])

    # application
    r = c.post(
        f"{BASE}/applications",
        headers=h,
        json={
            "job_id": jid,
            "resume_id": rid,
            "company_name": "E2ECo",
            "job_title": "后端工程师",
            "status": "pending",
        },
    )
    check("application", r.status_code == 200, r.text[:160])

    # interview
    r = c.post(
        f"{BASE}/interviews",
        headers=h,
        json={"resume_id": rid, "job_id": jid, "interview_type": "综合面试", "difficulty": "中级", "question_count": 3},
    )
    check("interview_create", r.status_code == 200, r.text[:160])
    iid = r.json()["data"]["id"]
    qid = r.json()["data"]["questions"][0]["id"]
    c.post(f"{BASE}/interviews/{iid}/start", headers=h)
    c.post(f"{BASE}/interviews/{iid}/answers", headers=h, json={"question_id": qid, "answer_text": "我负责后端接口，因为需求变化所以重构，例如用 FastAPI 提升性能 30%"})
    r = c.post(f"{BASE}/interviews/{iid}/submit", headers=h)
    check("interview_submit_eval", r.status_code == 200 and r.json()["data"]["evaluation_status"] == "rule_evaluated", r.text[:200])

    # advisor
    r = c.post(f"{BASE}/advisor/conversations", headers=h, json={"title": "E2E"})
    check("advisor_conv", r.status_code == 200)
    cid = r.json()["data"]["id"]
    r = c.post(f"{BASE}/advisor/conversations/{cid}/messages", headers=h, json={"content": "怎么准备面试和简历？"})
    check("advisor_chat", r.status_code == 200 and r.json()["data"]["role"] == "assistant", r.text[:200])

    # analytics
    check("analytics", c.get(f"{BASE}/analytics/overview", headers=h).status_code == 200)

    # skills + learning
    r = c.post(f"{BASE}/skills/sync-from-resume", headers=h, json={"resume_id": rid})
    check("skills_sync", r.status_code == 200, r.text[:160])
    r = c.post(f"{BASE}/skills/gap-analysis", headers=h, json={"resume_id": rid, "job_id": jid})
    check("skills_gap", r.status_code == 200, r.text[:160])
    r = c.post(f"{BASE}/learning/paths", headers=h, json={"resume_id": rid, "job_id": jid, "name": "E2E路线"})
    check("learning_path", r.status_code == 200, r.text[:200])
    if r.status_code == 200 and r.json()["data"].get("tasks"):
        tid = r.json()["data"]["tasks"][0]["id"]
        c.post(f"{BASE}/learning/tasks/{tid}/start", headers=h)
        r2 = c.post(f"{BASE}/learning/tasks/{tid}/complete", headers=h)
        check("learning_complete", r2.status_code == 200)

    # membership
    r = c.get(f"{BASE}/membership/overview", headers=h)
    check("membership", r.status_code == 200 and r.json()["data"]["plan_code"] == "free", r.text[:160])

    # frontend
    fr = c.get("http://127.0.0.1:5175/")
    check("frontend", fr.status_code == 200)

    print("\n==== SUMMARY ====")
    if fails:
        print("FAILED:", ", ".join(fails))
        return 1
    print("ALL PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
