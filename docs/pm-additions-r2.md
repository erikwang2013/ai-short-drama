# 第二轮 PM 评审补充（去重后）

> 状态：P0 项已合入基线文档（`schema.sql` 36 表 + RLS、`api.md`、`celery-tasks.md`、`plan.md` 10 周排期、`mode-config.md`）；P1/P2 保留在此作为 backlog。
>
> 范围：只列第一轮 `pm-additions.md` 与基线文档**没有覆盖**的项。
> 结论：已没有大块缺失；剩下的是「生产正确性 + 多人协作安全」的细节和「运行期安全」收尾。
> 第二轮 P0 多为小改动（不改架构），建议直接并入现有 9 周排期（W4/W6/W8 各加 0.5–1 天），不单独加周；若要保留 buffer 则 10 周。

## 0. 项目管理补充（流程）

- **种子客户试点**：W7 起找 1 家 MCN 真实跑 1 集 30 镜头，每周给反馈；W8 结束做 go/no-go。
- **范围冻结**：W6 末冻结 MVP 需求，之后只修 P0，新需求进 Phase 2 backlog。
- **每周演示**：周五演示当周可运行结果，不接受「下周就好了」。
- **验收用例先行**：W1 把第 6 节清单写成可执行用例（手动/自动），W8 逐项打勾。
- **变更控制**：任何新增需求必须写明「替换掉哪个已排期项」，否则不接。
- **容量基线**：W7 记录 30 镜头单集的 provider 耗时、费用、存储占用，作为定价与并发配额依据。

## 1. P0 功能补充（上线前）

| # | 项 | 为什么（不做的后果） | 落点 |
|---|---|---|---|
| R1 | **对白说话人结构化**：`shot.dialogue` 是纯文本，无法区分谁在说话 | 多角色 TTS 用错音色、字幕无法按人拆分、Lip-sync 无对白对象 | 新增 `shot_dialogue` 表（order_no / character_id / voice_id / text / emotion）；TTS 按行生成；`shot.dialogue` 降级为展示拼接 |
| R2 | **任务输入快照（不可变）**：创建任务时冻结 prompt、负向词、参考图 `asset_version` id 列表、params | 排队期间资产换版/镜头被改，产出与请求不一致，无法复现 | `generation_task.input_snapshot jsonb`；worker 只读快照，不读实时 shot/asset |
| R3 | **渲染输入快照**：render_job 创建时记录 `shot_version_ids[]` | 渲染进行中编辑镜头，成片混入未审版本；无法追溯成片来源 | `render_job.shot_versions jsonb`；render 只渲染快照里的版本 |
| R4 | **镜头编辑乐观锁**：`shot.rev` 自增，PATCH 带 `If-Match`/rev | 多人同时编辑静默覆盖，审片意见对不上版本 | 冲突返回 409 `STALE_WRITE`；前端提示刷新 |
| R5 | **资产引用保护**：被 shot 引用的资产禁止直接删除；切换 current_version 时返回受影响镜头列表 | 删资产导致镜头参考图悬空；换角色服装后旧镜头不知情 | `GET /assets/{id}/references`；删除前 409 `ASSET_IN_USE`；版本切换返回 `affected_shots`（批量提示重跑 P1） |
| R6 | **配额执行落到入口**：presign 校验 `plan.limits.storage_gb` 与单文件上限；租户 queued+running 任务数上限；剧本字符数上限、`max_shots_per_episode` 落 API | 配额只写在表里不执行 = 被刷爆成本/队列 | 在 presign、创建任务、导入剧本、分镜生成 4 个入口做校验，超限 409 |
| R7 | **新手可出片**：注册后 seed 一个示例项目（1 集 3 场景 6 镜头 + 预置风格/角色资产 + 低成本默认模型）与新手清单 | 新租户空台，首次出片时间无限拉长，留存差 | seed 脚本 + 预置资产；`/quick/templates` P1 复用 |
| R8 | **资产标签与引用统计**：`asset.tags text[]` + 引用次数展示 | 资产上百后只能靠名字搜，MCN 无法管理 | 列表 `?tag=`；详情返回 `usage_count` |

## 2. P0 安全补充（低成本高收益，上线前）

