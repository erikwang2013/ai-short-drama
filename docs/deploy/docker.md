# Docker 部署与使用指南

本文档说明如何用 Docker Compose 启动 AI 短剧生产系统（MVP 基线）。

> **当前状态（2026-12-28，v1.3.7）**：v1.3.7 为安全 / 计费 / 可靠性与运维加固：关闭 nginx `/upload/` 免签读取旁路（`:8090` 上传代理仅 POST/PUT 并拒绝匿名读取）；真实 LLM/ASR 适配器按 usage / cost 结算（`settled_amount`），文本 / 字幕接入 `create_hold` / `settle_hold` / `release_hold`，直接扣费补齐租户冻结 / 每日上限 / 三级预算与告警，导出拒绝冻结租户，余额不足时按既有约束回滚并失败任务；注册独立限流（20/15 分钟/IP），管理员白名单始终要求引导令牌，SMTP 失败返回 502 `EMAIL_SEND_FAILED`，生产配置强制 HTTPS 来源 / 强引导令牌 / 密钥；脚本 / 分镜入队失败补偿与 503，并发脚本导入以 `FOR NO KEY UPDATE` 标记旧任务 stale 不覆盖新剧本，废弃上传定时清理 / 删除对象 / 退还配额，字幕时长与音频大小上限，渲染 2400s 租约 + claim token 防旧 worker 覆盖，Compose 重启策略 / 日志轮转 / 资源限制，CI push/PR + 站点 / Compose / shell 校验，移动导航无 JS 与焦点顺序修复，静态站点披露不含前端工作台；无数据库迁移，OpenAPI 91 paths / 120 operations（`info.version` 1.3.7），14 个 Compose 服务不变；此前 v1.3.6 为文档 / 规划发布——新增大数据分析链路实施计划（Flink 直写 Doris `doris_direct` / Flink + Paimon + Doris `lakehouse`，默认关闭，P2 backlog；无后端运行时或 Compose 变更）；v1.3.5 完成账号恢复、邮件投递与可复现构建加固——新增 `POST /api/v1/auth/verify-email/bootstrap` 已有未验证管理员恢复路径（`X-Admin-Bootstrap-Token`）；可选 `SMTP_*` 邮件投递适配器（`SMTP_HOST` 留空时 `ConsoleMailer` 仅记录主题）；`/readyz` 增加失败日志且数据库连接增加 3 秒超时；`backend/uv.lock` 纳入仓库，CI 与镜像统一 `uv sync --frozen`；Dockerfile `/healthz` 存活检查与 Compose `api` `/readyz` 就绪检查口径对齐且 `PLATFORM_ADMIN_BOOTSTRAP_TOKEN` 仅注入 `api`；静态站点补充 CSP / HSTS 等安全头与 53 项 `check_ui.py` 检查；v1.3.4 完成安全、就绪检查与文档加固（管理员注册令牌与邮箱验证、`TRUSTED_PROXIES` 默认与 nginx `X-Forwarded-For` 覆写、`/readyz` 数据库就绪检查并接入 api / nginx 健康检查与安装脚本、CI 集成任务启动顺序、静态站点无障碍检查）；v1.3.3 修复一键安装运行链路（ClamAV 加入 `app` 网络更新病毒库并修正健康检查路径、PgBouncer `LISTEN_PORT=6432`、nginx `/api/` 反向代理至 `api:8000`）；v1.3.2 新增一键安装脚本 `deploy/scripts/install.sh`（见 2.1）；后端生产内核第一阶段（F1–F12 / M1–M6 / P1–P7 / A1–A2）及 v1.2.0/v1.2.1 加固、v1.3.0 视频导出/语音字幕与 v1.3.1 业务关停开关已交付：数据库迁移（`backend/alembic/`，0001 基线 → 0006 业务关停开关/视频文字叠加表/ASR kind 约束）、默认模型 seed（`backend/scripts/seed_models.py`，含默认 ASR mock 路由）、存储初始化（`backend/scripts/init_storage.py`）、认证/租户/项目/剧本结构化/分镜/上传扫描/模型网关/管理端模型配置/计费预扣与账单/视频导出与语音字幕 API 与 Celery 任务已可用；`nginx` 提供 `:8080` 入口（`/api/` API 反代 + `/media/` secure_link 媒体网关 + `/healthz`）与 `:8090` S3 预签名上传代理（仅 POST/PUT，拒绝匿名读取）（`S3_UPSTREAM` 可指向 `minio:9000` 或 `oss:9000`，保留 URI/Host 以通过 SigV4）。对象存储支持 MinIO 或 `erikwang2013/oss`（`S3_PRESIGN_MODE=post|put`）。`deploy/compose/docker-compose.yml` 包含 `clamav`、`worker-llm`、`worker-moderation`、`worker-audio`、`worker-render` 等 14 个服务；全局 API 限流（IP + 租户 `api_rpm`）与缓存防护默认启用。前端工作台、镜头生成流水线、审片、多镜头渲染与运营后台按 [development-plan.md](../development-plan.md) 的 v1.4–v1.6 计划（125 项任务）推进。

---

## 1. 前置条件

- **Docker Engine** 24+ 与 **Docker Compose v2**（`docker compose version` 能输出 v2.x；compose 使用了 `${VAR:-${OTHER:-default}}` 嵌套插值与 `condition: service_healthy`）。
- **端口**：默认对外发布 `HTTP_PORT=8080`（nginx 入口：`/api/` 反代、媒体网关与 `/healthz`、`/readyz`）与 `S3_PORT=8090`（nginx S3 上传代理）。`postgres`、`pgbouncer`、`rabbitmq`、`redis`、`minio` 仅在内部网络 `data` 上可达，不发布宿主端口。若端口被占用，在 `.env` 中改 `HTTP_PORT` / `S3_PORT`。
- **磁盘**：建议预留 ≥ 10 GB。后端镜像含 `ffmpeg` 与 `fonts-noto-cjk`（约 1–2 GB），加上数据卷与媒体对象。构建期间需要访问 Debian apt 源与 PyPI（或内网镜像/代理）。
- **网络（中国大陆环境）**：拉取 Docker Hub 镜像可能较慢或被限流，可在 `/etc/docker/daemon.json` 配置镜像加速并重启 Docker：

  ```json
  {
    "registry-mirrors": ["https://docker.m.daocloud.io", "https://docker.1ms.run"]
  }
  ```

  另外，官方 MinIO 的社区镜像/二进制在部分网络已不可用（`dl.min.io` 于 2026 年返回 410），可改用镜像源，或直接使用本文第 5 节的 `erikwang2013/oss`（S3 兼容）。
