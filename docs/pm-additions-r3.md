# 第三轮 PM 评审补充（去重后）

> 状态：P0（T1–T6）已合入基线文档（`schema.sql` 36 表 + RLS、`api.md`、`celery-tasks.md`、`plan.md` 10 周、`mode-config.md`）；P1/P2 为 backlog。建议就此冻结范围。
>
> 范围：只列前两轮与基线文档**没有覆盖**的项。
> 结论：**收益已明显递减**。建议只合入 P0 的前 3 项（计费预扣、权限即时生效、CI 安全门禁），其余进 backlog，**停止扩范围、开始排期写代码**。

## 1. P0（建议合入，均为修漏洞/防资损）

| # | 项 | 为什么（不做的后果） | 落点 |
|---|---|---|---|
| T1 | **计费预扣（credit hold）**：入队时在事务内锁定 `billing_account`、校验 available（余额 − 已 hold − 预算已占）后写 `credit_hold`；成功结算扣款，失败/取消释放 | 现在只在入队前检查、成功才扣。并发 10 个任务同时通过检查 → 余额/预算被超扣（TOCTOU） | 新增 `credit_hold` 表；`GET /billing/summary` 返回 balance / held / available；预算校验把 held 算进去 |
| T2 | **权限变更即时生效**：成员被移除、降权、租户冻结时，自增该用户的 `app_user.auth_version`，旧 access token 立即 401；refresh 时重新校验成员关系与角色 | 现在角色在 token/session 里可存活 15 分钟，被移除的成员还能继续操作 | auth service 钩子 + 验收用例；无需新表 |
| T3 | **安全基线进 CI 门禁**（而不是 W8 一次性检查）：角色 × 端点权限矩阵测试、跨租户 404 套件、RLS 连接池上下文泄漏测试（复用连接 + 异常回滚后确认 `SET LOCAL` 不残留）、限流/幂等/预扣并发测试、上传攻击用例（夜间） | 一次性检查过两周就退化；RLS 在连接池复用下最容易漏 | CI pipeline + 测试目录；PR 必跑核心集，夜间跑全量 |
| T4 | **Idempotency-Key 语义收口**：保存请求体 hash；同 key 不同 payload 返回 409 `IDEMPOTENCY_CONFLICT`，只有同 payload 才返回旧任务 | 客户端复用 key 或撞 key 时，静默返回不相关的旧任务 | `generation_task.idempotency_hash` + API 校验 |
| T5 | **存储生命周期与配额核算**：生成产物（关键帧/视频/音频/版本文件）也计入 `storage_bytes`；保留最近 N 版；失败/取消产物 TTL（7 天）；孤儿对象清理；旧版本冷归档 | 现在只算上传、不算生成产物，配额失真；对象存储无界增长 | quota 统计纳入产物；beat 增加 `storage.lifecycle_cleanup`；写入 plan.limits |
| T6 | **整集预检（preflight）**：一键生成 / 渲染前返回 blockers（缺资产/缺授权/未审核/缺视频/超预算）+ `estimated_credits` + available | 现在跑到一半才 409，用户白等；批量生成浪费队列 | `POST /episodes/{id}/preflight {action}`；纯读，无副作用 |

## 2. P1（Phase 2 补）

- **订阅生命周期状态机**：trial → active → past_due（宽限期）→ canceled / expired；降级超配额只读宽限（不删数据）；过期后数据保留期与删除；`subscription` 补 `canceled_at`、`grace_until`；credits 有效期/结转/赠送额度规则写明。
- **商业规则明细**：月度 credits 是否结转、promo credits 优先级、退款/调整审批权限、失败不扣费的对账口径。
- **登录安全通知**：新设备登录/改密邮件提醒、用户可见登录历史（读 audit_log）；2FA 恢复码与管理员双人重置流程。
- **上传按用途限制**：`purpose` 对应类型/大小白名单（asset_ref 仅图片/音频、license_doc 仅 PDF/图片、字体白名单服务端维护）；拒绝归档包。
- **字体/音乐/音效授权**：`asset_type` 扩展 `audio`/`music`/`font` 并带 license 字段；导出只用白名单商用字体（字体侵权是高发投诉点）；音乐/音效同 asset_consent(copyright)。
- **剧本 docx / 表格导入安全**：docx/xlsx 是 zip + XML —— 禁 XXE/外部实体、限解压后大小与条目数（防 zip bomb），解析在独立 worker。
- **运维基线**：明确 RPO/RTO，PG PITR（WAL 归档）+ MinIO 版本化；CI 与生产环境隔离（prod 密钥只在部署环境）、制品签名/镜像 digest 锁定。
- **成员移除的项目/资产交接**：移除成员前要求转移其负责项目、`created_by` 处理规则；提示未完成审片。
- **误杀申诉与双人复核**：审核 blocked 的人工复核支持申诉；高风险内容（真人脸/声音克隆）人工放行需双人复核，记审计。
- **项目级导出/导入**（项目 JSON + 资产包），用于备份与迁移。

