"""Phase 3 acceptance tests: jobs, matching engine, skill gaps, optimization, history."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.matching_config import ALGORITHM_VERSION, MATCH_WEIGHTS
from app.schemas.job import JobOut
from app.schemas.resume import (
    EducationItem,
    ProjectItem,
    ResumeBasicInfo,
    ResumeStructuredContent,
    SkillItem,
    WorkItem,
)
from app.services.matching_engine import (
    canonicalize_skill,
    run_match,
    score_education,
    score_keywords,
    score_projects,
    score_skills,
    score_work_experience,
)
from datetime import datetime, timezone


API = "/api/v1"


def _register(client: TestClient, suffix: str = "") -> tuple[str, dict]:
    email = f"p3_{uuid.uuid4().hex[:10]}{suffix}@example.com"
    password = "Career123"
    resp = client.post(
        f"{API}/auth/register",
        json={"email": email, "password": password, "nickname": f"P3用户{suffix}"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["data"]["access_token"]
    return token, {"Authorization": f"Bearer {token}"}


def _job_payload(**overrides):
    base = {
        "title": "后端开发工程师",
        "company_name": "星澜科技",
        "industry": "互联网",
        "location": "上海",
        "salary_min": 20,
        "salary_max": 35,
        "salary_negotiable": False,
        "salary_text": "20-35K",
        "education_requirement": "本科",
        "years_min": 2,
        "years_max": 5,
        "years_text": "2-5年",
        "job_type": "全职",
        "description": "负责后端服务开发",
        "responsibilities": "设计与实现 API",
        "requirements": "熟悉 Python FastAPI MySQL Redis",
        "required_skills": ["Python", "FastAPI", "MySQL", "Redis"],
        "nice_to_have_skills": ["Docker", "Kubernetes"],
        "source": "手动录入",
        "raw_jd_text": "后端开发工程师\n公司：星澜科技\n地点：上海\n要求本科，2-5年经验\n技能：Python FastAPI MySQL Redis，优先 Docker",
        "status": "active",
    }
    base.update(overrides)
    return base


def _sample_resume_content(**overrides) -> ResumeStructuredContent:
    content = ResumeStructuredContent(
        basic=ResumeBasicInfo(name="测试", email="t@example.com", target_position="后端"),
        education=[
            EducationItem(
                school="某大学",
                degree="本科",
                major="计算机",
                start_date="2018.09",
                end_date="2022.06",
            )
        ],
        work_experience=[
            WorkItem(
                company="星澜",
                title="后端工程师",
                start_date="2022.07",
                end_date="至今",
                description="使用 Python 与 FastAPI 开发服务，MySQL 存储",
            )
        ],
        projects=[
            ProjectItem(
                name="CareerPilot",
                role="开发",
                start_date="2023.01",
                end_date="2023.12",
                description="FastAPI + Vue + MySQL 简历平台",
            )
        ],
        skills=[
            SkillItem(name="Python", level="精通"),
            SkillItem(name="FastAPI", level="熟练"),
            SkillItem(name="MySQL", level="熟练"),
        ],
        self_evaluation="注重工程质量",
    )
    data = content.model_dump()
    data.update(overrides)
    return ResumeStructuredContent.model_validate(data)


def _create_resume(client: TestClient, headers: dict, content: ResumeStructuredContent | None = None) -> int:
    payload: dict = {"title": f"简历-{uuid.uuid4().hex[:6]}"}
    if content:
        payload["content"] = content.model_dump()
    resp = client.post(f"{API}/resumes", headers=headers, json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["id"]


def _create_job(client: TestClient, headers: dict, **overrides) -> dict:
    resp = client.post(f"{API}/jobs", headers=headers, json=_job_payload(**overrides))
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def _fake_job_out(**overrides) -> JobOut:
    now = datetime.now(timezone.utc)
    data = {
        "id": 1,
        "title": "后端开发工程师",
        "company_name": "星澜科技",
        "industry": "互联网",
        "location": "上海",
        "salary_min": 20,
        "salary_max": 35,
        "salary_negotiable": False,
        "salary_text": "20-35K",
        "education_requirement": "本科",
        "years_min": 2,
        "years_max": 5,
        "years_text": "2-5年",
        "job_type": "全职",
        "description": "后端",
        "responsibilities": "API",
        "requirements": "Python FastAPI MySQL Redis",
        "required_skills": ["Python", "FastAPI", "MySQL", "Redis"],
        "nice_to_have_skills": ["Docker"],
        "source": "manual",
        "raw_jd_text": "",
        "status": "active",
        "is_favorite": False,
        "created_at": now,
        "updated_at": now,
    }
    data.update(overrides)
    return JobOut.model_validate(data)


# ---------- Auth ----------


def test_jobs_require_auth(client: TestClient):
    assert client.get(f"{API}/jobs").status_code == 401
    assert client.post(f"{API}/matching", json={"resume_id": 1, "job_id": 1}).status_code == 401


# ---------- Job CRUD ----------


def test_create_and_get_job(client: TestClient):
    _, h = _register(client, "cj")
    job = _create_job(client, h)
    assert job["title"] == "后端开发工程师"
    assert job["required_skills"] == ["Python", "FastAPI", "MySQL", "Redis"]
    got = client.get(f"{API}/jobs/{job['id']}", headers=h)
    assert got.status_code == 200
    assert got.json()["data"]["company_name"] == "星澜科技"


def test_update_job(client: TestClient):
    _, h = _register(client, "uj")
    job = _create_job(client, h)
    resp = client.put(
        f"{API}/jobs/{job['id']}",
        headers=h,
        json={"title": "高级后端", "required_skills": ["Python", "Redis"]},
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["title"] == "高级后端"
    assert resp.json()["data"]["required_skills"] == ["Python", "Redis"]


def test_delete_job(client: TestClient):
    _, h = _register(client, "dj")
    job = _create_job(client, h)
    assert client.delete(f"{API}/jobs/{job['id']}", headers=h).status_code == 200
    assert client.get(f"{API}/jobs/{job['id']}", headers=h).status_code == 404


def test_job_favorite_toggle(client: TestClient):
    _, h = _register(client, "fj")
    job = _create_job(client, h)
    fav = client.post(f"{API}/jobs/{job['id']}/favorite", headers=h)
    assert fav.status_code == 200 and fav.json()["data"]["is_favorite"] is True
    un = client.delete(f"{API}/jobs/{job['id']}/favorite", headers=h)
    assert un.status_code == 200 and un.json()["data"]["is_favorite"] is False


def test_job_search_and_filters(client: TestClient):
    _, h = _register(client, "sj")
    _create_job(client, h, title="Java 开发", company_name="甲公司", location="北京", education_requirement="硕士")
    _create_job(client, h, title="Python 开发", company_name="乙公司", location="上海", education_requirement="本科")
    by_title = client.get(f"{API}/jobs", headers=h, params={"q": "Python"})
    assert by_title.status_code == 200
    assert all("Python" in i["title"] or "Python" in i["company_name"] for i in by_title.json()["data"]["items"])
    by_loc = client.get(f"{API}/jobs", headers=h, params={"location": "北京"})
    assert all("北京" in (i["location"] or "") for i in by_loc.json()["data"]["items"])
    by_edu = client.get(f"{API}/jobs", headers=h, params={"education": "硕士"})
    assert all("硕士" in (i["education_requirement"] or "") for i in by_edu.json()["data"]["items"])


def test_job_pagination(client: TestClient):
    _, h = _register(client, "pj")
    for i in range(5):
        _create_job(client, h, title=f"岗位{i}", company_name=f"公司{i}")
    page1 = client.get(f"{API}/jobs", headers=h, params={"page": 1, "page_size": 2})
    assert page1.status_code == 200
    body = page1.json()["data"]
    assert body["page"] == 1 and body["page_size"] == 2
    assert len(body["items"]) == 2
    assert body["total"] >= 5


def test_job_cross_user_denied(client: TestClient):
    _, h1 = _register(client, "a")
    _, h2 = _register(client, "b")
    job = _create_job(client, h1)
    assert client.get(f"{API}/jobs/{job['id']}", headers=h2).status_code == 404
    assert client.put(f"{API}/jobs/{job['id']}", headers=h2, json={"title": "偷改"}).status_code == 404
    assert client.delete(f"{API}/jobs/{job['id']}", headers=h2).status_code == 404
    assert client.post(f"{API}/jobs/{job['id']}/favorite", headers=h2).status_code == 404


def test_salary_min_gt_max_rejected(client: TestClient):
    _, h = _register(client, "sal")
    resp = client.post(f"{API}/jobs", headers=h, json=_job_payload(salary_min=50, salary_max=20))
    assert resp.status_code == 400


def test_jd_extract_rule_based(client: TestClient):
    _, h = _register(client, "ex")
    text = "Python 后端工程师\n公司：测试公司\n地点：杭州\n要求本科，3年经验\n熟悉 Python FastAPI MySQL，优先 Redis"
    resp = client.post(f"{API}/jobs/extract-jd", headers=h, json={"raw_jd_text": text})
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["method"] == "rule-jd-extract-v1"
    assert "Python" in data["required_skills"] or "python" in [s.lower() for s in data["required_skills"]]


# ---------- Matching engine (unit) ----------


def test_skill_match_and_synonyms():
    content = _sample_resume_content()
    job = _fake_job_out(required_skills=["Python", "FastAPI", "MySQL", "Redis"], nice_to_have_skills=["Docker"])
    dim, gap = score_skills(content, job.required_skills, job.nice_to_have_skills)
    assert "Python" in [e.skill for e in gap.possessed]
    assert "Redis" in [e.skill for e in gap.missing_required]
    assert gap.coverage_rate == pytest.approx(75.0)
    assert canonicalize_skill("Vue.js") == "vue"
    assert canonicalize_skill("py") == "python"


def test_education_match_ok_and_insufficient():
    content = _sample_resume_content()
    ok = score_education(content, "本科")
    assert ok.score == 100.0 and ok.status == "ok"
    empty = _sample_resume_content(education=[])
    insuff = score_education(empty, "硕士")
    assert insuff.score == 0.0 and insuff.status == "insufficient_info"
    no_req = score_education(content, None)
    assert no_req.score == 50.0 and no_req.status == "insufficient_info"


def test_work_experience_match():
    content = _sample_resume_content()
    dim = score_work_experience(content, 2, 5, "2-5年")
    assert dim.score == 100.0
    no_dates = _sample_resume_content(
        work_experience=[WorkItem(company="A", title="Dev", start_date="", end_date="", description="x")]
    )
    insuff = score_work_experience(no_dates, 3, None, "3年")
    assert insuff.status == "insufficient_info" and insuff.score == 0.0


def test_project_and_keyword_match():
    content = _sample_resume_content()
    job = _fake_job_out()
    proj = score_projects(content, job.required_skills, job.requirements)
    assert proj.score > 0
    kw = score_keywords(content, job)
    assert kw.score > 0
    empty = _sample_resume_content(projects=[])
    assert score_projects(empty, job.required_skills, job.requirements).status == "insufficient_info"


def test_total_score_weights_deterministic():
    content = _sample_resume_content()
    job = _fake_job_out()
    r1 = run_match(content, job)
    r2 = run_match(content, job)
    assert r1.total_score == r2.total_score
    assert r1.algorithm_version == ALGORITHM_VERSION
    assert r1.weights == MATCH_WEIGHTS
    expected = round(sum(d.weighted_score for d in r1.dimensions), 2)
    assert r1.total_score == expected
    assert abs(sum(MATCH_WEIGHTS.values()) - 1.0) < 1e-9
    assert "规则匹配" in r1.disclaimer
    assert "大模型" in r1.disclaimer


def test_missing_fields_not_assumed_ok():
    bare = ResumeStructuredContent()
    job = _fake_job_out()
    report = run_match(bare, job)
    edu = next(d for d in report.dimensions if d.key == "education")
    work = next(d for d in report.dimensions if d.key == "work_experience")
    assert edu.status == "insufficient_info"
    assert work.status == "insufficient_info"
    assert "Redis" in report.missing_skills or any("Redis" in s for s in report.missing_skills)


# ---------- Matching API ----------


def test_create_match_and_report(client: TestClient):
    _, h = _register(client, "m1")
    resume_id = _create_resume(client, h, _sample_resume_content())
    job = _create_job(client, h)
    resp = client.post(f"{API}/matching", headers=h, json={"resume_id": resume_id, "job_id": job["id"]})
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["total_score"] == data["report"]["total_score"]
    assert data["algorithm_version"] == ALGORITHM_VERSION
    assert len(data["report"]["dimensions"]) == 5
    assert data["report"]["matched_skills"]
    detail = client.get(f"{API}/matching/{data['id']}", headers=h)
    assert detail.status_code == 200
    assert detail.json()["data"]["job_snapshot"] is not None


def test_skill_gaps_endpoint(client: TestClient):
    _, h = _register(client, "gap")
    resume_id = _create_resume(client, h, _sample_resume_content())
    job = _create_job(client, h)
    match = client.post(f"{API}/matching", headers=h, json={"resume_id": resume_id, "job_id": job["id"]}).json()["data"]
    gaps = client.get(f"{API}/matching/{match['id']}/skill-gaps", headers=h)
    assert gaps.status_code == 200
    body = gaps.json()["data"]
    assert body["required_total"] == 4
    assert body["evidenced_count"] + body["missing_count"] == body["required_total"]
    assert body["coverage_rate"] == pytest.approx(body["evidenced_count"] / body["required_total"] * 100, rel=1e-3)
    assert body["needs_manual_confirm"]


def test_match_history_list_and_delete(client: TestClient):
    _, h = _register(client, "hist")
    resume_id = _create_resume(client, h, _sample_resume_content())
    job = _create_job(client, h)
    m = client.post(f"{API}/matching", headers=h, json={"resume_id": resume_id, "job_id": job["id"]}).json()["data"]
    listed = client.get(f"{API}/matching", headers=h, params={"page": 1, "page_size": 10})
    assert listed.status_code == 200
    assert listed.json()["data"]["total"] >= 1
    assert any(i["id"] == m["id"] for i in listed.json()["data"]["items"])
    assert client.delete(f"{API}/matching/{m['id']}", headers=h).status_code == 200
    assert client.get(f"{API}/matching/{m['id']}", headers=h).status_code == 404


def test_match_history_snapshot_immune_to_job_edit(client: TestClient):
    _, h = _register(client, "snap")
    resume_id = _create_resume(client, h, _sample_resume_content())
    job = _create_job(client, h, required_skills=["Python", "FastAPI", "MySQL", "Redis"])
    match = client.post(f"{API}/matching", headers=h, json={"resume_id": resume_id, "job_id": job["id"]}).json()["data"]
    old_score = match["total_score"]
    old_missing = match["report"]["missing_skills"]
    client.put(
        f"{API}/jobs/{job['id']}",
        headers=h,
        json={"required_skills": ["Python"], "title": "已大幅修改的岗位"},
    )
    detail = client.get(f"{API}/matching/{match['id']}", headers=h).json()["data"]
    assert detail["total_score"] == old_score
    assert detail["report"]["missing_skills"] == old_missing
    assert detail["job_snapshot"]["required_skills"] == ["Python", "FastAPI", "MySQL", "Redis"]


def test_match_cross_user_denied(client: TestClient):
    _, h1 = _register(client, "mown")
    _, h2 = _register(client, "mother")
    resume_id = _create_resume(client, h1, _sample_resume_content())
    job = _create_job(client, h1)
    match = client.post(f"{API}/matching", headers=h1, json={"resume_id": resume_id, "job_id": job["id"]}).json()["data"]
    assert client.get(f"{API}/matching/{match['id']}", headers=h2).status_code == 404
    assert client.delete(f"{API}/matching/{match['id']}", headers=h2).status_code == 404
    assert client.get(f"{API}/matching/{match['id']}/skill-gaps", headers=h2).status_code == 404


def test_match_invalid_ids(client: TestClient):
    _, h = _register(client, "inv")
    assert client.post(f"{API}/matching", headers=h, json={"resume_id": 999999, "job_id": 1}).status_code == 404
    resume_id = _create_resume(client, h, _sample_resume_content())
    assert client.post(f"{API}/matching", headers=h, json={"resume_id": resume_id, "job_id": 999999}).status_code == 404


# ---------- Optimization ----------


def test_optimization_no_invented_skills_and_apply_version(client: TestClient):
    _, h = _register(client, "opt")
    content = _sample_resume_content()
    resume_id = _create_resume(client, h, content)
    job = _create_job(client, h)
    before = client.get(f"{API}/resumes/{resume_id}", headers=h).json()["data"]["current_version"]

    created = client.post(
        f"{API}/resumes/{resume_id}/optimization",
        headers=h,
        json={"job_id": job["id"]},
    )
    assert created.status_code == 200, created.text
    opt = created.json()["data"]
    assert "规则化" in opt["disclaimer"] or "暂未接入大模型" in opt["disclaimer"]
    assert opt["method"] == "rule-optimize-v1"
    # suggestions must warn about Redis, not inject it
    skill_names = [s["name"] for s in opt["optimized_content"]["skills"]]
    assert "Redis" not in skill_names
    assert any("Redis" in w for s in opt["suggestions"] for w in s.get("warnings", []))

    # reject inventing Redis
    bad = {
        "optimized_content": {
            **opt["optimized_content"],
            "skills": opt["optimized_content"]["skills"] + [{"name": "Redis", "level": ""}],
        }
    }
    rej = client.put(f"{API}/resumes/{resume_id}/optimizations/{opt['id']}", headers=h, json=bad)
    assert rej.status_code == 400
    assert "未体现" in rej.json()["detail"] or "编造" in rej.json()["detail"]

    applied = client.post(
        f"{API}/resumes/{resume_id}/optimizations/{opt['id']}/apply",
        headers=h,
        json={"change_note": "应用规则优化测试"},
    )
    assert applied.status_code == 200, applied.text
    assert applied.json()["data"]["status"] == "applied"
    after = client.get(f"{API}/resumes/{resume_id}", headers=h).json()["data"]
    assert after["current_version"] == before + 1
    versions = client.get(f"{API}/resumes/{resume_id}/versions", headers=h).json()["data"]
    assert len(versions) >= 2


def test_optimization_discard(client: TestClient):
    _, h = _register(client, "od")
    resume_id = _create_resume(client, h, _sample_resume_content())
    job = _create_job(client, h)
    opt = client.post(
        f"{API}/resumes/{resume_id}/optimization",
        headers=h,
        json={"job_id": job["id"]},
    ).json()["data"]
    discarded = client.post(
        f"{API}/resumes/{resume_id}/optimizations/{opt['id']}/discard",
        headers=h,
    )
    assert discarded.status_code == 200
    assert discarded.json()["data"]["status"] == "discarded"
    # cannot apply discarded
    assert (
        client.post(
            f"{API}/resumes/{resume_id}/optimizations/{opt['id']}/apply",
            headers=h,
            json={},
        ).status_code
        == 400
    )


def test_optimization_cross_user_denied(client: TestClient):
    _, h1 = _register(client, "o1")
    _, h2 = _register(client, "o2")
    resume_id = _create_resume(client, h1, _sample_resume_content())
    job = _create_job(client, h1)
    opt = client.post(
        f"{API}/resumes/{resume_id}/optimization",
        headers=h1,
        json={"job_id": job["id"]},
    ).json()["data"]
    assert client.get(f"{API}/resumes/{resume_id}/optimizations/{opt['id']}", headers=h2).status_code == 404


def test_list_optimizations(client: TestClient):
    _, h = _register(client, "ol")
    resume_id = _create_resume(client, h, _sample_resume_content())
    job = _create_job(client, h)
    client.post(f"{API}/resumes/{resume_id}/optimization", headers=h, json={"job_id": job["id"]})
    listed = client.get(f"{API}/resumes/{resume_id}/optimizations", headers=h)
    assert listed.status_code == 200
    assert len(listed.json()["data"]) >= 1