- **PyPI 镜像（构建期）**：后端镜像安装 `uv` 与依赖需要访问 PyPI。国内网络可在 `.env` 设置 `PYPI_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple`（compose 会作为构建参数传入，`docker build` 可用 `--build-arg PYPI_INDEX_URL=...`）。`uv.lock` 随仓库提交，镜像构建与 CI 使用 `uv sync --frozen` 锁定依赖版本；若网络无法访问默认 PyPI 源，请设置 `PYPI_INDEX_URL` 或为 Docker 配置代理（如 `HTTP_PROXY`/`HTTPS_PROXY`）。

---

## 2. 快速开始

### 2.1 一键安装（推荐）

```bash
git clone https://github.com/erikwang2013/ai-short-drama.git && cd ai-short-drama
./deploy/scripts/install.sh            # 等价：deploy/scripts/deploy.sh install
```

脚本会依次完成：

1. 检查 Docker / Docker Compose v2 / Docker daemon；
2. 首次运行时生成 `deploy/compose/.env`（随机强密钥、`PLATFORM_ADMIN_BOOTSTRAP_TOKEN`，权限 `600`，不提交），已有 `.env` 则复用并补齐缺失的 `CREDENTIAL_ENC_KEY` / `TRUSTED_PROXIES` / `PLATFORM_ADMIN_BOOTSTRAP_TOKEN`；
3. `docker compose up -d --build` 构建并启动整套服务；
4. 等待 `api` 与 `nginx` 健康检查通过；
5. 依次执行 `alembic upgrade head`、`scripts/init_storage.py` 与 `scripts/seed_models.py`（文件存在时；均为幂等操作）；
6. 输出访问地址、平台管理员邮箱、一次性 `X-Admin-Bootstrap-Token` 与常用运维命令。

首次运行可选环境变量：`HTTP_PORT`（默认 `8080`）、`S3_PORT`（默认 `8090`）、`ADMIN_EMAIL`（平台管理员邮箱，默认 `admin@example.com`）、`APP_ENV`（默认 `development`；生产设为 `production`）、`PYPI_INDEX_URL`（PyPI 镜像）、`SKIP_BUILD=1`、`WAIT_TIMEOUT`（默认 `600` 秒）。脚本幂等，可重复执行；`./deploy/scripts/install.sh --help` 查看用法。需要逐项自定义环境变量时使用下方手动步骤。

首次注册平台管理员邮箱时需携带安装脚本打印的 `X-Admin-Bootstrap-Token`（`deploy/compose/.env` 中的 `PLATFORM_ADMIN_BOOTSTRAP_TOKEN`）；未验证邮箱的管理员账号无法访问 `/api/v1/admin/*`：

```bash
TOKEN=$(grep '^PLATFORM_ADMIN_BOOTSTRAP_TOKEN=' deploy/compose/.env | cut -d= -f2)
curl -X POST http://localhost:8080/api/v1/auth/register \
  -H 'content-type: application/json' -H "X-Admin-Bootstrap-Token: $TOKEN" \
  -d '{"email":"admin@example.com","password":"<强密码>","display_name":"Admin"}'
```

升级恢复：从 v1.3.3 及更早版本升级时，已有平台管理员账号若邮箱未验证，可先登录获取 access token，再携带同一 `X-Admin-Bootstrap-Token` 调用 `POST /api/v1/auth/verify-email/bootstrap` 完成验证（无需重新注册）。

### 2.2 手动步骤

```bash
cd /path/to/ai-short-drama

# 1) 准备环境变量，并替换所有 change-me 占位密钥
cp deploy/compose/.env.example deploy/compose/.env
${EDITOR:-vi} deploy/compose/.env

# 2) 构建并后台启动
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env up -d --build

# 3) 查看状态与健康检查
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env ps
curl -fsS http://localhost:8080/healthz        # nginx 入口 -> ok
curl -fsS http://localhost:8080/readyz         # API + DB 就绪检查 -> {"status":"ok"}

# 4) 查看日志
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env logs -f api
```

也可以使用封装脚本（等价于上面的命令）：

```bash
deploy/scripts/deploy.sh up          # up -d --build
deploy/scripts/deploy.sh ps
deploy/scripts/deploy.sh logs api
deploy/scripts/deploy.sh down        # 加 -v 会删除数据卷
```

手动步骤必须在 `.env` 中设置随机 `PLATFORM_ADMIN_BOOTSTRAP_TOKEN` 与 `PLATFORM_ADMIN_EMAILS`（否则无 SMTP 时管理员邮箱无法完成验证）；真实邮件投递按环境变量表配置 `SMTP_*`。已有未验证管理员升级恢复与注册示例见 2.1。

**健康检查端点**：

- `http://localhost:8080/healthz`：由 nginx 直接返回 `ok`；`/readyz` 代理至 API 并检查数据库依赖（不可用返回 503 并记录告警日志，数据库连接超时 3 秒）；`/api/` 反向代理至 `api:8000`（业务接口前缀 `/api/v1`），`/media/` 由签名媒体网关处理；`:8090` 仅接受预签名上传（POST/PUT），不再代理读取。
- API 自身：`docker compose ... exec api curl -fsS http://127.0.0.1:8000/readyz`（`api` 不发布宿主端口，仅通过 `edge` 网络暴露给 nginx）。镜像内置 `HEALTHCHECK` 探测 `/healthz`（存活检查，镜像同时用于 worker/beat）；Compose 为 `api` 单独覆盖为 `/readyz`（数据库就绪检查），`nginx` 健康检查同样请求 `/readyz`。
- 本地测试需要从宿主机直连数据服务时，叠加 `deploy/compose/docker-compose.test.yml`（端口只绑定 `127.0.0.1:`）：

  ```bash
  docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.test.yml \
    --env-file deploy/compose/.env up -d
  ```

  该 override 将 Redis 改为无密码（匹配测试硬编码的 `redis://127.0.0.1:6379/...`），并把 `api` / `worker-orch` / `beat` 的 `REDIS_URL` 同步覆写为 `redis://redis:6379/0`。

---

## 3. 服务清单

`deploy/compose/docker-compose.yml` 定义 14 个服务，网络分为三层：`edge`（nginx ↔ api）、`app`（api / worker / beat）、`data`（数据服务，`internal: true`，不可访问外网）。

