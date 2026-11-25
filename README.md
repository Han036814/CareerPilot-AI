# CareerPilot AI · AI 智能求职助手平台

前后端分离 Web 应用。UI 参考墨刀高保真原型（本地 `http://localhost:8765`），业务走真实 FastAPI + MySQL。

## 目录结构

```
CareerPilot AI/
├── frontend/     # Vue 3 + Vite + Element Plus（建议用 PyCharm / VS Code 打开）
├── backend/      # FastAPI + SQLAlchemy + JWT（建议用 VS Code 打开）
├── database/     # MySQL 初始化脚本与表说明
└── README.md
```

## 技术栈

- 前端：Vue 3、Vite、TypeScript、Element Plus、Pinia、Vue Router、Axios、ECharts
- 后端：Python 3、FastAPI、SQLAlchemy、Pydantic、PyMySQL、JWT、Passlib/bcrypt、Uvicorn
- 数据库：MySQL（`careerpilot_ai`）

## Phase 1 快速启动

### 1. 数据库

确保 MySQL 已启动（phpStudy 可用），然后：

```bash
mysql -uroot -proot < database/init.sql
```

### 2. 后端（端口 8001）

```bash
cd backend
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

- API 文档：http://127.0.0.1:8001/docs
- 健康检查：http://127.0.0.1:8001/health

### 3. 前端（端口 5175）

```bash
cd frontend
npm install
npm run dev
```

访问：http://127.0.0.1:5175

> 说明：本机 8000 / 5173 / 5174 可能被其他项目占用，因此 CareerPilot 使用 **8001 / 5175**。

## 原型参考

墨刀文档中的浏览器地址：`http://localhost:8765/app.html`

原型源码位置：

`C:\Users\11911\Documents\modao\workspaces\2026-11-23\f1f8faa7-865b-4c53-aa4d-bb071ebe6455\`

## 开发阶段

| Phase | 内容 | 状态 |
| --- | --- | --- |
| 1 | 基础架构、注册登录、JWT、布局 | 已完成 |
| 2 | 简历管理、解析、版本；规则简历分析 | 已完成 |
| 3 | 岗位匹配 rule-match-v1 与规则简历优化 | 已完成 |
| 4 | 投递管理、规则模拟面试评价、规则求职顾问、求职数据 | 已完成 |
| 5 | 技能画像、差距分析、学习路线与成长 | 已完成 |
| 6+ | 真实大模型调用（需 LLM_API_KEY）与支付会员 | 预留 / 未接入支付 |
