"""Seed admin account + admin-console demo data.

Admin login:
  email:    admin@careerpilot.ai
  password: admin123

Run:
  cd backend
  .\\.venv\\Scripts\\python.exe scripts\\seed_admin.py
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.database import Base, SessionLocal, engine
from app.core.security import hash_password
from app.models.admin import (
    AdminSetting,
    AiUsageLog,
    AuditLog,
    Feedback,
    MembershipPlan,
    UserSubscription,
)
from app.models.user import User, UserProfile
from app.repositories.user_repository import UserRepository

# ensure tables
import app.models  # noqa: F401
from app.models import admin as _admin_models  # noqa: F401

Base.metadata.create_all(bind=engine)

ADMIN_EMAIL = "admin@careerpilot.ai"
ADMIN_PASSWORD = "admin123"


def now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_admin(db) -> User:
    repo = UserRepository(db)
    user = repo.get_by_email(ADMIN_EMAIL)
    if not user:
        user = repo.create_user(
            email=ADMIN_EMAIL,
            password_hash=hash_password(ADMIN_PASSWORD),
            nickname="admin",
            role="admin",
        )
    else:
        user.password_hash = hash_password(ADMIN_PASSWORD)
        user.nickname = "admin"
        user.role = "admin"
        user.is_active = True
        repo.save(user)
    return repo.get_by_id(user.id)  # type: ignore[return-value]


def seed_plans(db) -> None:
    db.query(MembershipPlan).delete(synchronize_session=False)
    specs = [
        ("free", "免费版", 0, 0, "¥0", "永久免费", 60, 3, ["简历管理与规则解析", "岗位匹配与投递看板", "每月 60 次 AI 额度", "技能与学习路线"], "启用", 1),
        ("pro", "VIP 专业版", 39, 358, "¥39 / 月", "月付 · 年付 ¥358", 1200, 20, ["1200 次 AI 额度", "模拟面试与报告", "简历优化草稿", "优先匹配报告", "20 份简历上限"], "启用", 2),
    ]
    for code, name, pm, py, pl, period, quota, rl, feats, status, sort in specs:
        db.add(
            MembershipPlan(
                code=code,
                name=name,
                price_month=pm,
                price_year=py,
                price_label=pl,
                period_label=period,
                quota=quota,
                resume_limit=rl,
                features_json=json.dumps(feats, ensure_ascii=False),
                status=status,
                sort_order=sort,
            )
        )
    db.commit()


def seed_demo_users(db) -> list[User]:
    repo = UserRepository(db)
    demo_users = [
        ("张宇航", "zhang.yuhang@qq.com", "pro", "正常", True),
        ("李若曦", "lirx@example.com", "pro", "正常", True),
        ("王泽宇", "wangzy@example.com", "free", "正常", True),
        ("陈思远", "chensy@example.com", "pro", "正常", True),
        ("刘一诺", "liuyn@example.com", "free", "正常", False),
        ("赵梓涵", "zhaozh@example.com", "pro", "正常", True),
        ("孙浩然", "sunhr@example.com", "free", "正常", True),
        ("周沐", "zhoumu@example.com", "pro", "正常", True),
        ("吴雨桐", "wuyt@example.com", "free", "已过期", True),
        ("郑凯", "zhengkai@example.com", "pro", "正常", True),
        ("何嘉", "hejia@example.com", "free", "正常", True),
        ("马晓东", "maxd@example.com", "pro", "正常", True),
    ]
    users: list[User] = []
    for nick, email, plan, sub_status, active in demo_users:
        u = repo.get_by_email(email)
        if not u:
            u = repo.create_user(
                email=email,
                password_hash=hash_password("careerpilot"),
                nickname=nick,
                role="user",
            )
        else:
            u.nickname = nick
            u.is_active = active
            if u.profile is None:
                u.profile = UserProfile(user_id=u.id)
            repo.save(u)
        u = repo.get_by_id(u.id)
        assert u is not None
        u.is_active = active
        repo.save(u)

        sub = db.query(UserSubscription).filter(UserSubscription.user_id == u.id).first()
        if not sub:
            sub = UserSubscription(user_id=u.id)
            db.add(sub)
        sub.plan_code = plan
        sub.status = sub_status
        sub.started_at = now() - timedelta(days=60)
        sub.expires_at = now() + timedelta(days=30) if sub_status == "正常" else now() - timedelta(days=5)
        db.commit()
        users.append(u)
    return users


def seed_ai_usage(db, users: list[User]) -> None:
    db.query(AiUsageLog).delete(synchronize_session=False)
    samples = [
        ("简历优化", "career-llm-pro", 12480, 4820, "0.42", "成功"),
        ("模拟面试", "career-interview", 21340, 9260, "0.88", "成功"),
        ("简历分析", "career-llm-pro", 9400, 3610, "0.33", "成功"),
        ("岗位匹配", "career-llm-pro", 8960, 3120, "0.31", "成功"),
        ("AI 顾问", "career-chat", 6120, 1840, "0.21", "成功"),
        ("简历优化", "career-llm-pro", 13120, 5120, "0.00", "超时"),
        ("模拟面试", "career-interview", 19880, 8740, "0.84", "成功"),
        ("简历分析", "career-llm-pro", 8760, 2980, "0.30", "成功"),
        ("AI 顾问", "career-chat", 4210, 1260, "0.00", "失败"),
        ("岗位匹配", "career-llm-pro", 7620, 2740, "0.26", "成功"),
        ("简历优化", "career-llm-pro", 10820, 4280, "0.38", "成功"),
        ("模拟面试", "career-interview", 16420, 7410, "0.71", "成功"),
        ("embedding", "career-embed", 2200, 220, "0.05", "成功"),
        ("简历分析", "career-llm-pro", 9100, 3400, "0.32", "成功"),
        ("AI 顾问", "career-chat", 5500, 1500, "0.18", "成功"),
    ]
    for i, (feat, model, tokens, ms, cost, status) in enumerate(samples):
        u = users[i % len(users)]
        db.add(
            AiUsageLog(
                user_id=u.id,
                user_label=u.nickname,
                feature=feat,
                model=model,
                tokens=tokens,
                latency_ms=ms,
                cost=Decimal(cost),
                status=status,
                request_id=f"AI-{88231 - i}",
                created_at=now() - timedelta(hours=i * 3),
            )
        )
    db.commit()


def seed_logs(db) -> None:
    db.query(AuditLog).delete(synchronize_session=False)
    login = [
        ("张宇航", "密码登录成功", "116.228.***.42", "Chrome / macOS", "成功"),
        ("李若曦", "微信扫码登录", "101.86.***.19", "Safari / iOS", "成功"),
        ("未知", "密码错误（第 3 次）", "45.132.***.87", "Chrome / Windows", "失败"),
        ("周沐", "验证码登录", "58.246.***.11", "Edge / Windows", "成功"),
        ("刘一诺", "账号已被禁用，登录被拒绝", "117.136.***.63", "Chrome / Android", "拦截"),
        ("陈思远", "密码登录成功", "180.168.***.24", "Chrome / macOS", "成功"),
    ]
    for i, (actor, action, ip, device, status) in enumerate(login):
        db.add(
            AuditLog(
                category="login",
                actor=actor,
                action=action,
                ip=ip,
                device=device,
                status=status,
                created_at=now() - timedelta(hours=i * 2),
            )
        )
    ops = [
        ("张宇航", "保存简历版本 v6", "AI 应用开发工程师 · 主投版", "成功"),
        ("管理员 admin", "修改会员套餐价格", "VIP 专业版 · 月付 ¥39", "成功"),
        ("李若曦", "发起模拟面试", "AI 产品经理 · 行为面", "成功"),
        ("郑凯", "AI 简历优化超时", "后端开发 · 通用版", "异常"),
        ("管理员 admin", "禁用用户账号", "刘一诺", "成功"),
        ("周沐", "导出简历 PDF", "产品经理 · 定制版", "成功"),
    ]
    for i, (actor, action, target, status) in enumerate(ops):
        db.add(
            AuditLog(
                category="operation",
                actor=actor,
                action=action,
                target=target,
                status=status,
                created_at=now() - timedelta(hours=i * 2 + 1),
            )
        )
    errs = [
        ("模型上游 504 超时", "career-llm-pro · 简历优化", "未处理"),
        ("任务超时（>30s）自动中止", "AI-88226", "已处理"),
        ("向量检索服务连接失败", "retrieval-svc", "已处理"),
        ("支付回调重复通知", "order CP20261122001", "已处理"),
        ("定时任务执行失败（重试成功）", "daily-stats-job", "已处理"),
    ]
    for i, (action, target, status) in enumerate(errs):
        db.add(
            AuditLog(
                category="error",
                actor="系统",
                action=action,
                target=target,
                status=status,
                created_at=now() - timedelta(hours=i * 5),
            )
        )
    db.commit()


def seed_feedback(db, users: list[User]) -> None:
    db.query(Feedback).delete(synchronize_session=False)
    items = [
        ("功能建议", "希望岗位匹配可以支持一次对比 3 个岗位，投递决策会更快。", 5, "待处理"),
        ("体验问题", "模拟面试报告里的参考答案希望能折叠，太长了不好定位。", 4, "处理中"),
        ("Bug 反馈", "上传 Word 简历后，教育经历的时间格式识别成了今天。", 3, "待处理"),
        ("付费咨询", "年度套餐能否开具发票？需要公司抬头的增值税专用发票。", 5, "已处理"),
        ("功能建议", "建议求职看板支持自定义状态，比如「等 HR 回复」。", 5, "已处理"),
        ("Bug 反馈", "移动端打开简历预览时，长段落会溢出卡片边界。", 3, "已处理"),
    ]
    for i, (ftype, content, rating, status) in enumerate(items):
        u = users[i % len(users)]
        fb = Feedback(
            user_id=u.id,
            user_label=u.nickname,
            feedback_type=ftype,
            content=content,
            rating=rating,
            status=status,
            created_at=now() - timedelta(days=i),
        )
        if status == "已处理":
            fb.reply = "感谢反馈，我们已记录并排期处理。"
            fb.handled_by = "admin"
            fb.handled_at = now() - timedelta(hours=6)
        db.add(fb)
    db.commit()


def seed_settings(db) -> None:
    row = db.query(AdminSetting).filter(AdminSetting.key == "ai_limits").first()
    payload = {
        "free_rpm": 20,
        "pro_rpm": 60,
        "max_rpm": 120,
        "free_concurrency": 1,
        "pro_concurrency": 3,
        "max_concurrency": 5,
    }
    if not row:
        db.add(AdminSetting(key="ai_limits", value_json=json.dumps(payload)))
    else:
        row.value_json = json.dumps(payload)
    db.commit()


def main() -> int:
    db = SessionLocal()
    try:
        admin = ensure_admin(db)
        seed_plans(db)
        users = seed_demo_users(db)
        seed_ai_usage(db, users)
        seed_logs(db)
        seed_feedback(db, users)
        seed_settings(db)
        print(f"OK admin_id={admin.id}")
        print("==== ADMIN LOGIN ====")
        print(f"email:    {ADMIN_EMAIL}")
        print(f"password: {ADMIN_PASSWORD}")
        print("open:     http://127.0.0.1:5175/login?portal=admin")
        return 0
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        print("SEED ADMIN FAILED:", repr(exc))
        raise
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
