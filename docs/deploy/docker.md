# Docker 部署与使用指南

本文档说明如何用 Docker Compose 启动 AI 短剧生产系统（MVP 基线），以及静态站点的容器化部署方式。

> **当前状态（2026-12-25）**：仓库处于 W1–W10 任务落地前的规划基线。后端目前只有 `GET /healthz` 端点；`app.workers.celery_app`、业务模块、数据库迁移（`backend/alembic/`）与 seed 脚本（`backend/scripts/seed_models.py`、`seed_demo.py`）将随 W1–W10 任务逐步加入。`deploy/compose/docker-compose.yml` 是目标部署拓扑，当前可直接拉起数据服务、API 与 nginx；`worker-orch` / `beat` 在 Celery 应用落地前会启动失败退出，属于预期现象。nginx 当前为占位配置（`/healthz` 返回 `ok`），媒体网关（secure_link）由后续媒体任务替换。

---

## 1. 前置条件

- **Docker Engine** 24+ 与 **Docker Compose v2**（`docker compose version` 能输出 v2.x；compose 使用了 `${VAR:-${OTHER:-default}}` 嵌套插值与 `condition: service_healthy`）。
- **端口**：默认只对外发布 `HTTP_PORT=8080`（nginx 入口）。`postgres`、`pgbouncer`、`rabbitmq`、`redis`、`minio` 仅在内部网络 `data` 上可达，不发布宿主端口。若 8080 被占用，在 `.env` 中改 `HTTP_PORT`。
- **磁盘**：建议预留 ≥ 10 GB。后端镜像含 `ffmpeg` 与 `fonts-noto-cjk`（约 1–2 GB），加上数据卷与媒体对象。构建期间需要访问 Debian apt 源与 PyPI（或内网镜像/代理）。
- **网络（中国大陆环境）**：拉取 Docker Hub 镜像可能较慢或被限流，可在 `/etc/docker/daemon.json` 配置镜像加速并重启 Docker：

  ```json
  {
    "registry-mirrors": ["https://docker.m.daocloud.io", "https://docker.1ms.run"]
  }
  ```

  另外，官方 MinIO 的社区镜像/二进制在部分网络已不可用（`dl.min.io` 于 2026 年返回 410），可改用镜像源，或直接使用本文第 5 节的 `erikwang2013/oss`（S3 兼容）。
- **PyPI 镜像（构建期）**：后端镜像安装 `uv` 与依赖需要访问 PyPI。国内网络可在 `.env` 设置 `PYPI_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple`（compose 会作为构建参数传入，`docker build` 可用 `--build-arg PYPI_INDEX_URL=...`）。注意 `uv.lock` 中的 wheel/sdist 地址固定指向 `files.pythonhosted.org`，`uv sync --frozen` 仍会从这里下载；若网络完全无法访问该域名，请为 Docker 配置代理（如 `HTTP_PROXY`/`HTTPS_PROXY`）。

---

## 2. 快速开始

```bash
cd /path/to/ai-short-drama

# 1) 准备环境变量，并替换所有 change-me 占位密钥
cp deploy/compose/.env.example deploy/compose/.env
${EDITOR:-vi} deploy/compose/.env

# 2) 构建并后台启动
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env up -d --build

# 3) 查看状态与健康检查
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env ps
curl -fsS http://localhost:8080/healthz        # nginx 占位入口 -> ok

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

**健康检查端点**：

- `http://localhost:8080/healthz`：当前由 nginx 占位配置直接返回 `ok`；媒体网关落地后 nginx 将按路由代理到 `api`。
- API 自身：`docker compose ... exec api curl -fsS http://127.0.0.1:8000/healthz`（`api` 不发布宿主端口，仅通过 `edge` 网络暴露给 nginx）。容器内置 `HEALTHCHECK` 与 compose healthcheck 都会探测该地址。
- 本地测试需要从宿主机直连数据服务时，叠加 `deploy/compose/docker-compose.test.yml`（端口只绑定 `127.0.0.1:`）：

  ```bash
  docker compose -f deploy/compose/docker-compose.yml -f deploy/compose/docker-compose.test.yml \
    --env-file deploy/compose/.env up -d
  ```

