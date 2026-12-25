# ADR-0003 数据层：PostgreSQL 18 + UUIDv7 + 计价与并发约束

- 状态：已接受（2026-12-25）
- 关联：`docs/schema.sql`、`docs/architecture-review.md` A4/A5

## 决策

- 数据库 **PostgreSQL 18+**；业务表主键 `uuid default uuidv7()`（时间有序）；流水表保持 `bigserial`。若环境只能 PG16/17：应用层生成 UUIDv7/ULID，或临时退回 `gen_random_uuid()`。
- 新增 `model_price` 表（provider/model/kind/unit/unit_price/credit_rate/currency/effective_from）：估费、`credit_hold`、成本对账、毛利共用；`cost_amount numeric(18,6)`。
- `shot` 的 `character_ids/prop_ids/costume_ids/ref_image_ids` 加 GIN 索引。
- 部分唯一索引 `generation_task_one_active_uq (shot_id, kind) WHERE status IN ('queued','running')`：同镜头同阶段同时只允许一个活跃任务，冲突 409 `TASK_ALREADY_ACTIVE`。
- `shot_version` / `asset_version` 的 `version_no` 在父行 `SELECT ... FOR UPDATE` 锁内取号。
- RLS 连接三分：app（非 owner、RLS 生效、事务内 `SET LOCAL app.tenant_id`）、platform（BYPASSRLS，仅 `/admin/*` + break-glass）、migration；PgBouncer transaction pool；RLS 策略写进 Alembic 迁移。

## 为什么

- UUIDv4 随机写入导致高写入表 B-tree 页分裂与索引膨胀。
- 成本按 token/秒计价，2 位小数不够；单价写死在代码里会让估费/预扣/对账漂移。
- 数组引用查询（删资产/换版 affected_shots）无索引会全表扫；并发重复发起会写两次版本、重复扣费。

## 后果

- DDL 默认改用 `uuidv7()`（PG18）；部署文档标注版本要求。
- 创建任务/版本号的并发路径必须处理唯一冲突与行锁。
