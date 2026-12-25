# 功能与安全补充清单（PM 评审）

> 状态：P0 项已合入基线文档（`schema.sql` 36 表 + RLS、`api.md`、`celery-tasks.md`、`plan.md` 10 周排期、`mode-config.md`）；P1/P2 保留在此作为 backlog。
>
> 基于 `docs/plan.md`、`schema.sql`、`api.md`、`celery-tasks.md`、`mode-config.md` 评审。
> 排序原则：**P0 = 上线前硬门禁（必须进 MVP）**，P1 = Phase 2，P2 = Phase 3。
> 结论：主链路、状态机、成本模型是完整的；缺口集中在 4 块 —— 合规门禁、账号与租户安全基线、上传/生成滥用防护、协作通知。建议 MVP 8 → 9 周，新增 1 周安全合规专项。

## 1. P0 功能补充（上线前必须）

| # | 功能 | 为什么（不做的后果） | 落点 |
|---|---|---|---|
| F1 | **内容安全审核门禁**：输入（剧本/分镜文本、参考图）与输出（关键帧/视频/配音/成片）都过审核 + 敏感词；不通过阻断并转人工复核队列 | 国内上线硬要求；成片带违规内容交付给客户 = 事故 | 新增 `moderation_record`；pipeline 在生成后、render 前各设一道 gate |
| F2 | **AI 生成内容标识**：导出 MP4 显式标识（片头/角标可配置）+ 文件元数据隐式标识（工具、内容编号）；每个产物可回溯到 task | 生成式 AI 内容标识是法规要求，且平台审核要看 | `render_job.params` + FFmpeg 水印 + mp4 metadata；`generation_task` 已可回溯 |
| F3 | **授权与版权留痕**：角色/声音/参考图登记授权类型（肖像/声音/版权）、授权文件、有效期、授权方；无授权禁止真人脸/声音克隆 | 短剧真实人脸、配音克隆侵权风险最高，B 端客户会查 | 新增 `asset_consent`；绑定时校验有效授权 |
| F4 | **竖屏优先的导出预设**：9:16 1080×1920 默认；平台预设（分辨率/码率/帧率）、字幕样式、封面、片头片尾 | 短剧主战场是竖屏；当前 seed 的 `1280x720` 是横屏，需改 | 已改 seed；`render_job.params` 增加 preset；新增 `GET /render-presets` |
| F5 | **成本预估与预算告警**：发起生成前返回预估 credits 并要求确认（企业可关）；80%/100% 预算告警；成本看板加「待花预估」 | 用户对扣费无预期 = 投诉/流失；预算只有阻断没有预警太晚 | `POST /shots/{id}/generate/estimate` 或统一 `GET /pricing/estimate`；通知中心 |
| F6 | **任务/审片通知**：站内 + 邮件（任务失败/完成、待审、被驳回、预算告警） | MCN 批量跑完没人知道 = 流程断点 | 新增 `notification` 表 + 邮件 worker |
| F7 | **审片批注**：镜头级评论 + 时间点批注（timecode）、驳回原因必填、驳回自动通知 | 只有通过/驳回两个按钮，返工沟通全靠线下 | 新增 `shot_comment`；review reject 加 reason_code（Phase 2 做帧级标注） |
| F8 | **账号闭环**：邮箱验证、找回密码（一次性 token）、登录失败限流、邀请链接过期、登出/设备会话 | 没有找回密码就无法真实运营 | `user_session` + 重置 token；`app_user` 补字段 |
| F9 | **软删除与回收站**：项目/剧集/场景/镜头/资产删除改 `deleted_at`，可恢复，定时物理清理 | 现在是 `ON DELETE CASCADE`，误删项目 = 全丢 | 相关表加 `deleted_at`；列表默认过滤 |
| F10 | **最小运营后台**：查租户/用户、任务排障（重投/取消）、审核失败队列、模型路由与消费熔断开关 | 出问题只能连数据库，无法值班 | admin 路由 + 权限；不必做完整 BI |

## 2. P0 安全基线（上线前必须）

