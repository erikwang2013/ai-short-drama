# ADR-0001 任务队列与长任务模型

- 状态：已接受（2026-12-25）
- 关联：`docs/celery-tasks.md`、`docs/schema.sql`、`docs/architecture-review.md` A1/A2

## 决策

- Celery broker 用 **RabbitMQ**；Redis 只做缓存、限流、SSE pub/sub、信号量、分布式锁（开认证、不暴露公网）。
- 视频生成改为**两段式**：`video.submit`（拿 `provider_job_id` 即返回）→ `providers.poll_jobs`（beat 每 10s 扫 `next_poll_at`，Redis 锁单实例）→ `video.finalize`（下载/审核/写版本/结算）。支持 webhook 的 provider 优先回调（验签）。
- 图片 / TTS 单次 ≤60s，保持在一个 worker 任务内同步调用。
- `generation_task` 增加 `provider_job_id / next_poll_at / deadline_at / provider_raw_key`；`ProviderAdapter` 增加 `capabilities / submit_video / poll / fetch / cancel`。

## 为什么

- 在任务里 sleep 轮询 25 分钟会占死 worker 并发槽（4 并发只能跑 4 条视频），崩溃/发版丢进度，无法取消与超时控制。
- Redis 作 broker 在 `allkeys-lru` 淘汰、AOF 关闭、`visibility_timeout` 过短时可能丢任务或重复投递长任务。
- 若临时只能用 Redis broker：独立实例 + `noeviction` + AOF + `visibility_timeout` > 最长任务。

## 后果

- 部署多一个 RabbitMQ 服务；beat 增加 `providers.poll_jobs`；reaper 处理 `deadline_at` 超时并释放 hold。
- 任务状态机不变（`video_generating → video_ready` 由 `video.finalize` 触发）。