| # | 项 | 为什么 | 落点 |
|---|---|---|---|
| S1 | **Celery 只允许 JSON**：`task_serializer='json'`, `accept_content=['json']`，禁用 pickle；Redis 开认证、不暴露公网 | Redis 被污染 = 反序列化 RCE | celery 配置 + compose 网络隔离 + Redis `requirepass`/ACL |
| S2 | **FFmpeg 沙箱**：固定版本、容器无网络、`-protocol_whitelist file,pipe`、CPU/内存/时间上限；图片库限制像素上限 | 恶意视频/图片打 ffmpeg/Pillow 漏洞可打穿 render worker | render worker 独立容器 + resource limits；输入先探测再转码 |
| S3 | **token 生命周期收口**：JWT 签名密钥 `kid` 双密钥轮换；`app_user.auth_version`（改密/禁用/重置时自增，旧 access token 立即失效）；重置/验证/邀请 token 只存哈希、单次使用 | 改密后旧 token 仍可用；重置 token 需要落库但目前没有表 | 新增 `auth_token`、`tenant_invite` 表；`app_user.auth_version` |
| S4 | **账号枚举与锁号防护**：找回密码统一响应；注册响应不泄露邮箱是否存在；登录锁定改渐进延迟 + 验证码（避免恶意锁别人号）；邮件 SPF/DKIM/DMARC；链接用配置域名拼接（不信 Host 头） | 枚举用户、恶意锁号、邮件被伪造/进垃圾箱 | auth service + 邮件配置 |
| S5 | **平台管理员与租户管理员分离**：`/admin/*` 只允许平台角色；平台人员看租户数据需临时授权（break-glass）并写独立审计 | 平台运维可随意翻客户数据 = 最大内部风险 | 独立平台角色表/配置 + 审计 + 审批开关（企业版可强制） |
| S6 | **审计防篡改**：应用 DB 角色对 `audit_log` 只有 INSERT（无 UPDATE/DELETE 权限）；企业版加 hash chain；管理员操作/导出/删租户触发告警 | 审计能被应用自己改掉就失去意义 | DB 权限 + 应用层不提供删改 API + 告警 |
| S7 | **DB/缓存权限分层**：迁移 / 应用 / 只读分析三种 DB 角色；`statement_timeout`、连接上限；MinIO console 不暴露、桶私有、签名 URL TTL ≤ 10min；CI 加 gitleaks 密钥扫描 | 单角色全权限，一处注入全库沦陷；密钥进 git | compose/部署配置 + CI |
| S8 | **消费护栏与成本对账**：单租户每日消费上限 + 异常告警 + 冻结开关；任务成功/失败/取消**都**记录 provider 实际成本（cost_amount）；admin 看成本-收入毛利；缓存命中必须校验源任务审核 passed 且审核策略版本一致 | 被盗号刷爆；只记成功成本导致毛利失真；审核升级后复用旧缓存绕过 | billing service + `moderation_record.policy_version` + admin 报表 |
| S9 | **SSE 鉴权不把 access token 放 URL**：发一次性短 TTL ticket 调 `/projects/{id}/events?ticket=` | token 进访问日志/Referer 会泄漏 | 新增 `POST /projects/{id}/events/ticket` |
| S10 | **输出转义**：通知邮件模板 HTML 转义；下载响应不直接回显用户文件名（Content-Disposition 转义）；日志脱敏覆盖 provider 原始响应中的 PII | 邮件/下载 XSS、日志泄漏个人信息 | notification / download / logging |

## 3. P1（Phase 2 优先于其它）

- **多候选抽卡**：同一镜头生成 N 个候选，挑选设为当前，候选池保留对比；按套餐限 N。
- **外部审片链接**：免登录只读评片页（签名 token、过期、可选水印、限次数、访问审计、移动端适配）——MCN 给客户看片的核心场景。
- **角色/场景自动匹配**：结构化结果里的角色/地点 → 匹配已有资产或创建草稿，人工确认后落库。
- **镜头锁定**：`shot.locked`，防止重新生成/批量替换覆盖人工定稿。
- **跨场景移动镜头** + 批量绑定资产；分镜表 CSV/Excel 导入导出（**防 CSV 公式注入**：`=`/`+`/`-`/`@` 开头加前缀）。
- **音频与镜头时长对齐**：TTS 时长超出 `duration_sec` 自动延长或提示；多角色音色库/试听。
- **每镜头操作时间线**（读 audit_log）、@提及、任务指派/负责人、审片超时提醒。
- **质量回归集**：固定 10 个镜头的 golden set，改 prompt/模型后自动比对通过率。
- **运营后台增强**：credits 手动调整（带审计）、封禁/解封租户、审核词库与策略管理、供应商健康与毛利看板。
- **合规细化**：敏感个人信息**单独同意**（人脸/声音）；未成年人保护（默认禁止未成年人形象生成，需监护人同意）；用户协议/隐私政策版本确认留痕；租户数据导出/注销/保留期配置；境外模型供应商走数据出境评估。
- **CI 安全**：SAST、依赖/SBOM、CVE 修复 SLA、ZAP 基线扫描；上线后年度渗透测试。
- **体验**：工单/反馈入口 + 帮助文档 + 发布公告；剧本版本快照与差异；项目复制；增量渲染（只重渲染改动镜头）；整部剧合并导出；SRT 导出；响度/画质检查报告。

## 4. P2 / P3

- 剪映草稿/工程导出、飞书/企微通知、Webhook（必须：签名 + 重放保护 + 密钥轮换 + **SSRF 防护**：禁内网/元数据地址、禁重定向、短超时）。
- 多语言 UI/字幕、移动端全功能、离线/私有化 KMS、镜像签名与 SBOM 交付。
- 事件响应 runbook、数据泄露通知流程（PIPL 要求）、状态页、DPIA、等保、sub-processor 列表公开。
- 成本优化：按套餐档位路由、缓存命中率报表、批量折扣定价。