### 2.1 认证与会话
- 密码 Argon2id + 强度策略；登录失败限流/锁定 + 验证码。
- JWT access 15 min；refresh 轮换 + 重用检测（检测到重用则整族吊销）；改密/登出/禁用即撤销。
- 邮箱验证、一次性重置 token（短 TTL、单次使用）。
- 敏感操作（改邮箱/改密/删租户/转移 owner）二次验证。
- Cookie 模式必须 HttpOnly + Secure + SameSite + CSRF token（推荐 access 放内存、refresh 放 HttpOnly Cookie）。
- 管理员 2FA（P0 末/P1 初，运营后台开放前必须）。

### 2.2 租户隔离与授权（最高风险）
- `tenant_id` 只来自认证上下文（`X-Tenant-Id` 必须校验成员关系），不信任 body 里的 tenant 字段。
- service / repository 层统一注入租户过滤，deny by default；每个 `{id}` 端点做对象级授权（项目成员/角色）。
- 角色变更走权限矩阵，禁止自我提权；至少保留一个 owner；owner 转移需二次验证。
- **PostgreSQL RLS 作为第二道防线，MVP 就建**（原计划 Phase 3 再评估太晚）：关键表 `enable row level security`，事务内 `SET LOCAL app.tenant_id`。
- 跨租户自动化测试：每个资源至少 1 条「用 B 租户 token 访问 A 租户资源必须 404」用例，进 CI。
- MinIO key 服务端生成且带 `tenants/{tid}/` 前缀；预签名 URL 鉴权后短 TTL 签发；桶私有、禁 list。
- Redis key / Celery task payload 必须带 `tenant_id`，worker 内复核。
- 管理接口独立前缀 + 独立权限 + MFA（企业私有化再加 IP 白名单）。
- 防 mass assignment：Pydantic 白名单，`status`、`current_version_id`、`tenant_id`、`created_by` 不可由客户端写。

### 2.3 上传与文件
- 预签名用 POST policy：限定 content-type 白名单、最大 size、key 服务端生成。
- 确认上传时校验 magic bytes、像素/时长上限（防解压炸弹）、拒绝 SVG/HTML。
- 上传异步病毒扫描（ClamAV），未扫完不可用于生成/下载。
- 图片重编码去 EXIF；文件名只展示不当路径用。
- 服务端拉取供应商结果 URL：域名白名单 + 禁内网地址（SSRF）。

### 2.4 API 与前端
- 全局限流（IP）+ 用户/租户级限流（生成接口单独更严），429 + Retry-After。
- 请求体大小上限、分页上限、字段长度上限。
- CORS 白名单；CSP、HSTS、X-Content-Type-Options、Referrer-Policy；TLS 1.2+。
- 生产环境不返回堆栈；统一 `error_code` + `request_id`；日志脱敏（token、密码、签名 URL、prompt 中的 PII）。
- 幂等键按租户隔离，重放不产生二次扣费。
- 前端：Vue 自动转义，禁 `v-html`；文件预览放独立 origin/沙箱。

### 2.5 AI 特有安全与合规
- **Prompt injection**：剧本/分镜文本作为数据，指令与内容分离；LLM 输出严格 JSON Schema 校验；LLM 不给工具、无外网、无密钥。
- **生成滥用拦截**：违禁题材、真人明星脸、未成年人、NSFW —— 输入 + 输出双向拦截；声音克隆必须关联有效 `asset_consent`。
- **供应商管理**：API Key 进密钥管理（env/KMS，可轮换，不入库不入 repo）；优先选支持关闭训练留存/签 DPA 的供应商；供应商限流/故障熔断 + 全局 kill switch。
- **审计（只追加）**：登录/失败登录、权限变更、审批、重跑、导出下载、计费调整、模型路由、数据删除全记 `audit_log`；补 `request_id`、`user_agent`；无删除/修改 API，定期归档；企业版可导出。
- **计费安全**：价格只由服务端算；余额更新行锁/原子；`credit_ledger` 对 `(task_id, kind='consume')` 唯一，防重复扣费；退款/调整需 producer+ 权限 + 审计；免费额度防刷（验证 + 限流 + IP/设备信号 + 每日上限）。
- **数据与备份**：DB / 对象存储静态加密，传输 TLS；备份加密 + 定期恢复演练；PG/Redis/MinIO 不暴露公网；数据库最小权限账号；密钥轮换。
- **个人信息合规**：隐私政策、数据导出/删除接口、保留期策略、日志 PII 最小化、境内存储；企业版支持保留期配置。
- **供应链与运行环境**：依赖漏洞扫描（pip-audit / npm audit）、镜像扫描、容器非 root、CI 禁硬编码密钥。
- **监控告警**：登录暴增、跨租户 404 异常、消费异常、队列积压、stale 任务、预算触顶。
- 对企业客户开放前做一次渗透测试/安全自查报告。

