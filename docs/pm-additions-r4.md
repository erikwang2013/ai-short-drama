# 第四轮 PM 评审补充（安全加固与收尾）

> 状态：P0（U1–U10）已合入基线文档（`schema.sql`、`api.md`、`celery-tasks.md`、`plan.md`、`model-gateway.md`）；P1/P2 为 backlog。建议就此冻结需求。
>
> 范围：只列前三轮 PM + 两轮架构评审 + 模型网关之后仍未覆盖的项。
> 结论：**这轮基本到顶了**。没有新的功能大块，剩下的是账号/代理/软删/导出/载荷卫生等加固细节（P0 约 1–1.5 人天），以及少量可进 Phase 2 的功能小项。建议合入 P0 后**冻结需求**，进入排期写代码。

## 1. P0 安全加固（低成本，上线前补）

| # | 项 | 为什么（不做的后果） | 落点 |
|---|---|---|---|
| U1 | **代理与转发头可信配置**：nginx 是唯一入口；app 端口不对公网；uvicorn/Starlette `forwarded-allow-ips` 只信 nginx IP；限流与审计取真实 IP 只信可信代理的 `X-Forwarded-For` | 攻击者自造 `X-Forwarded-For` 可绕过按 IP 限流、污染审计 IP | 部署配置 + 中间件 + 验收用例 |
| U2 | **敏感账号变更双重验证**：改邮箱 = 当前密码 + 新邮箱验证 token + 旧邮箱通知；改密/新设备登录发通知；JWT 校验 `alg` 白名单、`iss`、`aud`、`exp`（`kid` 轮换已有） | 邮箱被改 = 账号被接管；JWT 未校验 alg/aud 是常见 CVE 面 | auth service + 邮件模板 |
| U3 | **软删资源不可读/不可引用**：`GET/{id}`、生成、绑定、渲染、模板等一律把 `deleted_at` 记录视为不存在（404）；只有 `/trash` 列表和 `restore` 可见（需权限）；restore 校验父级未删、配额、重名冲突 | 现在只说了"列表过滤"，按 ID 仍可能读到或引用已删资源 | 统一 repository 作用域 + 用例 |
| U4 | **输出与载荷卫生**：SSE 事件、`notification.payload`、`audit_log.meta` 只放实体 id 与状态，不放签名 URL、token、PII；客户端需要媒体时现换签名 URL | 签名 URL/token 会落浏览器缓存、日志、通知邮件，扩大泄漏面 | events / notification / audit 序列化 |
| U5 | **数据导出安全**：导出要求重新认证；后台生成 → 一次性短 TTL 签名下载 → 审计；过期自动清理 | 数据导出是批量泄漏的最大出口 | P1 的导出接口一并定安全规格 |
| U6 | **token/签名 URL 细节**：ticket / invite / share token ≥256-bit 随机、只存哈希、按 IP 限流；media token TTL ≤10min、绑定 key+method+exp、换 key/改 method 403；日志脱敏覆盖签名 URL | 低熵 token 被枚举、URL 泄漏可跨 key 复用 | auth / media 网关 / 日志脱敏 |
| U7 | **SSRF 再加固（DNS rebinding）**：BYOK `base_url` 与拉取 provider 结果 URL 不只查白名单——解析后校验所有 IP、连接固定到校验过的 IP（防 DNS rebinding）、禁重定向、连接层再校验目标 IP | 白名单域名可解析到内网/元数据地址绕过第一层校验 | provider adapter HTTP 客户端 |
| U8 | **独立生成资产也带 AI 隐式标识**：关键帧/视频/音频等单文件产物写 XMP/EXIF/mp4 元数据（工具、task/attempt id、内容编号），显式水印按需要可配（成片仍强制） | 不只是成片，单张/单条生成物被下载/分发时同样应可溯源 | media.finalize / media.derive |
| U9 | **留存与清理补齐**：`prompt`/`input_snapshot`/原始报文（`provider_raw_key`/`raw_key`）/派生预览的保留期；清理任务同步覆盖；审计按合规期限归档 | 现在只清了产物与软删记录，原始报文与提示词可能无限留存 | `storage.lifecycle_cleanup` 扩展 + 配置 |
| U10 | **CI/供应链收口**：lockfile 必须提交并校验、PR 必过检查、分支保护、镜像只从受信分支构建、依赖升级周期 | 单点绕过（直接推 main、未锁依赖）会让前面的门禁失效 | 仓库设置 + CI |

## 2. P1 功能/安全（Phase 2）

- **内部服务 TLS 与私有化安全基线**：PG `sslmode=require`、Redis/RabbitMQ TLS、内部证书/轮换、私有化检查清单（与 SSO/私有化包一起交付）。
- **账号中心完整流程**：改邮箱/改密通知模板、2FA 恢复码与管理员双人重置（与 r3 合并）、登录历史页。
- **镜头转场**：`shot.transition_in/transition_out`（cut/fade/dissolve），render 阶段按它处理；当前只有 `purpose=transition` 的空镜路由，没有转场数据。
- **分集目标时长**：`episode.target_duration_sec`，preflight 校验总时长偏差并提示；成片时长写回 episode。
- **部分镜头导出/预览**：选段渲染（复用已 normalize 的镜头片段）用于快速审片。
- **企业自定义品牌水印/片头片尾模板**（企业 feature）。
- **分集/项目进度看板**：镜头状态汇总、阻塞项、待审数。
- **运营安全细化**：异常导出量告警、账号临时冻结流程、事件响应 runbook 补全（与 PIPL 泄露通知合并）。
- 多集批量生产、整部剧合并导出（已在 Phase 2/3 backlog）。

## 3. 对现有文档的增量（若合入）

### 3.1 API / 配置

- `POST /me/email-change`（校验当前密码，发新/旧邮箱通知）→ `POST /me/email-change/confirm {token}`
- P1：`POST /me/data-export` → 后台生成 → `GET /me/data-export/{id}/download`（一次性短 TTL，审计）
- `deleted_at` 统一作用域：所有按 ID 读取/引用路径返回 404
- SSE 事件与通知 payload 规范：`{type, entity_id, status, ts}`，无 URL/token
- 部署：app 端口不暴露公网；`forwarded-allow-ips=<nginx 内网 IP>`；media token TTL 上限 10min
- DDL（P1）：`alter table shot add column transition_in text, transition_out text;` `alter table episode add column target_duration_sec integer;`

### 3.2 排期与验收

- U1–U10 约 1–1.5 人天：U1/U2 进 W1，U3 进 W1（repository 作用域），U4/U8 进 W4/W6，U5/U6 随导出与媒体网关（W3/W6），U7 进 W4（adapter HTTP 客户端），U9 进 W7，U10 进 W1。W10 buffer 可覆盖。
- 验收清单补充：
  - [ ] 伪造 `X-Forwarded-For` 不能绕过按 IP 限流；审计 IP 为真实来源
  - [ ] 改邮箱需双验证；旧邮箱收到通知；JWT 篡改 `alg`/`aud` 被拒
  - [ ] 按 ID 访问软删资源 404；restore 需权限且校验父级/配额/重名
  - [ ] SSE/通知/审计中 grep 不到签名 URL/token/PII
  - [ ] 白名单域名解析到 127.0.0.1/169.254.169.254 时供应商请求被拒（DNS rebinding 用例）
  - [ ] 单独下载关键帧也带 AI 隐式元数据
  - [ ] 清理任务覆盖 prompt/raw_key/预览；审计按期限归档
