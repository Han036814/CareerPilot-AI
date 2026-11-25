# CareerPilot AI 数据库说明

## 基本信息

| 项 | 值 |
| --- | --- |
| 数据库名 | `careerpilot_ai` |
| 引擎 | InnoDB |
| 字符集 | utf8mb4 / utf8mb4_unicode_ci |
| 管理工具 | Navicat / phpStudy MySQL |

## Phase 2 升级

已有库执行（不删 Phase 1 数据）：

```bash
mysql -uroot -p < upgrade_phase2.sql
```

新增表：`resumes`、`resume_versions`。原始文件目录：`backend/uploads/resumes/`（已加入 .gitignore）。

## Phase 1 表

### users

用户账号表。密码仅存 `password_hash`（bcrypt），不存明文。

| 字段 | 说明 |
| --- | --- |
| id | 主键 |
| email | 登录邮箱，唯一 |
| password_hash | bcrypt 哈希 |
| nickname | 昵称 |
| avatar_url | 头像 URL |
| role | `user` / `admin` |
| is_active | 是否启用 |
| created_at / updated_at | 时间戳 |

### user_profiles

用户扩展资料与求职意向，一对一关联 `users`。

| 字段 | 说明 |
| --- | --- |
| user_id | 外键 → users.id |
| real_name / phone / gender / city | 基础资料 |
| education / years_of_experience | 教育与经验 |
| target_position / target_city / expected_salary | 求职意向 |
| bio | 自我介绍 |

## 初始化方式

```bash
# 方式一：SQL 脚本（Navicat 或命令行）
mysql -uroot -p < init.sql

# 方式二：启动后端时 SQLAlchemy 自动 create_all
```

## Phase 5 升级

已有库执行（不删 Phase 1–4 数据）：

1. Navicat → `careerpilot_ai` → 执行 `upgrade_phase5.sql`
2. 确认表：`user_skills`（含 `active_unique_key` 生成列）、`skill_history`、`skill_gap_analyses`、`skill_dependencies`、`learning_paths`、`learning_tasks`、`learning_task_dependencies`、`learning_records`、`learning_resources`

```bash
mysql -uroot -p < upgrade_phase5.sql
```

## Phase 4 升级

已有库执行（不删 Phase 1/2/3 数据）：

1. 打开 Navicat → 选择 `careerpilot_ai`
2. 查询 → 新建查询 → 打开并执行 `upgrade_phase4.sql`
3. 确认新增表：`job_applications`、`application_status_history`、`mock_interviews`、`mock_interview_questions`、`advisor_conversations`、`advisor_messages`

也可命令行：

```bash
mysql -uroot -p < upgrade_phase4.sql
```

脚本使用 `CREATE TABLE IF NOT EXISTS`，可重复执行。后端启动时 `create_all` 也会幂等补齐缺失表。

## 连接示例（backend/.env）

```
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=root
MYSQL_DATABASE=careerpilot_ai
```
