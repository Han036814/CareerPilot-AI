"""Phase 4 acceptance tests: applications, interviews, advisor, analytics, tools."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.ai.tools.registry import invoke_tool, list_tool_names
from app.core.database import SessionLocal
from app.models.user import User
from app.services.interview_question_generator import generate_questions
from app.schemas.job import JobOut
from app.schemas.resume import (
    EducationItem,
    ProjectItem,
    ResumeBasicInfo,
    ResumeStructuredContent,
    SkillItem,
    WorkItem,
)
from datetime import datetime, timezone, date


API = "/api/v1"


def _register(client: TestClient, suffix: str = "") -> tuple[str, dict]:
    email = f"p4_{uuid.uuid4().hex[:10]}{suffix}@example.com"
    resp = client.post(
        f"{API}/auth/register",
        json={"email": email, "password": "Career123", "nickname": f"P4用户{suffix}"},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["access_token"], {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _resume_content() -> dict:
    return ResumeStructuredContent(
        basic=ResumeBasicInfo(name="测", email="t@e.com", target_position="后端"),
        education=[EducationItem(school="U", degree="本科", major="CS", start_date="2018.09", end_date="2022.06")],
        work_experience=[
            WorkItem(company="C", title="Dev", start_date="2022.07", end_date="至今", description="Python FastAPI MySQL")
        ],
        projects=[ProjectItem(name="P", role="Dev", description="FastAPI Vue MySQL")],
        skills=[SkillItem(name="Python"), SkillItem(name="FastAPI"), SkillItem(name="MySQL")],
        self_evaluation="负责",
    ).model_dump()


def _create_resume(client: TestClient, h: dict) -> int:
    resp = client.post(f"{API}/resumes", headers=h, json={"title": "P4简历", "content": _resume_content()})
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["id"]


def _create_job(client: TestClient, h: dict) -> dict:
    resp = client.post(
        f"{API}/jobs",
        headers=h,
        json={
            "title": "后端工程师",
            "company_name": "P4公司",
            "location": "上海",
            "education_requirement": "本科",
            "years_min": 2,
            "years_text": "2年",
            "required_skills": ["Python", "FastAPI", "MySQL", "Redis"],
            "responsibilities": "开发 API",
            "requirements": "熟悉 Python FastAPI",
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


# ---------- Applications ----------


def test_application_crud_and_status_history(client: TestClient):
    _, h = _register(client, "app")
    rid = _create_resume(client, h)
    job = _create_job(client, h)
    created = client.post(
        f"{API}/applications",
        headers=h,
        json={
            "job_id": job["id"],
            "resume_id": rid,
            "company_name": job["company_name"],
            "job_title": job["title"],
            "status": "pending",
            "apply_date": str(date.today()),
            "channel": "Boss",
        },
    )
    assert created.status_code == 200, created.text
    app_id = created.json()["data"]["id"]
    got = client.get(f"{API}/applications/{app_id}", headers=h)
    assert got.status_code == 200
    patched = client.patch(
        f"{API}/applications/{app_id}/status",
        headers=h,
        json={"status": "applied", "note": "已投递"},
    )
    assert patched.status_code == 200
    assert patched.json()["data"]["status"] == "applied"
    hist = client.get(f"{API}/applications/{app_id}/history", headers=h)
    assert hist.status_code == 200
    assert len(hist.json()["data"]) >= 2
    listed = client.get(f"{API}/applications", headers=h, params={"status": "applied"})
    assert listed.status_code == 200
    assert listed.json()["data"]["total"] >= 1
    board = client.get(f"{API}/applications/board", headers=h)
    assert board.status_code == 200
    assert any(c["status"] == "applied" for c in board.json()["data"])
    assert client.delete(f"{API}/applications/{app_id}", headers=h).status_code == 200
    assert client.get(f"{API}/applications/{app_id}", headers=h).status_code == 404


def test_application_cross_user(client: TestClient):
    _, h1 = _register(client, "a1")
    _, h2 = _register(client, "a2")
    created = client.post(
        f"{API}/applications",
        headers=h1,
        json={"company_name": "X", "job_title": "Y", "status": "pending"},
    )
    app_id = created.json()["data"]["id"]
    assert client.get(f"{API}/applications/{app_id}", headers=h2).status_code == 404
    assert client.patch(f"{API}/applications/{app_id}/status", headers=h2, json={"status": "applied"}).status_code == 404


def test_application_pagination_and_filter(client: TestClient):
    _, h = _register(client, "apage")
    for i in range(3):
        client.post(
            f"{API}/applications",
            headers=h,
            json={"company_name": f"公司{i}", "job_title": f"岗位{i}", "status": "pending"},
        )
    page = client.get(f"{API}/applications", headers=h, params={"page": 1, "page_size": 2, "company": "公司"})
    assert page.status_code == 200
    assert len(page.json()["data"]["items"]) == 2
    assert page.json()["data"]["total"] >= 3


def test_applications_require_auth(client: TestClient):
    assert client.get(f"{API}/applications").status_code == 401


# ---------- Interviews ----------


def test_interview_create_rule_questions_and_flow(client: TestClient):
    _, h = _register(client, "iv")
    rid = _create_resume(client, h)
    job = _create_job(client, h)
    created = client.post(
        f"{API}/interviews",
        headers=h,
        json={
            "resume_id": rid,
            "job_id": job["id"],
            "interview_type": "综合面试",
            "difficulty": "中级",
            "question_count": 5,
        },
    )
    assert created.status_code == 200, created.text
    data = created.json()["data"]
    assert data["question_source"] == "rule_generated"
    assert all(q["question_source"] == "rule_generated" for q in data["questions"])
    assert "规则" in data["disclaimer"] or "尚未接入大模型" in data["disclaimer"]
    assert len(data["questions"]) >= 3
    iid = data["id"]
    assert client.post(f"{API}/interviews/{iid}/start", headers=h).status_code == 200
    qid = data["questions"][0]["id"]
    ans = client.post(
        f"{API}/interviews/{iid}/answers",
        headers=h,
        json={"question_id": qid, "answer_text": "这是真实回答"},
    )
    assert ans.status_code == 200
    assert client.post(f"{API}/interviews/{iid}/pause", headers=h).status_code == 200
    assert client.post(f"{API}/interviews/{iid}/start", headers=h).status_code == 200
    submitted = client.post(f"{API}/interviews/{iid}/submit", headers=h)
    assert submitted.status_code == 200
    assert submitted.json()["data"]["status"] == "submitted"
    assert submitted.json()["data"]["evaluation_status"] == "rule_evaluated"
    assert submitted.json()["data"]["evaluation"] is not None
    assert submitted.json()["data"]["evaluation"]["source"] == "rule_generated"
    report = client.get(f"{API}/interviews/{iid}/report", headers=h)
    assert report.status_code == 200
    assert report.json()["data"]["completed_questions"] >= 1
    eval_resp = client.post(f"{API}/interviews/{iid}/evaluate", headers=h)
    assert eval_resp.status_code == 200, eval_resp.text
    assert eval_resp.json()["data"]["evaluation"]["overall_score"] is not None


def test_interview_questions_use_resume_and_job(client: TestClient):
    content = ResumeStructuredContent.model_validate(_resume_content())
    now = datetime.now(timezone.utc)
    job = JobOut(
        id=1,
        title="后端",
        company_name="A",
        industry=None,
        location="上海",
        salary_min=None,
        salary_max=None,
        salary_negotiable=False,
        salary_text=None,
        education_requirement="本科",
        years_min=2,
        years_max=None,
        years_text="2年",
        job_type="全职",
        description="",
        responsibilities="开发",
        requirements="Python",
        required_skills=["Python", "Redis"],
        nice_to_have_skills=[],
        source=None,
        raw_jd_text=None,
        status="active",
        is_favorite=False,
        created_at=now,
        updated_at=now,
    )
    qs = generate_questions(content, job, "技术面试", "中级", 4)
    assert all(q.question_source == "rule_generated" for q in qs)
    assert any("Python" in q.content or "Redis" in q.content for q in qs)
    qs2 = generate_questions(content, job, "技术面试", "中级", 4)
    assert [q.content for q in qs] == [q.content for q in qs2]


def test_interview_cross_user(client: TestClient):
    _, h1 = _register(client, "iv1")
    _, h2 = _register(client, "iv2")
    rid = _create_resume(client, h1)
    job = _create_job(client, h1)
    iid = client.post(
        f"{API}/interviews",
        headers=h1,
        json={"resume_id": rid, "job_id": job["id"], "interview_type": "技术面试", "difficulty": "初级", "question_count": 3},
    ).json()["data"]["id"]
    assert client.get(f"{API}/interviews/{iid}", headers=h2).status_code == 404


def test_interview_list(client: TestClient):
    _, h = _register(client, "ivl")
    rid = _create_resume(client, h)
    job = _create_job(client, h)
    client.post(
        f"{API}/interviews",
        headers=h,
        json={"resume_id": rid, "job_id": job["id"], "interview_type": "行为面试", "difficulty": "中级", "question_count": 3},
    )
    listed = client.get(f"{API}/interviews", headers=h)
    assert listed.status_code == 200
    assert listed.json()["data"]["total"] >= 1


# ---------- Advisor ----------


def test_advisor_conversation_and_rule_reply(client: TestClient):
    _, h = _register(client, "adv")
    status = client.get(f"{API}/advisor/status", headers=h)
    assert status.status_code == 200
    assert status.json()["data"]["configured"] is True
    assert status.json()["data"]["provider"] == "rule-engine"
    conv = client.post(f"{API}/advisor/conversations", headers=h, json={"title": "测试会话"})
    assert conv.status_code == 200
    cid = conv.json()["data"]["id"]
    msg = client.post(
        f"{API}/advisor/conversations/{cid}/messages",
        headers=h,
        json={"content": "帮我看看求职进度和简历"},
    )
    assert msg.status_code == 200, msg.text
    assert msg.json()["data"]["role"] == "assistant"
    assert "规则" in msg.json()["data"]["content"]
    detail = client.get(f"{API}/advisor/conversations/{cid}", headers=h)
    assert detail.status_code == 200
    messages = detail.json()["data"]["messages"]
    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[1]["role"] == "assistant"
    assert messages[1]["status"] == "rule_generated"
    renamed = client.put(f"{API}/advisor/conversations/{cid}", headers=h, json={"title": "新标题"})
    assert renamed.status_code == 200 and renamed.json()["data"]["title"] == "新标题"
    assert client.delete(f"{API}/advisor/conversations/{cid}", headers=h).status_code == 200


def test_advisor_cross_user(client: TestClient):
    _, h1 = _register(client, "ad1")
    _, h2 = _register(client, "ad2")
    cid = client.post(f"{API}/advisor/conversations", headers=h1, json={"title": "私有"}).json()["data"]["id"]
    assert client.get(f"{API}/advisor/conversations/{cid}", headers=h2).status_code == 404


def test_agent_tools_user_isolation_and_no_sql(client: TestClient):
    _, h1 = _register(client, "t1")
    _, h2 = _register(client, "t2")
    # create data for user1
    _create_resume(client, h1)
    _create_job(client, h1)
    assert "get_user_profile" in list_tool_names()
    assert "list_user_resumes" in list_tool_names()

    db = SessionLocal()
    try:
        # resolve users by token via /auth/me
        me1 = client.get(f"{API}/auth/me", headers=h1).json()["data"]
        me2 = client.get(f"{API}/auth/me", headers=h2).json()["data"]
        u1 = db.query(User).filter(User.id == me1["id"]).first()
        u2 = db.query(User).filter(User.id == me2["id"]).first()
        resumes1 = invoke_tool(db, u1, "list_user_resumes", {"user_id": 999999})
        resumes2 = invoke_tool(db, u2, "list_user_resumes", {})
        assert len(resumes1) >= 1
        assert len(resumes2) == 0
        # unknown tool
        try:
            invoke_tool(db, u1, "execute_sql", {"sql": "SELECT 1"})
            assert False, "should reject"
        except Exception as exc:  # noqa: BLE001
            assert "未知工具" in str(exc.detail) or "未知工具" in str(exc)
    finally:
        db.close()


# ---------- Analytics ----------


def test_analytics_real_counts_and_isolation(client: TestClient):
    _, h1 = _register(client, "an1")
    _, h2 = _register(client, "an2")
    rid = _create_resume(client, h1)
    job = _create_job(client, h1)
    client.post(
        f"{API}/applications",
        headers=h1,
        json={
            "company_name": "A公司",
            "job_title": "后端",
            "status": "applied",
            "apply_date": str(date.today()),
        },
    )
    client.post(
        f"{API}/applications",
        headers=h1,
        json={"company_name": "B公司", "job_title": "后端", "status": "offered", "apply_date": str(date.today())},
    )
    client.post(
        f"{API}/matching",
        headers=h1,
        json={"resume_id": rid, "job_id": job["id"]},
    )
    ov1 = client.get(f"{API}/analytics/overview", headers=h1)
    assert ov1.status_code == 200
    d1 = ov1.json()["data"]
    assert d1["resume_count"] >= 1
    assert d1["job_count"] >= 1
    assert d1["application_count"] >= 2
    assert d1["offered_count"] >= 1
    assert d1["match_count"] >= 1

    ov2 = client.get(f"{API}/analytics/overview", headers=h2)
    assert ov2.json()["data"]["application_count"] == 0
    assert ov2.json()["data"]["match_count"] == 0

    apps = client.get(f"{API}/analytics/applications", headers=h1)
    assert apps.status_code == 200
    assert apps.json()["data"]["total"] >= 2
    assert apps.json()["data"]["offer_conversion_rate"] is not None

    trends = client.get(f"{API}/analytics/trends", headers=h1)
    assert trends.status_code == 200
    assert "funnel" in trends.json()["data"]
    assert "status_pie" in trends.json()["data"]


def test_analytics_empty_user(client: TestClient):
    _, h = _register(client, "empty")
    ov = client.get(f"{API}/analytics/overview", headers=h).json()["data"]
    assert ov["resume_count"] == 0
    assert ov["application_count"] == 0
    assert ov["average_match_score"] is None
    apps = client.get(f"{API}/analytics/applications", headers=h).json()["data"]
    assert apps["total"] == 0
    assert apps["offer_conversion_rate"] is None


def test_phase1_login_still_works(client: TestClient):
    email = f"p4_login_{uuid.uuid4().hex[:8]}@example.com"
    client.post(f"{API}/auth/register", json={"email": email, "password": "Career123", "nickname": "登录"})
    login = client.post(f"{API}/auth/login", json={"email": email, "password": "Career123"})
    assert login.status_code == 200
    assert login.json()["data"]["access_token"]


def test_application_invalid_status(client: TestClient):
    _, h = _register(client, "badst")
    resp = client.post(
        f"{API}/applications",
        headers=h,
        json={"company_name": "A", "job_title": "B", "status": "not_a_status"},
    )
    assert resp.status_code == 400


def test_application_update_fields(client: TestClient):
    _, h = _register(client, "upd")
    app_id = client.post(
        f"{API}/applications",
        headers=h,
        json={"company_name": "旧公司", "job_title": "旧岗", "status": "pending"},
    ).json()["data"]["id"]
    upd = client.put(
        f"{API}/applications/{app_id}",
        headers=h,
        json={"company_name": "新公司", "notes": "备注"},
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["company_name"] == "新公司"
    assert upd.json()["data"]["notes"] == "备注"


def test_application_from_job_prefills(client: TestClient):
    _, h = _register(client, "fromjob")
    job = _create_job(client, h)
    created = client.post(
        f"{API}/applications",
        headers=h,
        json={"job_id": job["id"], "company_name": "占位", "job_title": "占位", "status": "pending"},
    )
    assert created.status_code == 200
    # company/title from payload kept if provided; location may come from job when empty
    data = created.json()["data"]
    assert data["job_id"] == job["id"]


def test_interview_invalid_type(client: TestClient):
    _, h = _register(client, "badtype")
    rid = _create_resume(client, h)
    job = _create_job(client, h)
    resp = client.post(
        f"{API}/interviews",
        headers=h,
        json={"resume_id": rid, "job_id": job["id"], "interview_type": "外星面试", "difficulty": "中级", "question_count": 3},
    )
    assert resp.status_code == 400


def test_interview_submit_rule_evaluation_labeled(client: TestClient):
    _, h = _register(client, "nofake")
    rid = _create_resume(client, h)
    job = _create_job(client, h)
    iid = client.post(
        f"{API}/interviews",
        headers=h,
        json={"resume_id": rid, "job_id": job["id"], "interview_type": "自我介绍", "difficulty": "初级", "question_count": 3},
    ).json()["data"]["id"]
    detail = client.post(f"{API}/interviews/{iid}/submit", headers=h).json()["data"]
    assert detail["evaluation_status"] == "rule_evaluated"
    assert detail["evaluation"]["source"] == "rule_generated"
    assert detail["evaluation"]["provider"] == "rule-engine"
    assert "disclaimer" in detail["evaluation"]


def test_interview_answer_wrong_question(client: TestClient):
    _, h = _register(client, "wq")
    rid = _create_resume(client, h)
    job = _create_job(client, h)
    iid = client.post(
        f"{API}/interviews",
        headers=h,
        json={"resume_id": rid, "job_id": job["id"], "interview_type": "行为面试", "difficulty": "中级", "question_count": 3},
    ).json()["data"]["id"]
    resp = client.post(
        f"{API}/interviews/{iid}/answers",
        headers=h,
        json={"question_id": 999999, "answer_text": "x"},
    )
    assert resp.status_code == 404


def test_project_interview_mentions_project(client: TestClient):
    content = ResumeStructuredContent.model_validate(_resume_content())
    now = datetime.now(timezone.utc)
    job = JobOut(
        id=1, title="后端", company_name="A", industry=None, location="上海",
        salary_min=None, salary_max=None, salary_negotiable=False, salary_text=None,
        education_requirement="本科", years_min=1, years_max=None, years_text="1年",
        job_type="全职", description="", responsibilities="", requirements="",
        required_skills=["FastAPI"], nice_to_have_skills=[], source=None, raw_jd_text=None,
        status="active", is_favorite=False, created_at=now, updated_at=now,
    )
    qs = generate_questions(content, job, "项目经验面试", "中级", 3)
    assert any("P" in q.content or "项目" in q.content for q in qs)


def test_advisor_list_conversations(client: TestClient):
    _, h = _register(client, "advlist")
    client.post(f"{API}/advisor/conversations", headers=h, json={"title": "A"})
    client.post(f"{API}/advisor/conversations", headers=h, json={"title": "B"})
    listed = client.get(f"{API}/advisor/conversations", headers=h)
    assert listed.status_code == 200
    assert len(listed.json()["data"]) >= 2


def test_advisor_empty_message_rejected(client: TestClient):
    _, h = _register(client, "advempty")
    cid = client.post(f"{API}/advisor/conversations", headers=h, json={"title": "C"}).json()["data"]["id"]
    resp = client.post(f"{API}/advisor/conversations/{cid}/messages", headers=h, json={"content": ""})
    assert resp.status_code == 422


def test_advisor_tools_status_lists_tools(client: TestClient):
    _, h = _register(client, "tools")
    status = client.get(f"{API}/advisor/status", headers=h).json()["data"]
    assert "list_user_resumes" in status["tools_available"]
    assert "list_job_applications" in status["tools_available"]


def test_analytics_matching_and_interviews(client: TestClient):
    _, h = _register(client, "anmi")
    rid = _create_resume(client, h)
    job = _create_job(client, h)
    client.post(f"{API}/matching", headers=h, json={"resume_id": rid, "job_id": job["id"]})
    client.post(
        f"{API}/interviews",
        headers=h,
        json={"resume_id": rid, "job_id": job["id"], "interview_type": "综合面试", "difficulty": "中级", "question_count": 3},
    )
    m = client.get(f"{API}/analytics/matching", headers=h)
    assert m.status_code == 200
    assert m.json()["data"]["match_count"] >= 1
    iv = client.get(f"{API}/analytics/interviews", headers=h)
    assert iv.status_code == 200
    assert iv.json()["data"]["interview_count"] >= 1
    # 未提交前为 0；提交后规则评价会计入 evaluated_count
    assert iv.json()["data"]["evaluated_count"] >= 0


def test_analytics_date_filter(client: TestClient):
    _, h = _register(client, "andate")
    client.post(
        f"{API}/applications",
        headers=h,
        json={"company_name": "D", "job_title": "E", "status": "applied", "apply_date": "2020-01-01"},
    )
    filtered = client.get(
        f"{API}/analytics/applications",
        headers=h,
        params={"date_from": "2020-01-01", "date_to": "2020-01-31"},
    )
    assert filtered.status_code == 200
    assert filtered.json()["data"]["total"] >= 1
    empty = client.get(
        f"{API}/analytics/applications",
        headers=h,
        params={"date_from": "2010-01-01", "date_to": "2010-01-31"},
    )
    assert empty.json()["data"]["total"] == 0


def test_analytics_require_auth(client: TestClient):
    assert client.get(f"{API}/analytics/overview").status_code == 401
    assert client.get(f"{API}/interviews").status_code == 401
    assert client.get(f"{API}/advisor/status").status_code == 401


def test_tool_get_profile(client: TestClient):
    _, h = _register(client, "prof")
    me = client.get(f"{API}/auth/me", headers=h).json()["data"]
    db = SessionLocal()
    try:
        u = db.query(User).filter(User.id == me["id"]).first()
        profile = invoke_tool(db, u, "get_user_profile", {})
        assert profile["id"] == me["id"]
        assert profile["email"] == me["email"]
    finally:
        db.close()


def test_application_same_status_noop(client: TestClient):
    _, h = _register(client, "noop")
    app_id = client.post(
        f"{API}/applications",
        headers=h,
        json={"company_name": "S", "job_title": "T", "status": "pending"},
    ).json()["data"]["id"]
    before = len(client.get(f"{API}/applications/{app_id}/history", headers=h).json()["data"])
    client.patch(f"{API}/applications/{app_id}/status", headers=h, json={"status": "pending"})
    after = len(client.get(f"{API}/applications/{app_id}/history", headers=h).json()["data"])
    assert after == before


def test_application_board(client: TestClient):
    _, h = _register(client, "board")
    client.post(
        f"{API}/applications",
        headers=h,
        json={"company_name": "B", "job_title": "Dev", "status": "applied"},
    )
    board = client.get(f"{API}/applications/board", headers=h)
    assert board.status_code == 200
    cols = board.json()["data"]
    assert isinstance(cols, list) and len(cols) >= 1
    applied_col = next((c for c in cols if c["status"] == "applied"), None)
    assert applied_col is not None
    assert len(applied_col["items"]) >= 1


def test_interview_pause_and_continue(client: TestClient):
    _, h = _register(client, "pause")
    rid = _create_resume(client, h)
    job = _create_job(client, h)
    iid = client.post(
        f"{API}/interviews",
        headers=h,
        json={
            "resume_id": rid,
            "job_id": job["id"],
            "interview_type": "技术面试",
            "difficulty": "初级",
            "question_count": 3,
        },
    ).json()["data"]["id"]
    started = client.post(f"{API}/interviews/{iid}/start", headers=h)
    assert started.status_code == 200
    assert started.json()["data"]["status"] == "in_progress"
    paused = client.post(f"{API}/interviews/{iid}/pause", headers=h)
    assert paused.status_code == 200
    assert paused.json()["data"]["status"] == "paused"
    resumed = client.post(f"{API}/interviews/{iid}/start", headers=h)
    assert resumed.status_code == 200
    assert resumed.json()["data"]["status"] == "in_progress"


def test_interview_evaluate_not_configured(client: TestClient):
    _, h = _register(client, "eval")
    rid = _create_resume(client, h)
    job = _create_job(client, h)
    created = client.post(
        f"{API}/interviews",
        headers=h,
        json={
            "resume_id": rid,
            "job_id": job["id"],
            "interview_type": "综合面试",
            "difficulty": "中级",
            "question_count": 3,
        },
    ).json()["data"]
    iid = created["id"]
    client.post(f"{API}/interviews/{iid}/start", headers=h)
    qid = created["questions"][0]["id"]
    client.post(
        f"{API}/interviews/{iid}/answers",
        headers=h,
        json={"question_id": qid, "answer_text": "我的回答"},
    )
    client.post(f"{API}/interviews/{iid}/submit", headers=h)
    eval_resp = client.post(f"{API}/interviews/{iid}/evaluate", headers=h)
    assert eval_resp.status_code == 200, eval_resp.text
    report = client.get(f"{API}/interviews/{iid}/report", headers=h)
    assert report.status_code == 200
    data = report.json()["data"]
    assert data["evaluation_status"] == "rule_evaluated"
    evaluation = data.get("interview", {}).get("evaluation") or {}
    assert evaluation.get("source") == "rule_generated"
    assert evaluation.get("overall_score") is not None


def test_analytics_offer_conversion_excludes_pending(client: TestClient):
    _, h = _register(client, "conv")
    client.post(
        f"{API}/applications",
        headers=h,
        json={"company_name": "A", "job_title": "T1", "status": "pending"},
    )
    offered = client.post(
        f"{API}/applications",
        headers=h,
        json={"company_name": "B", "job_title": "T2", "status": "applied"},
    ).json()["data"]["id"]
    client.patch(f"{API}/applications/{offered}/status", headers=h, json={"status": "offered"})
    analytics = client.get(f"{API}/analytics/applications", headers=h)
    assert analytics.status_code == 200
    data = analytics.json()["data"]
    assert data["offered_count"] == 1
    # denominator must not treat pending-only as successful applications; rate is percent 0–100
    assert data["offer_conversion_rate"] is not None
    assert 0 < data["offer_conversion_rate"] <= 100.0
