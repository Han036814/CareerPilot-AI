# CareerPilot AI — Backend

FastAPI + SQLAlchemy + MySQL + JWT

## 本地运行

```bash
cd backend
python -m venv .venv
# Windows
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# 按需修改 .env 中的 MySQL / JWT 配置

# 初始化数据库（可选，启动时也会 create_all）
mysql -uroot -p < ..\database\init.sql

uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

文档地址：http://127.0.0.1:8001/docs  
前端联调地址：http://127.0.0.1:5175

## Phase 1 API

| 方法 | 路径 | 说明 | 鉴权 |
| --- | --- | --- | --- |
| GET | `/health` | 健康检查 | 否 |
| POST | `/api/v1/auth/register` | 注册 | 否 |
| POST | `/api/v1/auth/login` | 登录 | 否 |
| GET | `/api/v1/auth/me` | 当前用户 | 是 |
| POST | `/api/v1/auth/logout` | 退出（客户端清 Token） | 是 |
| GET | `/api/v1/users/me` | 获取资料 | 是 |
| PUT | `/api/v1/users/me` | 更新资料 | 是 |
| POST | `/api/v1/users/me/password` | 修改密码 | 是 |

## 测试

```bash
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```