| 服务 | 镜像 | 角色 | 网络 / 暴露 | 健康检查 |
|------|------|------|-------------|----------|
| `postgres` | `postgres:18` | 主数据库（PG18，PGDATA 在 `/var/lib/postgresql` 卷） | 仅 `data` | `pg_isready` |
| `pgbouncer` | `edoburu/pgbouncer:v1.23.1-p0` | 事务级连接池（`POOL_MODE=transaction`，6432），api/worker 通过它连 PG | 仅 `data` | `pg_isready -h 127.0.0.1 -p 5432` |
| `rabbitmq` | `rabbitmq:4-management` | Celery broker（AMQP 5672） | 仅 `data` | `rabbitmq-diagnostics ping` |
| `redis` | `redis:7-alpine` | 缓存 / 事件总线 / 限流（AOF 持久化） | 仅 `data` | `redis-cli ping` |
| `minio` | `minio/minio:RELEASE.2025-04-22T22-12-26Z` | 默认 S3 兼容对象存储（9000 API / 9001 控制台） | 仅 `data` | `mc ready` / `curl` / `wget` 依次回退探测 `/minio/health/live` |
| `clamav` | `clamav/clamav:1.4_base` | 上传扫描病毒引擎（`upload.scan` 通过 clamd TCP 3310 调用；首次启动经 `app` 网络访问 freshclam 更新病毒库） | `app` + `data` | `clamdcheck` |
| `api` | `ai-short-drama-backend:${IMAGE_TAG:-dev}`（由 `backend/` 构建） | FastAPI（uvicorn，8000），非 root `1000:1000` | `edge` + `app` + `data` | 镜像 `/healthz` + compose 覆盖探测 `/readyz` |
| `worker-orch` | 同上 | Celery worker（`-Q orchestration`），非 root `1000:1000` | `app` + `data` | `celery inspect ping` |
| `worker-llm` | 同上 | Celery worker（`-Q llm`：剧本结构化、分镜生成），非 root `1000:1000` | `app` + `data` | `celery inspect ping` |
| `worker-moderation` | 同上 | Celery worker（`-Q moderation`：`upload.scan`；依赖 `clamav` healthy），非 root `1000:1000` | `app` + `data` | `celery inspect ping` |
| `beat` | 同上 | Celery beat 定时调度（单实例），非 root `1000:1000` | `app` + `data` | 检查 `/tmp/celerybeat.pid` 存活 |
| `nginx` | `nginx:1.30-alpine` | 唯一公网入口，挂载 `deploy/nginx/nginx.conf`（`:8080`：`/api/` API 反代 + `/media/` secure_link 媒体网关 + `/healthz`；`:8090`：仅 POST/PUT 的 S3 预签名上传代理 → `${S3_UPSTREAM}`），映射 `${HTTP_PORT:-8080}:80` 与 `${S3_PORT:-8090}:8090` | `edge` + `data` | `wget /readyz` |

说明：

- 后端三个服务共用同一镜像，由 `api.build` 构建一次、`image` 标签复用（`IMAGE_TAG` 可切版本）。
- `api` / `worker-orch` / `beat` 通过 `depends_on: condition: service_healthy` 等待 `pgbouncer`、`rabbitmq`、`redis`、`minio` 就绪。
- `minio` 暂未对外发布控制台端口；如需访问控制台，可临时用 `docker compose port` 或在 override 中把 `127.0.0.1:9001:9001` 映射到宿主（仅本机）。

---

## 4. 环境变量

