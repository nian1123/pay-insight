# payinsight-backend

PayInsight Chat BI 后端服务，基于 FastAPI + uvicorn，提供 SSE 流式对话、SQL 生成、权限管控等能力。

---

## 环境要求

| 依赖 | 版本 |
|------|------|
| Python | 3.12+ |
| Docker | 24+（可选，用于跑基础设施） |

---

## 快速启动

### 方式一：本地开发启动（推荐）

**第一步：配置环境变量**

```bash
cp .env.example .env
```

编辑 `.env`，至少填写 LLM API Key：

```env
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_MODEL_NAME=qwen-plus
LLM_API_KEY=sk-xxxxxxxxxxxxxxxx   # 替换为你的百炼 API Key
LLM_TIMEOUT_SECONDS=60
```

> 百炼 API Key 在 [dashscope.console.aliyun.com](https://dashscope.console.aliyun.com) 申请。
> 可选模型：`qwen-turbo`（快/便宜）、`qwen-plus`（均衡）、`qwen-max`（最强）。

**第二步：启动依赖的基础设施**

```bash
# 在项目根目录 chartBI-agent/ 下执行
docker compose up -d clickhouse postgres redis qdrant
```

**第三步：激活虚拟环境并启动服务**

```bash
# 在 payinsight-backend/ 目录下执行
source .venv/bin/activate

uvicorn app.main:app --reload --port 8000
```

服务启动后：

| 地址 | 说明 |
|------|------|
| http://localhost:8000/health | 健康检查，确认服务状态和配置 |
| http://localhost:8000/docs | Swagger 交互文档 |
| http://localhost:8000/api/chat/stream | 主对话接口（SSE） |

---

### 方式二：Docker Compose 全栈启动

> 注意：全栈启动会同时运行 7 个容器，建议内存 >= 16 GB。

**第一步：在项目根目录创建 `.env`**

```bash
# chartBI-agent/.env
DASHSCOPE_API_KEY=sk-xxxxxxxxxxxxxxxx
```

**第二步：分批启动，避免内存冲击**

```bash
cd chartBI-agent/

# 先起基础设施
docker compose up -d clickhouse postgres redis qdrant

# 等待 ClickHouse 健康检查通过（约 20s）后，再起应用层
docker compose up -d cube backend frontend
```

**查看日志：**

```bash
docker compose logs -f backend
```

**停止所有服务：**

```bash
docker compose down
```

---

## 环境变量说明

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `APP_NAME` | `payinsight-backend` | 服务名 |
| `ENV` | `dev` | 环境标识 |
| `BACKEND_PORT` | `8000` | 监听端口 |
| `CORS_ORIGINS` | `http://localhost:3000` | 前端地址，多个用逗号分隔 |
| `POSTGRES_DSN` | `postgresql://...` | 审计日志数据库 |
| `REDIS_URL` | `redis://localhost:6379/0` | 预留缓存 |
| `CLICKHOUSE_HOST` | `localhost` | ClickHouse 主机 |
| `CLICKHOUSE_PORT` | `8123` | ClickHouse HTTP 端口 |
| `CLICKHOUSE_DATABASE` | `default` | 数据库名 |
| `CLICKHOUSE_USER` | `default` | 用户名 |
| `CLICKHOUSE_PASSWORD` | _(空)_ | 密码 |
| `QDRANT_URL` | `http://localhost:6333` | 向量库地址 |
| `CUBE_API_URL` | `http://localhost:4000/cubejs-api/v1` | Cube.js API |
| `CUBE_API_SECRET` | `payinsight_cube_secret` | Cube.js JWT 密钥 |
| `LLM_BASE_URL` | — | LLM 接口地址（OpenAI 兼容） |
| `LLM_MODEL_NAME` | — | 模型名称 |
| `LLM_API_KEY` | — | API Key |
| `LLM_TIMEOUT_SECONDS` | `60` | LLM 请求超时（秒） |

---

## 项目结构

```
payinsight-backend/
├── app/
│   ├── main.py            # FastAPI 入口，CORS、路由注册、startup 钩子
│   ├── api/
│   │   └── chat.py        # POST /api/chat/stream（SSE 流式对话）
│   ├── core/
│   │   └── config.py      # 环境变量读取（pydantic-settings）
│   ├── schemas/           # Pydantic 数据模型
│   └── services/
│       ├── llm.py         # LLM 调用（build_plan / build_sql_plan / summarize）
│       ├── data.py        # ClickHouse 查询
│       ├── retrieval.py   # Qdrant 向量检索
│       ├── executor.py    # SQL 执行编排
│       ├── sql_guard.py   # SQL 安全校验（sqlglot，强制 LIMIT）
│       ├── permissions.py # 字段级权限管控
│       └── audit.py       # 操作审计日志
├── scripts/
│   └── run_eval.py        # 评测脚本（非启动脚本）
├── evals/
│   └── cases.json         # 评测用例
├── .env.example           # 环境变量模板
├── requirements.txt       # Python 依赖
└── Dockerfile             # 容器镜像
```

---

## 运行评测

服务启动后，执行：

```bash
python scripts/run_eval.py
```

会顺序跑 `evals/cases.json` 中的所有用例，输出每条问题的响应结果。