---

## 3. 服务清单

`deploy/compose/docker-compose.yml` 定义 9 个服务，网络分为三层：`edge`（nginx ↔ api）、`app`（api / worker / beat）、`data`（数据服务，`internal: true`，不可访问外网）。

| 服务 | 镜像 | 角色 | 网络 / 暴露 | 健康检查 |
|------|------|------|-------------|----------|
| `postgres` | `postgres:18` | 主数据库（PG18，PGDATA 在 `/var/lib/postgresql` 卷） | 仅 `data` | `pg_isready` |
| `pgbouncer` | `edoburu/pgbouncer:v1.23.1-p0` | 事务级连接池（`POOL_MODE=transaction`，6432），api/worker 通过它连 PG | 仅 `data` | `pg_isready -h 127.0.0.1 -p 5432` |
| `rabbitmq` | `rabbitmq:4-management` | Celery broker（AMQP 5672） | 仅 `data` | `rabbitmq-diagnostics ping` |
| `redis` | `redis:7-alpine` | 缓存 / 事件总线 / 限流（AOF 持久化） | 仅 `data` | `redis-cli ping` |
| `minio` | `minio/minio:RELEASE.2025-04-22T22-12-26Z` | 默认 S3 兼容对象存储（9000 API / 9001 控制台） | 仅 `data` | `mc ready` / `curl` / `wget` 依次回退探测 `/minio/health/live` |
| `api` | `ai-short-drama-backend:${IMAGE_TAG:-dev}`（由 `backend/` 构建） | FastAPI（uvicorn，8000），非 root `1000:1000` | `edge` + `app` + `data` | `HEALTHCHECK` + compose 探测 `/healthz` |
| `worker-orch` | 同上 | Celery worker（`-Q orchestration`），非 root `1000:1000` | `app` + `data` | `celery inspect ping` |
| `beat` | 同上 | Celery beat 定时调度（单实例），非 root `1000:1000` | `app` + `data` | 检查 `/tmp/celerybeat.pid` 存活 |
| `nginx` | `nginx:1.30-alpine` | 唯一公网入口，挂载 `deploy/nginx/nginx.conf`（当前为占位配置，后续替换为媒体网关），映射 `${HTTP_PORT:-8080}:80` | `edge` + `data` | `wget /healthz` |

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
| `S3_PUBLIC_ORIGIN` | （未来） | 媒体网关对外域名，用于生成对外可访问的预签名 URL（W4 媒体模块引入，当前 Settings 尚未包含） |
| `MEDIA_SIGN_SECRET` | `change-me` | 媒体 URL 签名密钥（**生产必改**） |
| `JWT_SECRET` | `change-me` | JWT 签名密钥（**生产必改**） |
| `JWT_ISSUER` / `JWT_AUDIENCE` | `ai-short-drama` / `api` | JWT `iss` / `aud` 校验值 |
| `TRUSTED_PROXIES` | 空 | 受信反向代理列表（逗号分隔 IP/CIDR），仅当直连对端命中时才采信 `X-Forwarded-For`（W1 中间件使用） |

> 后端 `app/core/config.py` 的 `Settings` 要求上述 `DATABASE_URL`、`REDIS_URL`、`RABBITMQ_URL`、`S3_*`、`MEDIA_SIGN_SECRET`、`JWT_SECRET` 等字段全部非空；由 compose 统一注入，无需在 `.env` 重复填写。

---

## 5. 对象存储：MinIO 或 erikwang2013/oss

两者都提供 **S3 兼容 API**（boto3 SigV4，**path-style**），业务代码只通过 `S3_ENDPOINT` / `S3_ACCESS_KEY` / `S3_SECRET_KEY` / `S3_BUCKET` 访问，切换存储无需改代码。媒体模块（W4）还需要的最小 S3 能力：PutObject / HeadObject / GetObject(Range) / DeleteObject(s) / ListObjectsV2，以及预签名 POST 或 PUT（届时通过 `S3_PRESIGN_MODE=post|put` 选择：MinIO 默认支持 POST policy，后端未实现 POST policy 时用 `put`）。