配置文件模板：`deploy/compose/.env.example` → 复制为 `deploy/compose/.env`。**所有默认值（`app`、`minioadmin`、`change-me`）仅用于本地开发，生产部署必须全部替换为随机强密钥。**

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `APP_ENV` | `development` | 运行环境标识（`development` / `staging` / `production`） |
| `HTTP_PORT` | `8080` | nginx 对外发布的宿主端口 |
| `IMAGE_TAG` | `dev` | 后端镜像标签（`ai-short-drama-backend:<tag>`） |
| `PYPI_INDEX_URL` | `https://pypi.org/simple` | 仅构建期：PyPI 镜像地址（可选，国内可设清华源），传给 compose `build.args` |
| `POSTGRES_USER` | `app` | PostgreSQL 用户（同时用于 pgbouncer 与 API 连接串） |
| `POSTGRES_PASSWORD` | `change-me` | PostgreSQL 密码（**生产必改**） |
| `POSTGRES_DB` | `postgres` | 数据库名 |
| `DATABASE_URL` | 由 compose 组装 | `postgresql+psycopg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@pgbouncer:6432/${POSTGRES_DB}`，无需写入 `.env` |
| `REDIS_PASSWORD` | `change-me` | Redis 密码（**生产必改**） |
| `REDIS_URL` | 由 compose 组装 | `redis://:${REDIS_PASSWORD}@redis:6379/0`，无需写入 `.env` |
| `RABBITMQ_USER` / `RABBITMQ_PASSWORD` | `app` / `change-me` | RabbitMQ 账号密码（**生产必改**） |
| `RABBITMQ_URL` | 由 compose 组装 | `amqp://${RABBITMQ_USER}:${RABBITMQ_PASSWORD}@rabbitmq:5672//`，无需写入 `.env` |
| `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` | `minioadmin` / `change-me` | 内置 MinIO 的根账号；未显式设置 `S3_ACCESS_KEY` / `S3_SECRET_KEY` 时，后端默认复用这两个值 |
| `S3_ENDPOINT` | `http://minio:9000` | S3 兼容端点（MinIO 或外部 `erikwang2013/oss`）；compose 省略时回落到 MinIO |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` | 回落到 `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD`（最终默认 `minioadmin`） | 后端访问对象存储的凭证；使用外部 S3/oss 时显式设置 |
| `S3_BUCKET` | `media` | 媒体桶名（需提前在对象存储中创建） |
| `S3_PUBLIC_ORIGIN` | `http://localhost:8090`（compose）/ `http://127.0.0.1:8090`（Settings 默认） | 浏览器直传的 S3 上传代理对外地址（nginx :8090），用于生成预签名上传 URL（`/api/v1/uploads/presign`） |
| `S3_PRESIGN_MODE` | `post` | 预签名上传方式：`post`（POST policy，MinIO 默认）或 `put`（PUT，oss 等未验证 POST policy 的后端推荐） |
| `S3_UPSTREAM` | `minio:9000` | nginx `:8090` S3 上传代理与 `:8080` 媒体网关的上游 S3 服务（MinIO 用 `minio:9000`，oss 用 `oss:9000` 或可达地址） |
| `S3_PORT` | `8090` | nginx S3 上传代理对外发布端口 |
| `API_RATE_LIMIT_ENABLED` | `true` | 全局 API 限流开关（`/api/v1/*`，按客户端 IP + 租户 `api_rpm`） |
| `API_RATE_LIMIT_PER_MINUTE` | `3000` | 单客户端 IP 每分钟 `/api/v1` 请求上限（滑动窗口） |
| `RATE_LIMIT_FAIL_CLOSED` | `false` | Redis 限流后端不可用时是否拒绝请求（`false`=fail-open 并告警；`true`=fail-closed） |
| `MEDIA_SIGN_SECRET` | `change-me` | 媒体 URL 签名密钥（**生产必改**：≥32 字符且仅 `[A-Za-z0-9._~-]`，避免 `$`/空白破坏 envsubst 与 secure_link） |
| `JWT_SECRET` | `change-me` | JWT 签名密钥（**生产必改**：≥32 字节且非占位值） |
| `JWT_ISSUER` / `JWT_AUDIENCE` | `ai-short-drama` / `api` | JWT `iss` / `aud` 校验值 |
| `TRUSTED_PROXIES` | `127.0.0.1/32,::1/128,172.16.0.0/12` | 受信反向代理列表（逗号分隔 IP/CIDR），仅当直连对端命中时才采信 `X-Forwarded-For`（限流/审计真实 IP）；Compose 默认覆盖 Docker 常见宿主机网段，若自定义 Docker 网络使用其他网段请改为对应 CIDR |
| `CREDENTIAL_ENC_KEY` | 空（**生产必设**） | base64 编码的 32 字节 AES-256-GCM 密钥，用于加密 provider 凭据（BYOK/平台凭据）；为空时凭据读写返回 503 `KMS_UNAVAILABLE` |
| `PLATFORM_ADMIN_EMAILS` | 空 | 平台管理员邮箱列表（逗号分隔，大小写不敏感）；仅这些且已完成邮箱验证的账号可访问 `/api/v1/admin/*` |
| `PLATFORM_ADMIN_BOOTSTRAP_TOKEN` | 空（一键安装自动生成） | 注册管理员白名单邮箱时必须携带的 `X-Admin-Bootstrap-Token` 请求头；匹配时注册后自动标记邮箱已验证；也用于已有未验证管理员调用 `POST /api/v1/auth/verify-email/bootstrap` 恢复管理端访问（使用后建议轮换/清空） |
| `PROVIDER_BASE_URL_ALLOWLIST` | 空 | 管理端 Provider `base_url` 主机白名单（逗号分隔精确主机或 `.suffix`；空=不限制；非空时创建/更新不匹配返回 422） |
| `APP_BASE_URL` | `http://localhost:5173` | 邮件中链接的前端基地址（验证邮箱/重置密码/改邮箱/邀请）；当前仓库未包含前端页面，未配置前端时管理员应使用 bootstrap token 注册/恢复 |
| `SMTP_HOST` / `SMTP_PORT` | 空 / `587` | 可选真实 SMTP 投递；`SMTP_HOST` 为空时使用 `ConsoleMailer`（只记录主题，不输出含 token 的正文） |
| `SMTP_USER` / `SMTP_PASSWORD` | 空 | SMTP 认证凭据；`SMTP_USER` 为空时不登录 |
| `SMTP_FROM` | `no-reply@ai-short-drama.local` | 发件人地址 |
| `SMTP_STARTTLS` / `SMTP_TIMEOUT_S` | `true` / `10` | 是否启用 STARTTLS 与 SMTP 连接超时秒数；发送失败返回 502 `EMAIL_SEND_FAILED` 并记录错误类型，不回显正文/token |
| `MAX_UPLOAD_MB_DEFAULT` | `200` | 单文件上传大小默认上限（与套餐 `limits.max_upload_mb` 取较小值） |
| `MAX_REQUEST_BODY_BYTES` | `1048576` | JSON API 请求体上限（超出 413 `PAYLOAD_TOO_LARGE`；媒体经 nginx 预签名上传，不走 API） |
| `MODERATION_POLICY_VERSION` | `v1` | 写入 `erik_moderation_record.policy_version` 的审核策略版本 |
| `MODERATION_BLOCKLIST` | 空 | 本地审核词表（逗号分隔，大小写不敏感，子串命中即 blocked） |
| `CLAMAV_HOST` / `CLAMAV_PORT` | `clamav` / `3310` | clamd TCP 地址（compose 内网） |
| `CLAMAV_ENABLED` | `true` | 关闭时跳过病毒扫描并告警；非 dev/test 环境启动校验强制为 `true`（clamd 不可达时上传 fail-closed 拒绝） |
| `FFMPEG_BIN` / `FFPROBE_BIN` | `ffmpeg` / `ffprobe` | 视频导出与语音字幕 worker 使用的 FFmpeg/FFprobe 可执行文件（后端镜像已内置） |
| `RENDER_FONT_PATH` | `/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc` | 文字叠加/字幕烧录字体（后端镜像 `fonts-noto-cjk` 路径） |
| `RENDER_JOB_LEASE_S` | `2400` | 渲染任务租约秒数；超过后重投递的 worker 可接管，旧 worker 凭 claim token 不会覆盖新结果 |
| `RENDER_MAX_SOURCE_DURATION_S` | `7200` | 单源视频导出允许的源时长上限（秒，`0` 关闭） |
| `ASR_MAX_SOURCE_DURATION_S` | `3600` | 字幕转写允许的源视频时长上限（秒，`0` 关闭） |
| `ASR_MAX_AUDIO_MB` | `128` | 字幕转写抽取音频的最大体积（MB） |
| `UPLOAD_PENDING_TTL_S` | `3600` | 超过该秒数仍为 pending/scanning 的上传由 `upload.cleanup_pending` 定时清理、删除对象并退还配额 |

> 后端 `app/core/config.py` 的 `Settings` 要求上述 `DATABASE_URL`、`REDIS_URL`、`RABBITMQ_URL`、`S3_*`、`MEDIA_SIGN_SECRET`、`JWT_SECRET` 等字段全部非空；由 compose 统一注入，无需在 `.env` 重复填写。非 dev/test 环境启动校验：`JWT_SECRET` ≥32 字节且非占位、`MEDIA_SIGN_SECRET` ≥32 字符且仅 `[A-Za-z0-9._~-]`、`CREDENTIAL_ENC_KEY` 为合法 base64 32 字节、`CLAMAV_ENABLED=true`、`APP_BASE_URL` 与 `S3_PUBLIC_ORIGIN` 必须为 HTTPS 且非 localhost、配置 `PLATFORM_ADMIN_EMAILS` 时 `PLATFORM_ADMIN_BOOTSTRAP_TOKEN` ≥16 字符且非占位。

---

## 5. 对象存储：MinIO 或 erikwang2013/oss

两者都提供 **S3 兼容 API**（boto3 SigV4，**path-style**），业务代码只通过 `S3_ENDPOINT` / `S3_ACCESS_KEY` / `S3_SECRET_KEY` / `S3_BUCKET` 访问，切换存储无需改代码。媒体模块（W4）还需要的最小 S3 能力：PutObject / HeadObject / GetObject(Range) / DeleteObject(s) / ListObjectsV2，以及预签名 POST 或 PUT（届时通过 `S3_PRESIGN_MODE=post|put` 选择：MinIO 默认支持 POST policy，后端未实现 POST policy 时用 `put`）。

