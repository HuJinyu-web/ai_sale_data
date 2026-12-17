# AiWxChat 部署指南

## 📋 前置条件

- 一台 Linux 服务器（推荐 2 核 4GB 以上）
- 已安装 Docker 和 Docker Compose
- 已安装 Git
- 服务器 80 端口已在安全组中放开

### 安装 Docker（如未安装）

```bash
# CentOS / Alibaba Cloud Linux
curl -fsSL https://get.docker.com | sh
systemctl enable docker && systemctl start docker

# 验证
docker --version
docker compose version
```

---

## 🚀 快速部署

### 1. 克隆项目

```bash
cd /opt
git clone https://gitee.com/leejersey/ai-wx-chat.git
cd ai-wx-chat
```

### 2. 配置环境变量

```bash
cp backend/env.example backend/.env
vi backend/.env
```

编辑 `backend/.env`，填入以下关键配置：

```ini
# 环境标识（区分本地/线上，TOS 路径前缀隔离）
APP_ENV=prod

# AI 模型 API（至少配置一个）
DEEPSEEK_API_KEY=sk-your-key-here
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1

# 火山引擎 TOS 对象存储（素材库功能需要）
TOS_ACCESS_KEY=your_access_key
TOS_SECRET_KEY=your_secret_key
TOS_ENDPOINT=https://tos-cn-beijing.volces.com
TOS_REGION=cn-beijing
TOS_BUCKET=your_bucket_name
```

> ⚠️ `DATABASE_URL` 不需要在 `.env` 中配置，`docker-compose.yml` 已通过 `environment` 覆盖。

### 3. 准备数据源（Amazon mock / 真实 SP-API）

当前默认使用 mock 数据源，无需上传任何文件；业务数据由仓库内的生成器产出：

```bash
# 在服务器上生成并导入（容器内执行）
docker exec -it homeloom-backend uv run python scripts/seed_amazon_mock.py --seed 20261217 --days 90 --threads 300
docker exec -it homeloom-backend uv run python scripts/import_amazon_mock.py --reset
```

接入真实亚马逊接口时，实现 `backend/app/connectors/` 下的 `AmazonConnector` 适配器，
并把 `AMAZON_CONNECTOR` 从 `mock` 切到对应实现即可，导入与流水线无需改动。

### 4. 构建并启动

```bash
cd /opt/homeloom-data-platform
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

首次构建约 2-3 分钟（已配置国内镜像源加速）。

### 5. 跑通流水线

```bash
# 等待后端完全启动（约 10 秒）
sleep 10

# 清洗 + 脱敏 + 切段
docker exec -it homeloom-backend uv run python scripts/run_pipeline.py --stage clean

# 机器标注（无 LLM Key 时用 --no-llm）
docker exec -it homeloom-backend uv run python scripts/run_pipeline.py --stage classify --with-llm

# 评测（分类准确率 / 脱敏召回）
docker exec -it homeloom-backend uv run python scripts/run_pipeline.py --stage eval
```

### 6. 访问

打开浏览器访问：`http://<SERVER_IP>`

---

## 🏗️ 架构说明

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│   Frontend      │     │   Backend        │     │   Database      │
│   Nginx :80     │────▶│   FastAPI :8000   │────▶│  PostgreSQL     │
│   React + Vite  │     │   Python 3.11    │     │  + pgvector     │
└─────────────────┘     └──────────────────┘     └─────────────────┘
                              │
                              ▼
                    ┌──────────────────┐
                    │  微信 SQLite 数据  │
                    │  /data/wechat (ro)│
                    └──────────────────┘
```

| 服务 | 容器名 | 端口 | 镜像 |
|------|--------|------|------|
| 前端 | aiwxchat-frontend | 80 | node:20-alpine + nginx |
| 后端 | aiwxchat-backend | 8000 | python:3.11-slim |
| 数据库 | aiwxchat-db | 5432 | pgvector/pgvector:pg16 |

---

## 📝 常用运维命令

```bash
# 查看容器状态
docker ps -a

# 查看后端日志
docker logs -f aiwxchat-backend

# 重启单个服务
docker compose restart backend

# 更新代码并重新部署
cd /opt/ai-wx-chat && git pull && docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build

# 只重建后端（不影响前端和数据库）
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build backend

# 进入数据库
docker exec -it aiwxchat-db psql -U postgres -d aiwxchat

# 查看数据库表
docker exec aiwxchat-db psql -U postgres -d aiwxchat -c "\dt"

# 清理 Docker 缓存
docker system prune -a -f
```

---

## 🔧 常见问题

### Q: 构建速度很慢？

Dockerfile 已配置国内镜像源（阿里云 apt + 清华 pip + 淘宝 npm）。如果仍然慢，检查服务器网络或考虑使用代理。

### Q: 访问不了网站？

1. 确认容器运行中：`docker ps`
2. 确认 80 端口开放：`lsof -i :80`
3. 检查云服务商安全组是否放开 80 端口入站规则

### Q: ETL 导入报错 `relation "contacts" does not exist`？

重启后端让 pgvector 扩展和表自动创建：

```bash
docker compose restart backend
sleep 5
curl -X POST http://localhost:8000/api/admin/etl
```

### Q: 如何备份数据库？

```bash
docker exec aiwxchat-db pg_dump -U postgres aiwxchat > backup_$(date +%Y%m%d).sql
```

### Q: 如何恢复数据库？

```bash
cat backup_20260324.sql | docker exec -i aiwxchat-db psql -U postgres -d aiwxchat
```

---

## 🔒 安全建议

1. **修改默认数据库密码**：在 `docker-compose.yml` 中修改 `POSTGRES_PASSWORD` 和 `DATABASE_URL`
2. **限制端口暴露**：生产环境不要暴露 5432（数据库）和 8000（API）端口
3. **配置 HTTPS**：使用 Nginx 反向代理 + Let's Encrypt 证书
4. **保护 .env 文件**：确保 `.env` 在 `.gitignore` 中，不要提交到仓库
