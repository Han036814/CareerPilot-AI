"""Seed demo account + rich fake data so every module has content to click through.

Login:
  email:    zhang.yuhang@qq.com
  password: careerpilot

Run:
  cd backend
  .\\.venv\\Scripts\\python.exe scripts\\seed_demo.py
"""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.advisor import AdvisorConversation, AdvisorMessage
from app.models.application import ApplicationStatusHistory, JobApplication
from app.models.interview import MockInterview, MockInterviewQuestion
from app.models.job import JobMatchRecord, JobPosition, ResumeOptimizationRecord
from app.models.learning import (
    LearningPath,
    LearningRecord,
    LearningResource,
    LearningTask,
    LearningTaskDependency,
)
from app.models.resume import Resume, ResumeVersion
from app.models.skill import SkillGapAnalysis, UserSkill
from app.models.user import UserProfile
from app.repositories.user_repository import UserRepository
from app.schemas.resume import ResumeStructuredContent
from app.schemas.skill import GapAnalysisResult, PrioritizedSkill
from app.services.job_service import to_job_out
from app.services.matching_engine import job_to_snapshot, resume_to_snapshot, run_match

DEMO_EMAIL = "zhang.yuhang@qq.com"
DEMO_PASSWORD = "careerpilot"
DEMO_NICK = "张先生"


def now() -> datetime:
    return datetime.now(timezone.utc)


def resume_content() -> dict:
    return {
        "basic": {
            "name": "张宇航",
            "phone": "13800138000",
            "email": DEMO_EMAIL,
            "city": "上海",
            "target_position": "AI 应用开发工程师",
        },
        "education": [
            {
                "school": "华东理工大学",
                "degree": "本科",
                "major": "计算机科学与技术",
                "start_date": "2016-09",
                "end_date": "2020-06",
                "description": "主修数据结构、操作系统、数据库",
            }
        ],
        "work_experience": [
            {
                "company": "星澜智能",
                "title": "后端 / AI 应用工程师",
                "start_date": "2021-07",
                "end_date": "至今",
                "description": "负责 FastAPI 服务与 Agent 编排，接口 P95 从 480ms 降到 160ms；日调用量 120 万。",
            },
            {
                "company": "北辰数据",
                "title": "全栈开发",
                "start_date": "2020-07",
                "end_date": "2021-06",
                "description": "Vue3 + MySQL 搭建内部运营后台，支撑 8 个业务线日报。",
            },
        ],
        "projects": [
            {
                "name": "CareerPilot AI 求职助手",
                "role": "核心开发",
                "start_date": "2024-01",
                "end_date": "2024-11",
                "description": "简历解析、岗位匹配、模拟面试全链路；Python / FastAPI / Vue3 / LangChain。",
            },
            {
                "name": "客服知识库 Agent",
                "role": "后端负责人",
                "start_date": "2023-03",
                "end_date": "2023-12",
                "description": "工具调用失败重试与 trace 归因；准确率提升 18%。",
            },
        ],
        "skills": [
            {"name": "Python", "level": "精通"},
            {"name": "FastAPI", "level": "熟练"},
            {"name": "Vue3", "level": "熟练"},
            {"name": "MySQL", "level": "熟练"},
            {"name": "LangChain", "level": "熟悉"},
            {"name": "AI Agent", "level": "熟悉"},
            {"name": "Docker", "level": "熟悉"},
            {"name": "Redis", "level": "熟悉"},
        ],
        "certificates": [{"name": "软件设计师", "issuer": "软考", "date": "2022"}],
        "self_evaluation": "5 年后端与 AI 应用经验，擅长把模型能力做成稳定可观测的业务系统。",
        "extraction_notes": ["demo seed"],
    }


def ensure_user(db):
    repo = UserRepository(db)
    user = repo.get_by_email(DEMO_EMAIL)
    if not user:
        user = repo.create_user(
            email=DEMO_EMAIL,
            password_hash=hash_password(DEMO_PASSWORD),
            nickname=DEMO_NICK,
        )
    else:
        user.password_hash = hash_password(DEMO_PASSWORD)
        user.nickname = DEMO_NICK
        user.is_active = True
        if user.profile is None:
            user.profile = UserProfile(user_id=user.id)
    assert user.profile is not None
    user.profile.real_name = "张宇航"
    user.profile.city = "上海"
    user.profile.target_city = "上海"
    user.profile.target_position = "AI 应用开发工程师"
    user.profile.years_of_experience = 5
    user.profile.expected_salary = "35k-45k"
    user.profile.education = "本科"
    user.profile.bio = "演示账号，全站功能种子数据。"
    repo.save(user)
    return repo.get_by_id(user.id)


