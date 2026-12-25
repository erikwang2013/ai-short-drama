# ADR-0005 可观测性与部署拓扑

- 状态：已接受（2026-12-25）
- 关联：`docs/plan.md` §6/§8、`docs/architecture-review.md` §2/§3

## 决策

- 日志：structlog JSON；`request_id` / `trace_id` 从 HTTP 写入 Celery headers，worker 日志继承；敏感字段脱敏。
- 指标与追踪：OpenTelemetry（FastAPI / SQLAlchemy / Celery / httpx）+ Prometheus + Grafana；错误聚合用 Sentry。
- 关键指标与告警：队列深度、任务时长与失败率、provider 延迟/错误率、hold/consume、SSE 连接数、DB 连接池、登录暴增、跨租户 404 异常、队列积压、预算触顶。
- 部署：Docker Compose 起步，网络三分（edge: nginx/media-gateway；app: api/worker-*/beat；data: postgres/rabbitmq/redis/minio，仅内网）；worker 按队列分容器并设 CPU/内存/时间限额；beat 单实例（leader 锁）。
- 备份与恢复：PG 用 pgBackRest/WAL-G 做 PITR；MinIO 版本化 + restic 备份；每周恢复演练。
- 密钥：pydantic-settings 读 env；compose 用 SOPS/age 加密；provider API key 可轮换；CI 加 gitleaks。

## 为什么

- 异步流水线出问题必须能按 request_id 串起 API → task → provider 调用 → 结算。
- 单机 compose 是 MVP 交付形态，但网络分段与备份决定私有化是否可用。

## 后果

- W1 建 compose 与日志中间件；W9 前补齐指标/告警；后续 K8s 只替换编排层。