## 3. P2 / P3

- 部门/项目群层级（企业真的需要多级组织时再拆，现在 `tenant + project_member` 够用）。
- Prompt / 模型版本管理：prompt 模板版本表、按租户灰度、回滚（与 golden set 配套）。
- 发布开关体系：全局 kill switch + 租户白名单灰度（现有 circuit breaker 之上）。
- 合规控制项映射（等保/内审清单）、事件响应、DPIA 等文档化工作。
- Provider 回调（webhook）签名校验 + 重放保护（走 adapter 轮询则暂不需要）。
- 共享队列的租户公平性/企业优先队列（按套餐优先级）。

## 4. 对现有文档的增量（若合入）

### 4.1 DDL

```sql
-- 计费预扣：入队时占用，成功结算，失败/取消释放
create table credit_hold (
  id          uuid primary key default gen_random_uuid(),
  tenant_id   uuid not null references tenant(id) on delete cascade,
  project_id  uuid references project(id) on delete set null,
  episode_id  uuid references episode(id) on delete set null,
  shot_id     uuid references shot(id) on delete set null,
  task_id     uuid not null references generation_task(id) on delete cascade,
  amount      numeric(14,2) not null check (amount > 0),
  status      text not null default 'held' check (status in ('held','settled','released')),
  created_at  timestamptz not null default now(),
  closed_at   timestamptz
);
create unique index credit_hold_task_held_uq on credit_hold (task_id) where status = 'held';
create index credit_hold_tenant_idx on credit_hold (tenant_id) where status = 'held';

-- 幂等请求指纹
alter table generation_task add column idempotency_hash text;

-- P1：订阅生命周期
alter table subscription
  add column canceled_at timestamptz,
  add column grace_until timestamptz;

-- RLS
alter table credit_hold enable row level security;
create policy tenant_isolation on credit_hold using (tenant_id = app_tenant_id());
```

### 4.2 API

- `GET /billing/summary` 增加 `balance / held / available`；`GET /pricing/estimate` 的 `budget_remaining` 扣掉 held
- `POST /episodes/{id}/preflight {action: generate|render}` → `{blockers[], warnings[], estimated_credits, available_credits}`
- 幂等冲突：同 `Idempotency-Key` 不同 payload → 409 `IDEMPOTENCY_CONFLICT`
- 状态码补充：`409 IDEMPOTENCY_CONFLICT`；`402/409 INSUFFICIENT_AVAILABLE_CREDITS`

### 4.3 排期

- T1–T6 约 3–5 人天：T1/T4 进 W5（账本/估费同周），T2/T3 进 W1 与 W8，T5 进 W3/W7，T6 进 W6。
- 9 周仍可容纳，但 W9 buffer 归零；**推荐直接按 10 周排**。

## 5. 验收清单补充

- [ ] 并发 20 个任务同时发起：available 不足时只有可负担的任务入队，余额/预算不被超扣
- [ ] 任务失败/取消后 hold 释放，available 恢复；成功时 hold 与 consume 同事务
- [ ] 移除成员/降权后，该用户旧 access token 立即 401；refresh 后无权限
- [ ] 连接池复用 + 事务异常回滚后，下个租户请求看不到上一个租户数据（RLS 泄漏测试）
- [ ] 同 Idempotency-Key 不同 payload → 409；同 payload → 同一 task
- [ ] 生成产物计入存储配额；超配额后 presign 与生成都被拒；生命周期清理后对象与配额一致
- [ ] 整集 preflight 能提前列出所有 blocker 与预估费用