def wipe(db, uid: int) -> None:
    # child → parent
    db.query(AdvisorMessage).filter(AdvisorMessage.user_id == uid).delete(synchronize_session=False)
    db.query(AdvisorConversation).filter(AdvisorConversation.user_id == uid).delete(synchronize_session=False)
    db.query(LearningRecord).filter(LearningRecord.user_id == uid).delete(synchronize_session=False)
    db.query(LearningResource).filter(LearningResource.user_id == uid).delete(synchronize_session=False)
    path_ids = [p.id for p in db.query(LearningPath.id).filter(LearningPath.user_id == uid).all()]
    if path_ids:
        db.query(LearningTaskDependency).filter(LearningTaskDependency.path_id.in_(path_ids)).delete(
            synchronize_session=False
        )
    db.query(LearningTask).filter(LearningTask.user_id == uid).delete(synchronize_session=False)
    db.query(LearningPath).filter(LearningPath.user_id == uid).delete(synchronize_session=False)
    db.query(SkillGapAnalysis).filter(SkillGapAnalysis.user_id == uid).delete(synchronize_session=False)
    db.query(UserSkill).filter(UserSkill.user_id == uid).delete(synchronize_session=False)
    db.query(MockInterviewQuestion).filter(MockInterviewQuestion.user_id == uid).delete(synchronize_session=False)
    db.query(MockInterview).filter(MockInterview.user_id == uid).delete(synchronize_session=False)
    db.query(ApplicationStatusHistory).filter(ApplicationStatusHistory.user_id == uid).delete(synchronize_session=False)
    db.query(JobApplication).filter(JobApplication.user_id == uid).delete(synchronize_session=False)
    db.query(ResumeOptimizationRecord).filter(ResumeOptimizationRecord.user_id == uid).delete(synchronize_session=False)
    db.query(JobMatchRecord).filter(JobMatchRecord.user_id == uid).delete(synchronize_session=False)
    db.query(JobPosition).filter(JobPosition.user_id == uid).delete(synchronize_session=False)
    db.query(ResumeVersion).filter(ResumeVersion.user_id == uid).delete(synchronize_session=False)
    db.query(Resume).filter(Resume.user_id == uid).delete(synchronize_session=False)
    db.commit()