### 5.1 使用内置 MinIO（默认）

无需额外配置：`docker compose ... up -d --build` 会自动启动 `minio`，后端默认连接 `http://minio:9000`，凭证回落到 `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD`。首次使用需在对象存储中创建桶 `S3_BUCKET`（默认 `media`）；后续 seed/迁移脚本会负责初始化，当前可进入 MinIO 容器或使用 `mc` 创建：

```bash
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env \
  exec minio sh -c 'mc alias set local http://127.0.0.1:9000 "$MINIO_ROOT_USER" "$MINIO_ROOT_PASSWORD" && mc mb -p local/media'
```

（若镜像内没有 `mc`，可使用 `minio/mc` 容器并接入同一 `data` 网络。）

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
   S3_ACCESS_KEY=AKIA_APP_KEY
   S3_SECRET_KEY=REPLACE_WITH_RANDOM_SECRET
   S3_BUCKET=media
   ```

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

### 6.1 数据库迁移（规划，`backend/alembic/` 落地后可用）

```bash
$DC run --rm api uv run alembic upgrade head
# 或直接调用 venv 内可执行文件：
$DC run --rm api alembic upgrade head
```

镜像内已设置 `UV_NO_DEV=1` 且 `/app/.venv` 与 `uv.lock` 同步完成，`uv run` 离线即可工作。启动前也可查看待执行迁移：`... run --rm api alembic current`。

### 6.2 初始化数据 / 种子脚本（规划，随 W1–W10 落地）

```bash
# 计划中的脚本路径：backend/scripts/seed_models.py、backend/scripts/seed_demo.py
$DC run --rm api python scripts/seed_models.py
$DC run --rm api python scripts/seed_demo.py
```

脚本落地后将其加入镜像构建（或通过只读卷挂载）；当前仓库尚无 `backend/scripts/` 目录。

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

### 6.7 重置数据（危险）

```bash
$DC down -v
```

`-v` 会**永久删除** `pgdata`、`rabbitmqdata`、`redisdata`、`miniodata` 四个命名卷（数据库、队列、缓存、全部媒体对象）。仅在本地开发或确认已备份后使用；只想停服务请用 `down`（不带 `-v`）。

---

## 7. 静态站点部署（site/）

`site/` 是纯静态官网/文档站（无构建步骤，中英文），目标地址 `https://package.erik.xyz/ai-short-drama/`。`deploy/site/Dockerfile` 基于 `nginx:1.30-alpine`，把 `site/` 复制到 `/usr/share/nginx/html/ai-short-drama/`，并通过 `deploy/site/nginx.conf` 提供子路径访问：

- `/` → 302 跳转 `/ai-short-drama/`；`/ai-short-drama` → 301 跳转 `/ai-short-drama/`；
- `/ai-short-drama/` 下按静态文件服务（`try_files`，未知路径返回 404，不做 SPA 回退），中文 404 为 `404.html`，`/ai-short-drama/en/` 下 404 为 `en/404.html`；
- 开启 gzip（`comp_lev 5`，≥1KB 文本资源），`assets/` 缓存 7 天，HTML 缓存 5 分钟；`keepalive_timeout 65s`。

### 7.1 构建与运行（构建上下文为仓库根目录）

```bash
docker build -f deploy/site/Dockerfile -t ai-short-drama-site:dev .
docker run -d --name ai-short-drama-site --restart unless-stopped -p 80:80 ai-short-drama-site:dev

# 或使用脚本（默认映射到宿主 8081 端口，可用 SITE_PORT 覆盖）
deploy/scripts/deploy.sh site
```

验证：

```bash
curl -fsSI http://localhost/ai-short-drama/ | head -5
curl -fsS http://localhost/ai-short-drama/ | grep -o '<title>[^<]*' | head -1
curl -s -o /dev/null -w '%{http_code}\n' http://localhost/ai-short-drama/no-such-page   # 404
curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' http://localhost/            # 302 -> /ai-short-drama/
```