## 5. 对现有文档的增量

### 5.1 DDL

```sql
-- 对白行（说话人/音色维度）
create table shot_dialogue (
  id           uuid primary key default gen_random_uuid(),
  tenant_id    uuid not null references tenant(id) on delete cascade,
  shot_id      uuid not null references shot(id) on delete cascade,
  order_no     integer not null,
  character_id uuid references asset(id) on delete set null,
  voice_id     text,
  text         text not null,
  emotion      text,
  created_at   timestamptz not null default now()
);
create index shot_dialogue_shot_idx on shot_dialogue (shot_id, order_no);

-- 邮箱验证 / 重置密码 token（只存哈希）
create table auth_token (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references app_user(id) on delete cascade,
  purpose     text not null check (purpose in ('verify_email','reset_password')),
  token_hash  text not null,
  expires_at  timestamptz not null,
  used_at     timestamptz,
  created_at  timestamptz not null default now()
);
create index auth_token_user_idx on auth_token (user_id, purpose);

-- 租户邀请（只存哈希，单次使用）
create table tenant_invite (
  id           uuid primary key default gen_random_uuid(),
  tenant_id    uuid not null references tenant(id) on delete cascade,
  email        text not null,
  role         text not null check (role in ('admin','producer','editor','reviewer','viewer')),
  token_hash   text not null,
  expires_at   timestamptz not null,
  accepted_at  timestamptz,
  created_by   uuid references app_user(id),
  created_at   timestamptz not null default now()
);

-- 乐观锁 / 快照 / 策略版本
alter table app_user         add column auth_version integer not null default 1;
alter table shot             add column rev integer not null default 1;
alter table shot             add column locked boolean not null default false;
alter table asset            add column tags text[] not null default '{}';
alter table generation_task  add column input_snapshot jsonb;      -- 创建时冻结 prompt/ref 版本/params
alter table render_job       add column shot_versions jsonb not null default '[]';
alter table moderation_record add column policy_version text;

-- RLS（同现有模式）
alter table shot_dialogue enable row level security;
create policy tenant_isolation on shot_dialogue using (tenant_id = app_tenant_id());
alter table tenant_invite enable row level security;
create policy tenant_isolation on tenant_invite using (tenant_id = app_tenant_id());
```

### 5.2 API

- `GET/PUT /shots/{id}/dialogues`（或并入 shot 详情/PATCH 的 `dialogues[]`）
- `PATCH /shots/{id}` 支持 `If-Match: <rev>`；冲突 409 `STALE_WRITE`
- `POST /shots/{id}/lock`、`POST /shots/{id}/unlock`
- `GET /assets/{id}/references`；`GET /assets?tag=`
- `POST /projects/{id}/events/ticket` → SSE 用一次性 ticket
- `POST /auth/resend-verification`、邀请接受 `POST /invites/{token}/accept`
- P1：`POST /episodes/{id}/share-links` + 公开只读 `GET /share/{token}`；`POST /shots/{id}/candidates`、`POST /shots/{id}/candidates/{task_id}/select`

### 5.3 worker / 配置

- Celery：`task_serializer='json'`, `result_serializer='json'`, `accept_content=['json']`
- render worker：无网络、`-protocol_whitelist file,pipe`、CPU/内存/时间上限
- 每租户 queued+running 任务数上限；每日消费上限与冻结开关

### 5.4 排期（plan.md §6）

- 9 周不变：R1–R8、S1–S10 拆进 W4（快照/对话行/锁）、W6（渲染快照/SSE ticket）、W8（序列化/FFmpeg 沙箱/token 收口/CI gitleaks/权限分层/审计防篡改）。预计 +4–6 人天，吃掉 W9 buffer；若不留 buffer 改 10 周。

## 6. 验收清单补充（追加到 W8）

- [ ] 并发编辑同一镜头：后写者收到 409，不静默覆盖
- [ ] 任务排队后改资产版本：已排队任务产出仍用快照版本
- [ ] 渲染中编辑镜头：成片仍用创建时的 shot_versions
- [ ] 删被引用资产被拒；换资产版本返回受影响镜头
- [ ] 重置/验证/邀请 token 复用、过期均失败；改密后旧 access token 立即 401
- [ ] 平台 admin 用租户接口访问被拒；平台查看租户数据留独立审计
- [ ] 超存储配额无法 presign；超租户任务上限被拒
- [ ] 向 Redis 投递 pickle 载荷被 Celery 拒绝；恶意/超大视频 render 失败且 worker 内存/CPU 不超限
- [ ] 每日消费上限触发冻结；失败/取消任务仍记录 provider 成本
- [ ] SSE 用一次性 ticket，access token 不出现在 URL/日志