## 3. P1 功能补充（Phase 2）

- **对口型 Lip-sync**：TTS/对白 → 口型同步。AI 短剧的核心质量项，建议尽早排。
- **音乐/音效/BGM 库 + 响度归一**、转场/空镜生成。
- 审片增强：帧级标注、@提醒、指派负责人、审片超时提醒、转交/代理。
- 分镜表导入导出（CSV/Excel）、剧本多格式（docx/txt）、结构化结果自动匹配已有资产。
- 版本对比（并排/差异视图）、版本备注（已有回滚 API）。
- 资产生成（定妆三视图、场景布局图）+ 资产审核状态 + 标签/搜索/批量上传。
- 模板/风格包/角色包（C 端复用）、镜头语言预设库。
- 通知中心（站内 + 邮件 + Webhook，Webhook 需签名校验）、任务中心。
- 项目复制/归档/导出、账号数据导出、2FA、手机号/微信登录、会话管理。
- 数据埋点与漏斗看板、运营后台（套餐/配额/租户/模型路由/成本熔断）。
- 支付/订阅/发票、优惠/试用/推荐（按商业化节奏）。
- 多语种配音/字幕（出海可选）。

## 4. P2 功能补充（Phase 3 / 企业）

- SSO（OIDC/SAML）、SCIM、多级审批（会签/或签/代理）、审批 SLA。
- Open API（API Key 哈希存储、scope、配额、轮换）、Webhook、IP allowlist。
- 私有化安全基线：KMS、离线 license、备份恢复、审计、镜像签名、升级通道。
- 合规文档：DPA、隐私政策附件、等保/渗透报告、SLA 监控。
- 部门/组织预算、结算对账、数据保留策略。

## 5. 对现有文档的具体增量

### 5.1 DDL 增量（schema.sql）

```sql
-- 软删除
alter table project add column deleted_at timestamptz;
alter table episode add column deleted_at timestamptz;
alter table scene   add column deleted_at timestamptz;
alter table shot    add column deleted_at timestamptz;
alter table asset   add column deleted_at timestamptz;

-- 账号字段
alter table app_user
  add column email_verified_at  timestamptz,
  add column phone              text,
  add column phone_verified_at  timestamptz,
  add column password_changed_at timestamptz,
  add column mfa_enabled        boolean not null default false;

-- 会话（refresh 轮换 + 重用检测 + 设备列表）
create table user_session (
  id                  uuid primary key default gen_random_uuid(),
  user_id             uuid not null references app_user(id) on delete cascade,
  refresh_token_hash  text not null,
  user_agent          text,
  ip                  inet,
  expires_at          timestamptz not null,
  revoked_at          timestamptz,
  replaced_by         uuid references user_session(id) on delete set null,
  created_at          timestamptz not null default now()
);
create index user_session_user_idx on user_session (user_id) where revoked_at is null;

-- 内容审核记录（输入 + 输出 + 人工复核队列）
create table moderation_record (
  id           uuid primary key default gen_random_uuid(),
  tenant_id    uuid not null references tenant(id) on delete cascade,
  project_id   uuid references project(id) on delete set null,
  target_type  text not null check (target_type in ('script','storyboard','asset_image','shot_output','render')),
  target_id    uuid not null,
  direction    text not null check (direction in ('input','output')),
  provider     text,
  status       text not null default 'pending'
               check (status in ('pending','passed','blocked','manual_review')),
  categories   jsonb not null default '[]',   -- [{label, score}]
  raw          jsonb not null default '{}',
  reviewed_by  uuid references app_user(id),
  review_note  text,
  created_at   timestamptz not null default now()
);
create index moderation_record_queue_idx on moderation_record (tenant_id, status, created_at);

-- 授权/版权留痕
create table asset_consent (
  id                    uuid primary key default gen_random_uuid(),
  tenant_id             uuid not null references tenant(id) on delete cascade,
  asset_id              uuid not null references asset(id) on delete cascade,
  consent_type          text not null check (consent_type in ('likeness','voice','copyright')),
  subject_name          text,
  document_storage_key  text,
  status                text not null default 'valid' check (status in ('valid','expired','revoked')),
  expires_at            date,
  note                  text,
  created_by            uuid references app_user(id),
  created_at            timestamptz not null default now()
);

-- 站内通知
create table notification (
  id          uuid primary key default gen_random_uuid(),
  tenant_id   uuid not null references tenant(id) on delete cascade,
  user_id     uuid not null references app_user(id) on delete cascade,
  kind        text not null,      -- task_failed / task_succeeded / review_pending / review_rejected / budget_alert
  payload     jsonb not null default '{}',
  read_at     timestamptz,
  created_at  timestamptz not null default now()
);
create index notification_user_idx on notification (user_id, read_at, created_at desc);

-- 扣费幂等
create unique index credit_ledger_task_consume_uq
  on credit_ledger (task_id) where kind = 'consume' and task_id is not null;

-- 审计补字段
alter table audit_log
  add column request_id text,
  add column user_agent text;

-- 租户隔离第二道防线（RLS）：事务内 SET LOCAL app.tenant_id = :tenant_id
alter table shot enable row level security;
create policy shot_tenant_isolation on shot
  using (tenant_id = current_setting('app.tenant_id', true)::uuid);
-- 其余带 tenant_id 的表同模式
```