### 7.2 上线到 `https://package.erik.xyz/ai-short-drama/`

由外层反向代理（Nginx/Caddy）终止 TLS，并把 `/ai-short-drama/` 透传给容器（容器自身已按子路径提供资源，无需改写 HTML）：

```nginx
server {
    listen 443 ssl http2;
    server_name package.erik.xyz;

    # ssl_certificate     /etc/ssl/.../fullchain.pem;
    # ssl_certificate_key /etc/ssl/.../privkey.pem;

    # 外层可再启用 brotli（如已编译模块）
    # brotli on; brotli_types text/css application/javascript image/svg+xml application/xml;

    location /ai-short-drama/ {
        proxy_pass http://127.0.0.1:80;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    location = /ai-short-drama {
        return 301 /ai-short-drama/;
    }
}
```

- 缓存策略：HTML ≤ 5 分钟（发布后及时刷新/CDN 清理），`assets/` 7 天；gzip 已在容器内开启（外层可加 brotli）。
- 性能目标：本机回环反代 + keepalive，静态页 <10 KB gzip 后首字节目标 **<10ms TTFB**；上线后用 `curl -w 'ttfb=%{time_starttransfer}\n'` 与 `site/tools/check_site.py --http` 校验。
- 容器只需 80 端口（不跑 TLS），由外层 443 统一证书管理。

---

## 8. 故障排查

| 现象 | 原因与处理 |
|------|-----------|
| `docker pull` 超时 / `i/o timeout` | Docker Hub 网络受限。配置 `/etc/docker/daemon.json` 的 `registry-mirrors`（见第 1 节）并 `systemctl restart docker`；或 `docker login` 后重试。`docker compose config -q` 可先校验配置。 |
| `docker build` 在 `apt-get` 或 `uv sync` 阶段过慢/失败 | 构建需访问 Debian 源与 PyPI。`fonts-noto-cjk` 体积较大，耐心等待或配置代理；可重复执行 `docker build` 利用缓存续建。国内可在 `.env` 设置 `PYPI_INDEX_URL`（见第 1 节）；`uv.lock` 固定 `files.pythonhosted.org` 地址，完全隔离内网需配置 Docker 构建代理。 |
| `Bind for 0.0.0.0:8080 failed` | 宿主 8080 被占用。在 `.env` 改 `HTTP_PORT=8088` 后重新 `up -d`。 |
| `api` 连数据库报 `prepared statement ... does not exist` / 预处理语句错误 | pgbouncer 为事务级连接池（`POOL_MODE=transaction`），SQLAlchemy + psycopg3 需禁用服务端预处理语句：引擎使用 `connect_args={"prepare_threshold": None}`（W1 数据层落地时配置）。临时验证可在 override 中把 `pgbouncer.environment.POOL_MODE` 改为 `session`（会降低连接复用）。compose 已设置 `IGNORE_STARTUP_PARAMETERS: extra_float_digits`。 |
| `minio` unhealthy | 新镜像可能不含 `curl`，compose 已依次回退 `mc ready local` / `curl` / `wget` 探测 `/minio/health/live`。看 `$DC logs minio`；若镜像损坏或拉不到，换镜像源或改用 `erikwang2013/oss`。 |
| `api` 报 S3 `SignatureDoesNotMatch` / `AccessDenied` | `S3_ACCESS_KEY`/`S3_SECRET_KEY` 与对象存储不一致：使用内置 MinIO 时二者默认回落 `MINIO_ROOT_USER`/`MINIO_ROOT_PASSWORD`，若在 `.env` 只改了其中一个请同步；使用外部 oss 时确认 access key 已在 oss 创建且桶存在。 |
| `worker-orch` / `beat` 不断退出 | 当前基线尚未实现 `app.workers.celery_app`（W1–W10 落地），属预期。可先只启动需要的服务：`$DC up -d postgres pgbouncer rabbitmq redis minio api nginx`。 |
| 挂载宿主目录后权限错误 (Permission denied) | 后端容器以 uid/gid `1000` 的 `app` 用户运行。宿主 bind mount 的目录需 `chown -R 1000:1000 <dir>`（或 `chmod` 允许 uid 1000 读写）；具名卷无需处理。 |
| `docker compose config` 插值报错 | 确认 Compose 为 v2（`docker compose version`），且 `.env` 中值不含未转义的 `$`；`S3_*` 支持嵌套默认值，旧版 compose 可能不识别。 |
| 站点 404 或样式丢失 | 确认构建上下文是仓库根（`docker build -f deploy/site/Dockerfile .`），且访问路径带 `/ai-short-drama/` 前缀；直接用 `/` 访问会被 302 到子路径。 |

