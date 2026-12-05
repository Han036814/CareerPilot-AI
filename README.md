# CareerPilot AI

AI 驱动的求职全流程平台：从简历分析、岗位匹配，到 AI 模拟面试（摄像头行为检测 + 语音表达分析）、技能成长规划，再到求职顾问对话，一站式陪跑求职全程。

- **前端**：Vue 3.5 · TypeScript · Vite · Pinia · Element Plus
- **后端**：FastAPI · SQLAlchemy 2 · MySQL · JWT
- **AI**：通义千问 qwen-plus（DashScope OpenAI 兼容模式）· Paraformer 实时语音识别 · 规则引擎兜底
- **行为检测**：MediaPipe（低头/晃头/手势/面部 Blendshapes，全程浏览器本地计算）

## 功能总览

### 认证与安全
- QQ 邮箱 / 手机号双通道登录，各支持「密码 + 验证码」两种方式
- 邮箱验证码走 QQ 邮箱 SMTP 真实发送；手机验证码走阿里云短信认证（号码认证服务）真实下发
- 忘记密码按登录方式对应重置（邮箱验证码 / 手机验证码）
- 管理端：内部账号 + 邀请码注册，管理员独立登录
- 防薅体系：QQ 邮箱注册后绑定手机号；AI 调用统一记账（`ai_usage_logs`）；按自然月额度锁定，免费版每月 60 次，超额 403 并引导升级；管理员豁免

### 简历中心
- 简历上传与解析、版本管理
- AI 简历分析：评分、逐项诊断、改进建议
- AI 简历优化：携带问题焦点定向优化，闭环回写

### 岗位与匹配
- 岗位库（内置真实公司 AI 岗位数据）
- AI 岗位匹配：匹配度报告、技能差距分析、岗位建议
- 投递看板：投递进度与数据统计

### AI 模拟面试（全模态）
- 按岗位/类型 AI 出题，逐题作答
- **行为检测**：摄像头 + MediaPipe 实时计算低头率、晃头次数、手势占比、手势变化，规则扣分（封顶 15 分）
- **面部特征**：微笑 / 眉部 / 嘴部活动强度（Blendshapes 本地采集，隐私友好）
- **语音表达**：录音作答 + Paraformer ASR 转写，语速 / 停顿 / 口头禅分析，规则扣分（封顶 10 分）
- 评价体系：LLM 基准分 + 行为扣分 + 表达扣分，报告页含行为明细、面部特征、表达诊断、分题评分

### 自我介绍训练
- 专项录制练习：录音 + 摄像头行为检测
- AI 打分与综合报告、历史分数对比

### 技能与学习
- 技能档案：与简历同步、手动维护
- AI 技能差距分析
- AI 学习路线生成：任务拆解、进度打卡、重规划

### AI 求职顾问
- 多轮对话顾问，会话管理，LLM 回答 + 规则兜底

### 会员与额度
- 免费版 / VIP 专业版套餐，演示开通（无真实扣费）
- 当月 AI 额度展示与超额拦截

### 管理后台
- 用户、套餐、订阅、AI 用量与成本、审计日志管理

## 快速开始

### 环境要求

- Python 3.11+，Node.js 18+，MySQL 8.0+

### 后端（端口 8001）

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt

# 创建数据库 careerpilot_ai（utf8mb4）
# 复制 .env.example 为 .env，填写必填项（见下）

uvicorn app.main:app --host 0.0.0.0 --port 8001
```

数据库升级脚本在 `database/`（`upgrade_*.sql`），按文件名顺序执行。

### 前端（端口 5175）

```bash
cd frontend
npm install
npm run dev
```

### 必填环境变量（backend/.env）

| 变量 | 说明 |
| --- | --- |
| `MYSQL_*` | 数据库连接（host/port/user/password/database） |
| `JWT_SECRET_KEY` | 登录令牌签名密钥（请改成随机长串） |
| `LLM_API_KEY` | 阿里云百炼 API Key（qwen-plus），未配置时 AI 功能走规则兜底 |
| `DASHSCOPE_ASR_API_KEY` | 语音识别 Key（可与 LLM 共用） |
| `SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_AUTH_CODE` | QQ 邮箱验证码发送（未配置时验证码仅开发日志输出） |
| `ALIYUN_SMS_*` | 阿里云短信认证配置（真实手机验证码，未配置时走开发降级） |

> 敏感配置一律只写在 `backend/.env`（已被 .gitignore 忽略），不要提交到仓库。

## 测试

```bash
cd backend
.venv\Scripts\python.exe -m pytest -q
```

覆盖：登录注册、验证码、额度拦截、简历、面试评分、行为/表达分析、自我介绍训练等。

## 项目结构

```
backend/
  app/
    ai/            # LLM 调用与规则引擎（分析/评价/顾问/报告）
    api/v1/        # 路由（auth/resumes/optimizations/matching/
                   #      interviews/intro_practices/skills/learning/
                   #      advisor/membership/admin/...）
    core/          # 配置、数据库、依赖（get_current_user / require_ai_quota）
    models/        # SQLAlchemy 模型
    repositories/  # 数据访问
    schemas/       # Pydantic 模型
    services/      # 业务逻辑与 AI 用量记账
  tests/           # pytest
  scripts/         # 种子数据脚本
database/          # SQL 升级脚本
frontend/
  src/
    api/           # Axios 接口封装
    composables/   # useBehaviorMonitor / useAvRecorder / useTts 等
    components/    # BehaviorDashboard 等
    views/         # 页面（auth/analysis/optimize/match/interview/
                   #      intro-practice/skills/learning/advisor/...）
    layouts/       # 主布局（导航 + keep-alive + 任务红点）
    stores/        # Pinia（auth/taskBadge/...）
```

## 声明

- 行为与面部特征数据全程在浏览器本地采集计算，仅上传特征指标，不上传图像，不构成心理或情绪诊断。
- 岗位数据为演示用途的模拟岗位，不涉及任何招聘平台数据抓取。
- 本项目为学习演示项目，套餐开通不产生真实扣费。