### 5.1 使用内置 MinIO（默认）

无需额外配置：`docker compose ... up -d --build` 会自动启动 `minio`，后端默认连接 `http://minio:9000`，凭证回落到 `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD`。首次使用执行存储初始化脚本（幂等创建 `S3_BUCKET` 桶，默认 `media`，并设置匿名 `GetObject` 桶策略供内部媒体网关代理）：

```bash
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env \
  run --rm api python scripts/init_storage.py
```

也可手动创建桶（`mc mb -p local/media`）；若桶不开放匿名读，`/media/` 媒体网关代理会返回 MinIO 403。

> 提示：官方 MinIO 社区版镜像/下载在部分网络不可用（`dl.min.io` 410 as of 2026）。若拉取 `minio/minio` 失败，请配置镜像源（见第 1 节），或改用下面的 `erikwang2013/oss`。

### 5.2 切换到 erikwang2013/oss

[erikwang2013/oss](https://github.com/erikwang2013/oss) 是自研 S3 兼容分布式对象存储（Rust，参照 MinIO 接口实现）。部署好 oss 服务（默认 S3/API 端口 `:9000`，控制台 `:8080`；单机 Docker 版见其仓库 `docker-compose.yml`），然后：

1. **创建 S3 访问密钥**（管理 API 或控制台均可）：

   ```bash
   # 登录获取管理 token（用户名/密码为 oss 的 OSS_ADMIN_USER / OSS_ADMIN_PASSWORD）
   TOKEN=$(curl -s -X POST http://127.0.0.1:9000/api/v1/login \
     -H 'content-type: application/json' \
     -d '{"username":"erik","password":"changeme"}' \
     | python3 -c 'import json,sys;print(json.load(sys.stdin)["token"])')

   # 创建 S3 access key / secret key 对（重复执行幂等）
   curl -s -X POST http://127.0.0.1:9000/api/v1/access-keys \
     -H "authorization: Bearer $TOKEN" -H 'content-type: application/json' \
     -d '{"access_key":"AKIA_APP_KEY","secret_key":"REPLACE_WITH_RANDOM_SECRET"}'
   ```

   并在 oss 中创建一个桶（如 `media`），或按 oss 的 `oss.toml` `[[groups]]` 配置允许的桶/扩展名。

2. **配置本项目的 `.env`**：

   ```dotenv
   S3_ENDPOINT=http://<oss-host>:9000
   S3_UPSTREAM=<oss-host>:9000
   S3_ACCESS_KEY=AKIA_APP_KEY
   S3_SECRET_KEY=REPLACE_WITH_RANDOM_SECRET
   S3_BUCKET=media
   S3_PRESIGN_MODE=put
   S3_PUBLIC_ORIGIN=http://localhost:8090
   ```

   说明：`S3_UPSTREAM` 是 nginx `:8090` S3 上传代理（及 `:8080` 媒体网关）转发的上游地址，需为 nginx 容器可解析/可达的 `host:port`；oss 未验证支持浏览器 POST policy，建议 `S3_PRESIGN_MODE=put`（预签名 PUT，完成确认仍校验实际大小 ≤ 声明大小）。首次配置后执行 `scripts/init_storage.py` 幂等建桶；若 oss 拒绝匿名桶策略（脚本会告警），需在 oss 控制台为媒体桶配置等价匿名 `GetObject` 策略，或后续给媒体网关增加上游签名。

   若 oss 与本 compose 栈运行在同一 Docker 宿主机，注意：
   - oss 默认只监听 `127.0.0.1:9000`（`oss.toml` 的 `listen`），且监听非回环地址时要求先设置随机 `jwt_secret`。容器内无法通过 `127.0.0.1` 访问宿主机，请把 oss 加入共享 Docker 网络（例如与 `compose_app` 网络互通，`S3_ENDPOINT=http://oss:9000`），或让 oss 监听宿主机内网地址并填 `http://<宿主机内网IP>:9000`（或在 compose override 中给 `api` 加 `extra_hosts: ["host.docker.internal:host-gateway"]` 后填 `http://host.docker.internal:9000`）。
   - 确认 `api` 容器能连通该端点（`api` 在非 internal 的 `edge`/`app` 网络上，可出网）。

3. **可选：停用/移除内置 MinIO**。`api` / `worker-orch` / `beat` 对 `minio` 声明了 `service_healthy` 依赖，仅 `--scale minio=0` 会阻塞启动。两种做法：
   - 简单做法：保持 `minio` 运行（不使用即可，后端只认 `S3_ENDPOINT`）；
   - 彻底移除：用 Compose override 清空依赖（Compose ≥ 2.24 支持 `!reset`）：

     ```yaml
     # deploy/compose/docker-compose.oss.yml
     services:
       api:
         depends_on: !reset
           pgbouncer: {condition: service_healthy}
           rabbitmq: {condition: service_healthy}
           redis: {condition: service_healthy}
       worker-orch:
         depends_on: !reset
           pgbouncer: {condition: service_healthy}
           rabbitmq: {condition: service_healthy}
           redis: {condition: service_healthy}
       beat:
         depends_on: !reset
           rabbitmq: {condition: service_healthy}
           redis: {condition: service_healthy}
     ```

     然后 `docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.oss.yml --env-file deploy/compose/.env up -d --build`。

> `erikwang2013/oss` 从 v1.32 起移除了 SQLite，控制面元数据位于数据目录的 `.oss.sys/` 下；升级/迁移注意事项见其仓库 README。

---

## 6. 常用运维操作

以下命令统一使用如下前缀（可简写为 `deploy/scripts/deploy.sh <cmd>`）：

```bash
DC="docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env"
```

### 6.1 数据库迁移（已交付）

```bash
$DC run --rm api uv run alembic upgrade head
# 或直接调用 venv 内可执行文件：
$DC run --rm api alembic upgrade head
```

镜像内已设置 `UV_NO_DEV=1` 且 `/app/.venv` 依赖安装完成，`uv run` 离线即可工作。启动前也可查看待执行迁移：`... run --rm api alembic current`。当前迁移链为 `0001_baseline`（36 张逻辑表 + 2 个审计分区 + 28 条 RLS policy + `erik_plan` seed）、`0002_invite_lookup_fn`（RLS 安全的邀请查询函数）、`0003_fix_hardening`（镜头排序唯一、配额精度、审计授权加固）、`0004_prefix_erik`（**全部数据库表统一 `erik_` 前缀**，含 36 张逻辑表与 2 个审计分区，如 `erik_tenant`、`erik_project`、`erik_shot`、`erik_audit_log`；列名、索引、RLS 与授权随表保留，`lookup_invite_by_hash` 同步更新）、`0005_video_export_captions`（新增 `erik_video_text_overlay`（RLS 租户隔离）并把 `asr` 加入 `erik_generation_task`/`erik_provider_model`/`erik_model_route` kind 约束）与 `0006_feature_switches`（新增 `erik_feature_switch` 全局业务关停开关表，`app_rls` 仅 SELECT；合计 38 张逻辑表 + 2 个审计分区、29 条 RLS policy）。

### 6.2 初始化数据 / 种子脚本

```bash
$DC run --rm api python scripts/init_storage.py
$DC run --rm api python scripts/seed_models.py
```

`init_storage.py` 幂等创建 `S3_BUCKET` 桶并设置匿名 `GetObject` 桶策略（MinIO/oss，`--no-public-read` 可跳过策略；oss 拒绝策略时告警）。`seed_models.py` 幂等写入 4 个 `erik_provider`、4 个 `erik_provider_model`、7 条全局 `erik_model_route` 与 4 条生效价（可重复执行，不覆盖管理员新建的价格/路由版本）。演示数据脚本 `seed_demo.py` 计划随 O6 交付。

### 6.8 大模型接入配置（管理端 API）

平台管理员（`PLATFORM_ADMIN_EMAILS` 中且邮箱已验证的账号；一键安装时用 `X-Admin-Bootstrap-Token` 注册，随后登录获取 access token）可通过管理端 API 配置国内外主流大模型：

```bash
# 1) 查看内置 Provider 预设（OpenAI/Anthropic/Gemini/DeepSeek/Qwen/GLM/Moonshot/Doubao/MiniMax/百度文心）
curl -s http://localhost:8080/api/v1/admin/provider-presets -H "Authorization: Bearer $TOKEN"

# 2) 创建或更新 Provider（接口地址、适配器、凭据引用/环境变量名）
curl -s -X POST http://localhost:8080/api/v1/admin/providers \
  -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"code":"deepseek","name":"DeepSeek","adapter":"openai_compatible","base_url":"https://api.deepseek.com/v1","config":{"timeout_s":120}}'
curl -s -X PATCH http://localhost:8080/api/v1/admin/providers/<provider_id> \
  -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' -d '{"base_url":"https://api.deepseek.com/v1"}'

# 3) 保存平台密钥（AES-256-GCM 加密、只写不读、列表仅返回 last4 掩码）
curl -s -X POST http://localhost:8080/api/v1/admin/credentials \
  -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"provider_id":"<provider_id>","name":"deepseek-prod","secret":"sk-..."}'

# 4) 探测连通性（使用已保存平台密钥或 credential_ref=env:NAME，不回显密钥）
curl -s -X POST http://localhost:8080/api/v1/admin/providers/<provider_id>/test -H "Authorization: Bearer $TOKEN"
```

随后在 `/api/v1/admin/providers/{id}/models`、`/api/v1/admin/model-routes`、`/api/v1/admin/model-prices` 配置模型、路由与生效价；租户 BYOK 使用 `/api/v1/tenants/current/provider-credentials`（需套餐 `byok` 特性）。

### 6.3 扩缩 worker

```bash
# 横向扩容 orchestration 队列 worker（每个容器有独立 hostname，healthcheck 不受影响）
$DC up -d --scale worker-orch=2

# 后续按队列拆分（示例）：worker-orch / worker-media / worker-render 等各自独立 scale
$DC up -d --scale worker-orch=2 --no-recreate
```

`beat` 必须保持单实例（避免重复调度）。

### 6.4 重启 / 更新

```bash
# 修改代码或 Dockerfile 后重新构建并平滑替换
$DC up -d --build

# 仅重建某个服务
$DC up -d --build api

# 拉取最新基础镜像后重建
$DC pull && $DC up -d --build
```

### 6.5 查看日志

```bash
$DC logs -f --tail=100 api worker-orch beat nginx
```

### 6.6 备份

- **PostgreSQL**（通过 `postgres` 容器内 `pg_dump`，直连不经过 pgbouncer）：

  ```bash
  # 从 .env 读取用户/库名（或手动替换）
  $DC exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' \
    > backup-pg-$(date +%F).dump
  # 恢复：
  $DC exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' \
    < backup-pg-2026-12-25.dump
  ```

  （`postgres:18` 容器内 `.env` 的 `POSTGRES_*` 已注入为环境变量。生产建议按 ADR-0005 使用 pgBackRest/WAL-G 做 PITR。）

- **MinIO（S3 逻辑备份）**：用 `minio/mc` 接入 `data` 网络镜像桶到宿主目录：

  ```bash
  # 先确认网络名（默认 <项目名>_data，如 compose_data）
  docker network ls | grep _data
  docker run --rm --network compose_data -v "$PWD/backups:/backup" \
    -e MC_HOST_local="http://${MINIO_ROOT_USER:-minioadmin}:${MINIO_ROOT_PASSWORD:-change-me}@minio:9000" \
    minio/mc mirror local/media /backup/minio-media
  ```

  `erikwang2013/oss` 同理：用 `aws s3 sync --endpoint-url ... s3://media /backup/media` 或 `mc mirror`；也可停写后冷备其 `data/`、`staging/` 目录（含 `.oss.sys/`）。

- **生产 RPO/RTO 建议（PITR）**：使用 pgBackRest 或 WAL-G 将每日全量 + 持续 WAL 归档到开启版本化/服务端加密的独立备份桶，`archive_timeout=60s`；目标 RPO ≤ 1 分钟、RTO ≤ 30 分钟，保留 7 日 / 4 周 / 6 月。对象存储开启桶版本化并做异地 `mc mirror`/S3 replication。
- **恢复演练与顺序**：每月至少执行一次恢复到新实例演练并记录耗时；事故时先停 `api`/`worker-*` 写入（保留现场快照），PITR 到事故前时间点 → 校验行数/约束/RLS → 切换连接 → 对象存储对账（`storage.reconcile`）→ 重新入队未完成任务。Redis 缓存可重建，数据库与对象存储以备份/PITR 为准。

### 6.7 重置数据（危险）

```bash
$DC down -v
```

`-v` 会**永久删除** `pgdata`、`rabbitmqdata`、`redisdata`、`miniodata` 四个命名卷（数据库、队列、缓存、全部媒体对象）。仅在本地开发或确认已备份后使用；只想停服务请用 `down`（不带 `-v`）。

---

## 7. 静态站点

静态官网源码与站点镜像配置（`site/`、`deploy/site/`）随主分支发布，部署说明见本文件及 `deploy/site/README.md`。

---

## 8. 故障排查

| 现象 | 原因与处理 |
|------|-----------|
| `docker pull` 超时 / `i/o timeout` | Docker Hub 网络受限。配置 `/etc/docker/daemon.json` 的 `registry-mirrors`（见第 1 节）并 `systemctl restart docker`；或 `docker login` 后重试。`docker compose config -q` 可先校验配置。 |
| `docker build` 在 `apt-get` 或 `uv sync` 阶段过慢/失败 | 构建需访问 Debian 源与 PyPI。`fonts-noto-cjk` 体积较大，耐心等待或配置代理；可重复执行 `docker build` 利用缓存续建。国内可在 `.env` 设置 `PYPI_INDEX_URL`（见第 1 节）；完全隔离内网需配置 Docker 构建代理。 |
| `Bind for 0.0.0.0:8080 failed` | 宿主 8080 被占用。在 `.env` 改 `HTTP_PORT=8088` 后重新 `up -d`。 |
| `api` 连数据库报 `prepared statement ... does not exist` / 预处理语句错误 | pgbouncer 为事务级连接池（`POOL_MODE=transaction`），SQLAlchemy + psycopg3 需禁用服务端预处理语句：引擎使用 `connect_args={"prepare_threshold": None}`（W1 数据层落地时配置）。临时验证可在 override 中把 `pgbouncer.environment.POOL_MODE` 改为 `session`（会降低连接复用）。compose 已设置 `IGNORE_STARTUP_PARAMETERS: extra_float_digits`。 |
| `minio` unhealthy | 新镜像可能不含 `curl`，compose 已依次回退 `mc ready local` / `curl` / `wget` 探测 `/minio/health/live`。看 `$DC logs minio`；若镜像损坏或拉不到，换镜像源或改用 `erikwang2013/oss`。 |
| `api` 报 S3 `SignatureDoesNotMatch` / `AccessDenied` | `S3_ACCESS_KEY`/`S3_SECRET_KEY` 与对象存储不一致：使用内置 MinIO 时二者默认回落 `MINIO_ROOT_USER`/`MINIO_ROOT_PASSWORD`，若在 `.env` 只改了其中一个请同步；使用外部 oss 时确认 access key 已在 oss 创建且桶存在。 |
| `worker-orch` / `beat` 不断退出 | 当前基线尚未实现 `app.workers.celery_app`（W1–W10 落地），属预期。可先只启动需要的服务：`$DC up -d postgres pgbouncer rabbitmq redis minio api nginx`。 |
| 挂载宿主目录后权限错误 (Permission denied) | 后端容器以 uid/gid `1000` 的 `app` 用户运行。宿主 bind mount 的目录需 `chown -R 1000:1000 <dir>`（或 `chmod` 允许 uid 1000 读写）；具名卷无需处理。 |
| `docker compose config` 插值报错 | 确认 Compose 为 v2（`docker compose version`），且 `.env` 中值不含未转义的 `$`；`S3_*` 支持嵌套默认值，旧版 compose 可能不识别。 |

---

## 9. English Summary

**What this is.** `docs/deploy/docker.md` covers the Docker Compose baseline (`deploy/compose/docker-compose.yml`), the backend image (`backend/Dockerfile`), and the delivered backend production core (F1–F12 / M1–M6 / P1–P7 / A1–A2 + v1.2.0/v1.2.1 hardening + v1.3.0 video export/captions + v1.3.1 business kill switches + v1.3.2 one-click installer `deploy/scripts/install.sh` + v1.3.3 install-path fixes: ClamAV egress / healthcheck, PgBouncer port 6432, nginx `/api/` proxy, manual-only CI + v1.3.4 security/readiness hardening: admin bootstrap token / verified-admin enforcement, trusted proxy defaults and nginx `X-Forwarded-For` overwrite, `/readyz` DB readiness checks wired into healthchecks, CI ordering, and static-site accessibility checks + v1.3.5 account recovery / SMTP / reproducible builds: `POST /api/v1/auth/verify-email/bootstrap` for existing unverified admins, optional `SMTP_*` delivery with `ConsoleMailer` fallback, `/readyz` failure logging and 3s DB connect timeout, committed `uv.lock` with `uv sync --frozen`, Dockerfile `/healthz` vs Compose `api` `/readyz` alignment, bootstrap token scoped to `api`, and static-site CSP / ARIA / inert / 53-check UI audit + v1.3.6 analytics warehouse planning: Flink direct to Doris / Flink + Paimon + Doris modes, default off, docs-only release). The API serves `/healthz` and `/readyz` (DB dependency check) plus auth/tenant/project/script/storyboard/upload/generation/model-catalog/admin/billing/render/overlay endpoints under `/api/v1` (global API rate limiting by IP + tenant `api_rpm`, cache hardening, encrypted provider credentials, credit hold/settle/release, budgets, estimates and costs, video export and text overlays/ASR captions); Alembic migrations (through `0006_feature_switches`, all tables `erik_*`, 38 logical tables + 2 partitions, 29 RLS policies), `scripts/seed_models.py` (including default ASR mock route) and `scripts/init_storage.py` are available; nginx runs the `secure_link` media gateway on `:8080` and a SigV4-preserving S3 upload proxy on `:8090` pointing at `S3_UPSTREAM` (MinIO or erikwang2013/oss); uploads support `S3_PRESIGN_MODE=post|put` and `purpose=video`; `clamav`, `worker-llm`, `worker-moderation`, `worker-audio` and `worker-render` services are included. Frontend, shot-based media generation, review and admin UI continue with the remaining tasks.

**Quick start.** One-click install (preferred): `./deploy/scripts/install.sh` (alias `deploy/scripts/deploy.sh install`). It writes `deploy/compose/.env` with random secrets and `PLATFORM_ADMIN_BOOTSTRAP_TOKEN` on first run (mode 600; reuses an existing `.env` and backfills `CREDENTIAL_ENC_KEY`, `TRUSTED_PROXIES` and `PLATFORM_ADMIN_BOOTSTRAP_TOKEN` if missing), builds and starts the stack, waits for `api`/`nginx` health, then runs `alembic upgrade head`, `scripts/init_storage.py` and `scripts/seed_models.py`. Overrides: `HTTP_PORT`, `S3_PORT`, `ADMIN_EMAIL` (default `admin@example.com`), `APP_ENV`, `PYPI_INDEX_URL`, `SKIP_BUILD=1`, `WAIT_TIMEOUT=600`. Existing unverified admins upgrading from v1.3.3 or earlier can call `POST /api/v1/auth/verify-email/bootstrap` with the same `X-Admin-Bootstrap-Token` header to recover access; manual deployments must set `PLATFORM_ADMIN_BOOTSTRAP_TOKEN` and `PLATFORM_ADMIN_EMAILS`. Optional real email delivery uses `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` / `SMTP_STARTTLS` (otherwise `ConsoleMailer` logs subjects only). Manual steps:

```bash
cp deploy/compose/.env.example deploy/compose/.env   # replace every change-me secret
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env up -d --build
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env ps
curl -fsS http://localhost:8080/healthz
curl -fsS http://localhost:8080/readyz
```

Or `deploy/scripts/deploy.sh install|up|down|ps|logs|build|site`. Only nginx publishes a host port (`HTTP_PORT`, default 8080); data services (`postgres:18`, `pgbouncer`, `rabbitmq:4-management`, `redis:7-alpine`, `minio`) stay on the internal `data` network. Backend containers run as non-root uid/gid 1000 (`app`).

**Object storage.** The app speaks the S3 API (path-style, boto3 SigV4) and selects storage purely via `S3_ENDPOINT` / `S3_ACCESS_KEY` / `S3_SECRET_KEY` / `S3_BUCKET`. Defaults point to the bundled MinIO and fall back to `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD`. To use [erikwang2013/oss](https://github.com/erikwang2013/oss), create an access key via its admin API (`POST /api/v1/login`, then `POST /api/v1/access-keys`) or console, set `S3_ENDPOINT`, `S3_UPSTREAM` (e.g. `oss:9000`), `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET`, `S3_PRESIGN_MODE=put` and keep `S3_PUBLIC_ORIGIN=http://localhost:8090`; then run `scripts/init_storage.py` (idempotent bucket + anonymous `GetObject` policy for the internal media gateway). Browser uploads go through nginx `:8090` with SigV4-preserving Host/URI. If official MinIO images/binaries are unreachable (dl.min.io 410 as of 2026), use a registry mirror or switch to oss.

**Operations.** Migrations: `docker compose ... run --rm api uv run alembic upgrade head` (image sets `UV_NO_DEV=1`, so `uv run` works offline). Seed: `... run --rm api python scripts/seed_models.py` and `... run --rm api python scripts/init_storage.py` (`seed_demo.py` planned with O6). Workers: `worker-orch` (`orchestration`), `worker-llm` (`llm`), `worker-moderation` (`moderation`, depends on healthy `clamav`), `worker-audio` (`audio`; ASR captions), `worker-render` (`render`; FFmpeg video export). Scale workers with `up -d --scale worker-orch=2`; keep `beat` at one instance. Migration `0004_prefix_erik` renames every database table (all 36 logical tables and 2 audit partitions) to the `erik_` prefix (e.g. `erik_tenant`, `erik_project`, `erik_audit_log`); `0005_video_export_captions` adds `erik_video_text_overlay` and the `asr` kind; `0006_feature_switches` adds the global `erik_feature_switch` table (38 tables / 29 RLS policies); columns, indexes, RLS policies and grants are preserved. Back up with `pg_dump --format=custom` inside the `postgres` container and `mc mirror` (or `aws s3 sync`) for object storage. `down -v` irreversibly deletes all named volumes.

**Video export & captions.** Upload a source video with `purpose=video` (`video/mp4`, `video/quicktime`, `video/webm`). `GET /api/v1/render/platforms` lists 20 domestic/international platform presets (Douyin, Kuaishou, WeChat Channels, Xiaohongshu, Bilibili, Xigua, Youku, Tencent Video, iQiyi, Mango TV, YouTube, YouTube Shorts, TikTok, Instagram Reels/Feed, Facebook, X/Twitter, Vimeo, LinkedIn, Pinterest); `GET /api/v1/render/presets` lists resolutions (`1080p/2k/4k/5k/8k`), aspect ratios (`9:16`,`16:9`,`1:1`,`4:5`,`4:3`,`21:9`,`16:10`), fps options and overlay defaults. `POST /api/v1/episodes/{id}/exports` creates a render job (platform, resolution, aspect_ratio, fps, start_frame/end_frame, fit, bitrate, burn_overlays, AI label) snapshotted with the episode's text overlays; `GET /api/v1/render-jobs/{id}` returns status and `GET /api/v1/render-jobs/{id}/download` redirects to a 600s presigned URL. `POST /api/v1/episodes/{id}/captions/transcribe` runs ASR (`asr_mock` default seed or `asr_openai` configured via admin providers/routes `kind=asr`, `purpose=captions`) and inserts `erik_video_text_overlay` rows; `/episodes/{id}/text-overlays` CRUD and `PATCH /text-overlays/{id}` support editing text and `x/y` drag positions (normalized 0–1 with anchor).

**LLM providers.** Admin APIs (`/api/v1/admin/provider-presets`, `/api/v1/admin/providers`, `/api/v1/admin/credentials`, `/api/v1/admin/providers/{id}/test`) configure provider base URLs and AES-256-GCM-encrypted keys for OpenAI-compatible providers (OpenAI/DeepSeek/Qwen/GLM/Moonshot/Doubao/MiniMax/Baidu), Anthropic Claude and Google Gemini; tenant BYOK remains available under `/api/v1/tenants/current/provider-credentials`.

**Static site.** Build from the repo root: `docker build -f deploy/site/Dockerfile -t ai-short-drama-site .` and run `docker run -d -p 80:80 ai-short-drama-site` (or `deploy/scripts/deploy.sh site`, port 8081). The image serves `site/` under `/ai-short-drama/`, redirects `/` to it, uses `404.html` / `en/404.html` as error pages, enables gzip, caches `assets/` for 7 days and HTML for 5 minutes. Put it behind a TLS-terminating reverse proxy for `https://package.erik.xyz/ai-short-drama/`.

**Troubleshooting highlights.** Mirror Docker Hub in `/etc/docker/daemon.json`; change `HTTP_PORT` on 8080 conflicts; pgbouncer uses transaction pooling, so psycopg3 sets `prepare_threshold=None`; MinIO healthcheck falls back across `mc`/`curl`/`wget`; bind-mounted directories must be writable by uid 1000.


**Business kill switches.** Platform admins can toggle 8 runtime business switches without restart: `registration`, `tenant_creation`, `member_invite`, `file_upload`, `llm_generation`, `asr_captions`, `video_export`, `billing_hold`. `GET /api/v1/admin/switches` lists definitions/states; `PATCH /api/v1/admin/switches/{key}` with `{"enabled": false, "reason": "..."}` updates state and writes audit `system.switch.update`. Any authenticated tenant member can read `GET /api/v1/system/switches` (`{"switches": {key: bool}}`) to hide disabled features. Disabled entry points return HTTP 503 with unified error `FEATURE_DISABLED` and `details.switch`; workers fail queued/running tasks with `feature_disabled` without calling providers or FFmpeg. Moderation, audit, login and read APIs are intentionally not switchable; tenant freeze and Provider/Model/Route `enabled` flags remain independent controls. Migration `0006_feature_switches` creates `erik_feature_switch` (global table, no RLS; `app_rls` has SELECT only, admins write through the platform-admin session).