---

## 9. English Summary

**What this is.** `docs/deploy/docker.md` covers the Docker Compose baseline (`deploy/compose/docker-compose.yml`), the backend image (`backend/Dockerfile`), and the static-site image (`deploy/site/Dockerfile` + `deploy/site/nginx.conf`). Today the backend exposes only `/healthz`; Celery app, business modules, alembic migrations, and seed scripts arrive with W1–W10. Until then `worker-orch`/`beat` exit on start (expected), and nginx runs a placeholder `/healthz`.

**Quick start.**

```bash
cp deploy/compose/.env.example deploy/compose/.env   # replace every change-me secret
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env up -d --build
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env ps
curl -fsS http://localhost:8080/healthz
```

Or `deploy/scripts/deploy.sh up|down|ps|logs|build|site`. Only nginx publishes a host port (`HTTP_PORT`, default 8080); data services (`postgres:18`, `pgbouncer`, `rabbitmq:4-management`, `redis:7-alpine`, `minio`) stay on the internal `data` network. Backend containers run as non-root uid/gid 1000 (`app`).

**Object storage.** The app speaks the S3 API (path-style, boto3 SigV4) and selects storage purely via `S3_ENDPOINT` / `S3_ACCESS_KEY` / `S3_SECRET_KEY` / `S3_BUCKET`. Defaults point to the bundled MinIO and fall back to `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD`. To use [erikwang2013/oss](https://github.com/erikwang2013/oss), create an access key via its admin API (`POST /api/v1/login`, then `POST /api/v1/access-keys`) or console, set the four `S3_*` variables in `.env`, and optionally drop the `minio` service via a `!reset` depends_on override (see §5.2). If official MinIO images/binaries are unreachable (dl.min.io 410 as of 2026), use a registry mirror or switch to oss. `S3_PUBLIC_ORIGIN` and `S3_PRESIGN_MODE=post|put` are planned with the W4 media module.

**Operations.** Migrations (planned): `docker compose ... run --rm api uv run alembic upgrade head` (image sets `UV_NO_DEV=1`, so `uv run` works offline). Seeds (planned): `... run --rm api python scripts/seed_models.py` and `scripts/seed_demo.py`. Scale workers with `up -d --scale worker-orch=2`; keep `beat` at one instance. Back up with `pg_dump --format=custom` inside the `postgres` container and `mc mirror` (or `aws s3 sync`) for object storage. `down -v` irreversibly deletes all named volumes.

**Static site.** Build from the repo root: `docker build -f deploy/site/Dockerfile -t ai-short-drama-site .` and run `docker run -d -p 80:80 ai-short-drama-site` (or `deploy/scripts/deploy.sh site`, port 8081). The image serves `site/` under `/ai-short-drama/`, redirects `/` to it, uses `404.html` / `en/404.html` as error pages, enables gzip, caches `assets/` for 7 days and HTML for 5 minutes. Put it behind a TLS-terminating reverse proxy for `https://package.erik.xyz/ai-short-drama/`.

**Troubleshooting highlights.** Mirror Docker Hub in `/etc/docker/daemon.json`; change `HTTP_PORT` on 8080 conflicts; pgbouncer uses transaction pooling, so psycopg3 must set `prepare_threshold=None` (planned W1); MinIO healthcheck falls back across `mc`/`curl`/`wget`; bind-mounted directories must be writable by uid 1000.