### 5.2 API 增量（api.md）

- Auth：`POST /auth/verify-email`、`POST /auth/forgot-password`、`POST /auth/reset-password`、`POST /auth/logout`、`GET /auth/sessions`、`DELETE /auth/sessions/{id}`
- 估费：`GET /pricing/estimate?shot_id=&kind=`（返回 credits + 是否超预算）
- 审核：`GET /moderation/queue`、`POST /moderation/{id}/review {decision}`
- 授权：`GET/POST /assets/{id}/consents`、`PATCH /assets/{id}/consents/{cid}`
- 通知：`GET /notifications`、`POST /notifications/{id}/read`、`PATCH /me/notification-settings`
- 评论：`GET/POST /shots/{id}/comments`、`PATCH/DELETE /comments/{id}`（Phase 2）
- 上传：`POST /uploads/presign` 改 POST policy；`POST /uploads/complete` 返回扫描状态
- 渲染预设：`GET /render-presets`；`POST /episodes/{id}/render` 支持 `{preset, ai_label:{visible, metadata}}`
- 回收站：`GET /trash`、`POST /{resource}/{id}/restore`；删除均软删

### 5.3 排期影响（plan.md §6）

- **建议 8 → 9 周**，新增第 9 周或拆 W7：合规与安全专项。
  - W1：账号闭环 + 安全头/限流骨架 + 审计基础
  - W3：上传安全（presign policy、magic bytes、EXIF、扫描）
  - W4：输出审核接入 + 竖屏预设
  - W5：成本预估 + 预算告警
  - W6：渲染加 AI 标识/水印、审核门禁、通知、批注
  - 新增 W9：RLS + 跨租户测试套件 + 上传攻击用例 + 备份恢复演练 + 安全自查/扫描 + 合规检查
- 若必须 8 周：砍 P1 项（时间点批注、软删除、运营后台），**F1–F4 与 §2 安全基线不能砍**。

## 6. 上线前验收清单（功能 + 安全）

- [ ] 跨租户 IDOR 测试全绿（每个资源至少 1 条用例）
- [ ] 上传恶意文件（伪装图片 / 超大 / zip bomb / SVG XSS）被拒
- [ ] 生成接口限流 + 预算 + 余额并发扣费无超扣（并发 20 压测）
- [ ] 审核拦截用例：输入违规文本 / 输出违规图 → 阻断且留痕
- [ ] 导出成片含显式 + 隐式 AI 标识
- [ ] 备份恢复演练：PG + MinIO 恢复到新环境可用
- [ ] 日志抽查无 token / 密码 / 签名 URL 明文
- [ ] 登录暴增 / 跨租户 404 异常 / 消费异常告警可触发
- [ ] 30 镜头竖屏（9:16）单集跑通并导出
- [ ] 真人参考图/声音克隆无授权记录时被拒绝

## 7. 明确不做（防范围蔓延）

在线剪辑时间线、模型训练、多 Agent 自由对话、自建 CDN、完整 IM 聊天、素材交易市场、财务 ERP/发票系统（MVP 阶段）、自建审核模型（先用供应商 + 规则）。