def seed(db, user) -> None:
    uid = user.id
    wipe(db, uid)
    content = resume_content()
    content_json = json.dumps(content, ensure_ascii=False)
    raw = "张宇航 AI 应用开发工程师 Python FastAPI Vue3 MySQL LangChain"

    resumes = []
    for i, title in enumerate(["AI应用开发-主投版", "全栈方向简历", "后端专项简历", "分析中示例"], start=1):
        r = Resume(
            user_id=uid,
            title=title,
            source="manual",
            parse_status="parsed" if i < 4 else "parsing",
            raw_text=raw,
            structured_json=content_json,
            current_version=max(1, i),
            is_deleted=0,
        )
        db.add(r)
        db.flush()
        db.add(
            ResumeVersion(
                resume_id=r.id,
                user_id=uid,
                version_number=r.current_version,
                title=title,
                structured_json=content_json,
                raw_text=raw,
                change_note="演示种子版本",
            )
        )
        resumes.append(r)

    jobs_spec = [
        ("AI 应用开发工程师", "星澜智能", "上海", "30-45K", ["Python", "FastAPI", "LangChain", "AI Agent"], True, 92),
        ("后端开发工程师", "北辰数据", "上海", "25-40K", ["Python", "MySQL", "Redis", "Docker"], True, 85),
        ("全栈工程师", "云图科技", "杭州", "28-42K", ["Vue3", "Python", "MySQL"], False, 78),
        ("Agent 平台工程师", "拾光科技", "北京", "35-50K", ["AI Agent", "LangChain", "Python"], True, 88),
        ("Java 后端", "恒远金融科技", "上海", "30-48K", ["Java", "Spring", "MySQL"], False, 55),
        ("前端工程师", "星野教育", "远程", "20-35K", ["Vue3", "TypeScript"], False, 62),
        ("数据平台工程师", "澜图信息", "深圳", "28-45K", ["Python", "MySQL", "Spark"], False, 70),
        ("LLM 应用工程师", "明川网络", "上海", "32-48K", ["Python", "LLM", "FastAPI"], True, 90),
    ]
    jobs = []
    for title, company, city, salary, skills, fav, score in jobs_spec:
        j = JobPosition(
            user_id=uid,
            title=title,
            company_name=company,
            location=city,
            salary_text=salary,
            salary_negotiable=False,
            job_type="全职",
            description=f"{company}招聘{title}。",
            responsibilities="需求分析、系统设计、编码上线与稳定性保障。",
            requirements="扎实工程能力，有线上问题排查经验。",
            required_skills_json=json.dumps(skills, ensure_ascii=False),
            nice_to_have_skills_json=json.dumps(["Kubernetes", "CI/CD"], ensure_ascii=False),
            source="demo",
            status="active",
            is_favorite=bool(fav),
            is_deleted=0,
        )
        db.add(j)
        db.flush()
        jobs.append((j, score, skills))

    main = resumes[0]
    structured = ResumeStructuredContent.model_validate(content)
    match_rows: list[JobMatchRecord] = []
    for j, _score, _skills in jobs[:5]:
        job_out = to_job_out(j)
        report = run_match(structured, job_out)
        row = JobMatchRecord(
            user_id=uid,
            resume_id=main.id,
            job_id=j.id,
            total_score=report.total_score,
            match_level=report.match_level,
            dimension_scores_json=json.dumps(
                [d.model_dump() for d in report.dimensions], ensure_ascii=False
            ),
            matched_skills_json=json.dumps(report.matched_skills, ensure_ascii=False),
            missing_skills_json=json.dumps(report.missing_skills, ensure_ascii=False),
            report_json=report.model_dump_json(),
            algorithm_version=report.algorithm_version,
            weights_json=json.dumps(report.weights, ensure_ascii=False),
            resume_snapshot_json=json.dumps(
                resume_to_snapshot(structured, main.title, main.id), ensure_ascii=False
            ),
            job_snapshot_json=json.dumps(job_to_snapshot(job_out), ensure_ascii=False),
            is_deleted=0,
        )
        db.add(row)
        db.flush()
        match_rows.append(row)

    opt_content = dict(content)
    opt_content["self_evaluation"] = (
        content["self_evaluation"] + " 熟悉将大模型能力产品化，并落地可观测的 Agent 链路。"
    )
    db.add(
        ResumeOptimizationRecord(
            user_id=uid,
            resume_id=main.id,
            job_id=jobs[0][0].id,
            match_id=match_rows[0].id if match_rows else None,
            status="draft",
            original_content_json=content_json,
            suggestions_json=json.dumps(
                [
                    {
                        "section": "self_evaluation",
                        "title": "自我评价",
                        "original": content["self_evaluation"],
                        "suggestion": "更突出与目标岗位相关的 Agent 与性能成果。",
                        "candidate": opt_content["self_evaluation"],
                        "rules_applied": ["demo"],
                        "warnings": [],
                    }
                ],
                ensure_ascii=False,
            ),
            optimized_content_json=json.dumps(opt_content, ensure_ascii=False),
            method="demo-optimize",
            is_deleted=0,
        )
    )

    statuses = ["pending", "applied", "interviewing", "offered", "rejected", "applied", "interviewing", "pending"]
    for idx, st in enumerate(statuses):
        j = jobs[idx % len(jobs)][0]
        a = JobApplication(
            user_id=uid,
            job_id=j.id,
            resume_id=main.id,
            company_name=j.company_name,
            job_title=j.title,
            location=j.location,
            salary_text=j.salary_text,
            channel="Boss直聘" if idx % 2 == 0 else "官网",
            apply_date=date.today() - timedelta(days=idx * 2),
            status=st,
            notes="演示投递",
            is_deleted=0,
        )
        db.add(a)
        db.flush()
        db.add(
            ApplicationStatusHistory(
                application_id=a.id,
                user_id=uid,
                from_status=None,
                to_status=st,
                note="种子数据",
            )
        )

    for i, (title, score) in enumerate(
        [("星澜智能 · 综合面试", 84), ("北辰数据 · 技术面试", 76), ("拾光科技 · 项目面试", 88)],
        start=1,
    ):
        j = jobs[i - 1][0]
        iv = MockInterview(
            user_id=uid,
            resume_id=main.id,
            job_id=j.id,
            title=title,
            interview_type="综合面试" if i == 1 else ("技术面试" if i == 2 else "项目经验面试"),
            difficulty="中级",
            question_count=3,
            status="submitted",
            evaluation_status="rule_evaluated",
            evaluation_json=json.dumps(
                {
                    "overall_score": score,
                    "level": "良好" if score >= 80 else "一般",
                    "summary": f"演示评价综合分 {score}",
                    "suggestions": ["补充量化结果", "用 STAR 结构化回答"],
                    "provider": "demo",
                    "model": "demo-interview",
                    "source": "demo",
                    "evaluation_status": "rule_evaluated",
                    "items": [],
                },
                ensure_ascii=False,
            ),
            resume_snapshot_json=json.dumps({"title": main.title}, ensure_ascii=False),
            job_snapshot_json=json.dumps({"title": j.title, "company_name": j.company_name}, ensure_ascii=False),
            question_source="demo",
            started_at=now() - timedelta(days=i),
            submitted_at=now() - timedelta(days=i),
            is_deleted=0,
        )
        db.add(iv)
        db.flush()
        for qn in range(1, 4):
            db.add(
                MockInterviewQuestion(
                    interview_id=iv.id,
                    user_id=uid,
                    sort_order=qn,
                    question_type="综合",
                    difficulty="中级",
                    question_source="demo",
                    content=f"请结合项目说明你如何处理问题 #{qn}？",
                    basis="演示题目",
                    answer_text=f"我负责相关模块，采用可观测与重试策略，结果是指标改善。示例回答 {qn}。",
                    answered_at=now() - timedelta(days=i),
                )
            )

    for name, cat in [
        ("Python", "language"),
        ("FastAPI", "framework"),
        ("Vue3", "frontend"),
        ("MySQL", "database"),
        ("LangChain", "ai"),
        ("AI Agent", "ai"),
        ("Docker", "devops"),
        ("Redis", "database"),
        ("Kubernetes", "devops"),
        ("Java", "language"),
    ]:
        db.add(
            UserSkill(
                user_id=uid,
                skill_name=name,
                skill_canonical=name.lower().replace(" ", "_"),
                category=cat,
                status="evidenced" if name != "Kubernetes" else "learning",
                source="demo",
                resume_id=main.id,
                note=f"演示技能 {name}",
                is_deleted=0,
            )
        )

    first_match = match_rows[0] if match_rows else None
    gap_result = GapAnalysisResult(
        evidenced=[
            PrioritizedSkill(
                skill="Python",
                canonical="python",
                category_bucket="A",
                status="evidenced",
                priority="low",
                priority_reason="简历已体现",
                why_learn="",
                matched=True,
                sources=["skills"],
            ),
            PrioritizedSkill(
                skill="FastAPI",
                canonical="fastapi",
                category_bucket="A",
                status="evidenced",
                priority="low",
                priority_reason="简历已体现",
                why_learn="",
                matched=True,
                sources=["skills"],
            ),
        ],
        to_improve=[
            PrioritizedSkill(
                skill="Kubernetes",
                canonical="kubernetes",
                category_bucket="B",
                status="learning",
                priority="high",
                priority_reason="岗位高频要求且简历缺失",
                why_learn="目标岗位 JD 明确要求容器编排能力",
                source_jobs=[jobs[0][0].title],
                matched=False,
            )
        ],
        insufficient=[],
        user_confirmed=[],
        learning_suggestions=[
            "【高优先级】建议优先学习或补充证明「Kubernetes」",
            "完成一次滚动发布演练并写入简历项目描述",
        ],
        phase3_skill_gap=json.loads(first_match.report_json)["skill_gap"] if first_match else {},
        match_id=first_match.id if first_match else None,
        match_total_score=first_match.total_score if first_match else None,
        match_algorithm_version=first_match.algorithm_version if first_match else None,
    )
    gap = SkillGapAnalysis(
        user_id=uid,
        resume_id=main.id,
        job_id=jobs[0][0].id,
        match_id=first_match.id if first_match else None,
        result_json=gap_result.model_dump_json(),
        algorithm_note="demo-gap",
        is_deleted=0,
    )
    db.add(gap)
    db.flush()

    path = LearningPath(
        user_id=uid,
        name="AI 应用工程师冲刺路线",
        job_id=jobs[0][0].id,
        resume_id=main.id,
        gap_analysis_id=gap.id,
        start_date=date.today() - timedelta(days=7),
        end_date=date.today() + timedelta(days=21),
        daily_minutes=90,
        intensity="medium",
        total_tasks=6,
        completed_tasks=2,
        progress_percent=Decimal("33.00"),
        status="in_progress",
        plan_source="demo",
        disclaimer="演示学习路线",
        snapshot_json=json.dumps({"demo": True}, ensure_ascii=False),
        is_deleted=0,
    )
    db.add(path)
    db.flush()

    task_defs = [
        ("Kubernetes 滚动发布", "Kubernetes", "completed", 1),
        ("服务容器化与灰度", "Docker", "completed", 2),
        ("Agent 工具失败重试", "AI Agent", "in_progress", 3),
        ("Trace 归因练习", "LangChain", "pending", 4),
        ("简历规模数据补齐", "Python", "pending", 5),
        ("模拟面试复盘", "面试", "pending", 6),
    ]
    first_task = None
    for title, skill, st, order in task_defs:
        t = LearningTask(
            path_id=path.id,
            user_id=uid,
            title=title,
            skill_name=skill,
            skill_canonical=skill.lower().replace(" ", "_"),
            description=f"演示任务：{title}",
            learning_goal=f"掌握 {skill}",
            sort_order=order,
            priority="high" if order <= 3 else "medium",
            estimated_minutes=120,
            actual_minutes=90 if st == "completed" else 0,
            completion_criteria="完成笔记并勾选",
            status=st,
            is_deleted=0,
            started_at=now() - timedelta(days=3) if st != "pending" else None,
            completed_at=now() - timedelta(days=1) if st == "completed" else None,
        )
        db.add(t)
        db.flush()
        if first_task is None:
            first_task = t
        if st == "completed":
            db.add(
                LearningRecord(
                    task_id=t.id,
                    path_id=path.id,
                    user_id=uid,
                    study_date=date.today() - timedelta(days=1),
                    duration_minutes=90,
                    notes="演示学习记录",
                    outcome="完成",
                    self_rating=4,
                )
            )

    db.add(
        LearningResource(
            user_id=uid,
            task_id=first_task.id if first_task else None,
            name="K8s 官方文档 · Deployments",
            resource_type="doc",
            category="工程",
            url="https://kubernetes.io/docs/",
            description="演示资源",
            source="demo",
            is_favorite=1,
            is_deleted=0,
        )
    )

    conv = AdvisorConversation(user_id=uid, title="本周求职策略", is_deleted=0)
    db.add(conv)
    db.flush()
    db.add(
        AdvisorMessage(
            conversation_id=conv.id,
            user_id=uid,
            role="user",
            content="根据我现在的简历，最应该先改哪一段？",
            status="sent",
        )
    )
    db.add(
        AdvisorMessage(
            conversation_id=conv.id,
            user_id=uid,
            role="assistant",
            content=(
                "建议优先改「工作经历」：补齐 P95、调用量等硬指标，并在项目里写清你负责的 Agent 工具链路。"
                "\n\n—\n演示顾问回复（种子数据）"
            ),
            status="sent",
            model_name="demo-advisor",
            token_usage=0,
        )
    )

    db.commit()
    print(f"OK user_id={uid} resumes={len(resumes)} jobs={len(jobs)}")


def main() -> int:
    db = SessionLocal()
    try:
        user = ensure_user(db)
        assert user is not None
        seed(db, user)
        print("\n==== DEMO LOGIN ====")
        print(f"email:    {DEMO_EMAIL}")
        print(f"password: {DEMO_PASSWORD}")
        print("open:     http://127.0.0.1:5175/login")
        return 0
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        print("SEED FAILED:", repr(exc))
        raise
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
