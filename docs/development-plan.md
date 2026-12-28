# v1.4–v1.6 详细开发任务规划（Detailed Development Task Plan）

> 项目：`/home/wwwroot/open-project/ai-short-drama` ｜ 基线：`main` / tag `v1.3.7`（2026-12-28；v1.3.1 功能基线 `5b62f08` + v1.3.2 一键安装 / 文档 / 站点更新 + v1.3.3 安装链路与 CI 修复 + v1.3.4 安全 / 就绪 / 站点无障碍加固 + v1.3.5 账号恢复 / SMTP / 可复现构建加固 + v1.3.6 大数据分析链路规划（文档发布）+ v1.3.7 安全 / 计费 / 可靠性 / 运维加固+ v1.3.7 安全 / 计费 / 可靠性 / 运维加固）
> 编制日期：2026-12-27（第六轮：125 项/295.0 人日；主线 102 项/≈238.5 人日 + 23 项 P2 backlog/≈56.5 人日）
> **规划冻结声明（第六轮）**：v1.4–v1.6 规划候选池到此冻结（125 项）；23 项 P2 backlog 标记**未立项/未预算**，不纳入 v1.6 承诺；X2 在 Iter 0 必须把主线削减至 ≤210 人日（保留 20–30% buffer）才允许启动 Iter 1；此后任何新增需求必须等量替换已排期任务，否则仅进入 Phase 3 路线图。 ｜ 性质：基于 v1.3.1 代码/测试/OpenAPI/Compose 核查的规划更新，替代 2026-12-26 v1.2.0 基线版本
> 相对上一版的变化：
> - v1.2.1 已交付 G1 计费核心、全部 P1 修复、`erik_` 前缀与迁移 `0003`/`0004`；S5 会话/令牌项已随 v1.2.1 基本完成（仅 `/me` 返回 `is_platform_admin` 归入 FE10b）；D2 多数 minor 已随 v1.2.1 修复。
> - v1.3.0 已交付视频导出（单源视频、20 平台预设、1080p–8k、7 比例、fps/帧区间、文字烧录、AI 标识、`render.export`/`worker-render`）与语音字幕/文字叠加（`captions.transcribe`/`worker-audio`、`erik_video_text_overlay`、ASR）。原 R5 拆为 **R5a（已交付）** 与 **R5b（SRT 文件/字幕轨，剩余）**；R6 保留为多镜头合成渲染（单源导出流水线已可复用）；T1 部分交付（`worker-audio`、`worker-render` 已加入，Compose 14 服务）。
> - v1.3.1 已交付 8 项平台级业务关停开关（迁移 `0006_feature_switches`）。
> - v1.3.7 为安全 / 计费 / 可靠性与运维加固：关闭 nginx `/upload/` 免签读取旁路（`:8090` 上传代理仅 POST/PUT 并拒绝匿名读取）；真实 LLM/ASR 适配器按 usage / cost 结算（`settled_amount`），文本 / 字幕接入 `create_hold` / `settle_hold` / `release_hold`，直接扣费补齐租户冻结 / 每日上限 / 三级预算与告警，导出拒绝冻结租户，余额不足时按既有约束回滚并失败任务；注册独立限流（20/15 分钟/IP），管理员白名单始终要求引导令牌，SMTP 失败返回 502 `EMAIL_SEND_FAILED`，生产配置强制 HTTPS 来源 / 强引导令牌 / 密钥；脚本 / 分镜入队失败补偿与 503，并发脚本导入以 `FOR NO KEY UPDATE` 标记旧任务 stale 不覆盖新剧本，废弃上传定时清理 / 删除对象 / 退还配额，字幕时长与音频大小上限，渲染 2400s 租约 + claim token 防旧 worker 覆盖，Compose 重启策略 / 日志轮转 / 资源限制，CI push/PR + 站点 / Compose / shell 校验，移动导航无 JS 与焦点顺序修复，静态站点披露不含前端工作台；无数据库迁移，OpenAPI 91 paths / 120 operations（`info.version` 1.3.7），14 个 Compose 服务不变。。
> - v1.3.6 为文档 / 规划发布（无运行时变更）：新增大数据分析链路实施计划 [2026-12-28-analytics-warehouse-flink-doris-paimon.md](superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md)（Flink 直写 Doris `doris_direct` 与 Flink + Paimon + Doris `lakehouse` 两种模式，三层默认关闭，13 项 / ≈14.5 人日），作为 T9 数据仓库/BI/成本预测的 P2 backlog 详细方案；125 项任务清单与人日口径不变。
> - v1.3.5 已交付账号恢复、邮件投递与可复现构建：`POST /api/v1/auth/verify-email/bootstrap` 已有未验证管理员恢复、可选 `SMTP_*` 适配器、`/readyz` 失败日志与数据库 3 秒连接超时、`backend/uv.lock` 入库与 `uv sync --frozen`、Dockerfile/Compose 健康检查口径与引导令牌作用域修正、静态站点 CSP / ARIA / 背景 inert / 53 项 `check_ui.py`；任务清单不变。
> - v1.3.4 已交付安全、就绪与站点无障碍加固：管理员注册令牌（`X-Admin-Bootstrap-Token`）与邮箱验证要求、`TRUSTED_PROXIES` 默认与 nginx `X-Forwarded-For` 覆写、`/readyz` 数据库就绪检查、CI 集成任务启动顺序修复、文档修正及静态站点 axe-core WCAG A/AA 审计；任务清单不变。
> - v1.3.3 已交付一键安装运行链路修复（ClamAV 病毒库网络与健康检查、PgBouncer `LISTEN_PORT=6432`、nginx `/api/` 反向代理）、手动触发 CI 与架构回归测试；真实一键安装验证通过；任务清单不变。
> - v1.3.2 已交付一键安装脚本 `deploy/scripts/install.sh`（随机密钥 `.env`、14 服务 Compose、健康检查、迁移、存储初始化与模型种子）、README/docs 教程与静态站点更新（12 页，聚焦已发布能力与版本记录）；无新增迁移或后端能力，任务清单不变。
> - 第一轮新增任务 10 项：**G11**（导出/ASR 计费接入）、**R8**（BGM/多轨混音）、**R9**（平台直传发布）、**O8**（数据与审计导出）、**FE10c**（运营后台开关/套餐 UI）、**FE11**（视频导出与字幕拖拽编辑器）、**L5**（ASR 多供应商/多语言）、**D5**（环境变量样例收尾）、**B1**（套餐/订阅/月度发放）、**B2**（支付/账单）。
> - 第二轮新增（2026-12-27）：**A9** 大文件分片/断点续传、**L6** 真实内容审核适配器与策略版本、**Px7** 前端交付与 CI/CD 基座、**G12** Provider 回调/Webhook、**O9** 数据生命周期与租户退出、**O10** 告警规则与 on-call、**O11** 提示词/模板库与评估集、**T6** 高可用与容灾、**B3** 计费运营完善、**S9** 服务账号/API Key/出站 Webhook、**Px8** 产品分析与验收度量；合计 **92 项剩余任务**（A 7 / G 13 / R 10 / O 13 / FE 13 / S 8 / L 6 / T 6 / Px 8 / D 5 / B 3），约 **211 人日**。
> - 第三轮新增（2026-12-27）：**S10** AI 生成内容合规与备案、**T7** 媒体播放与分发（HLS/CDN）、**T8** 多租户公平调度与资源隔离、**Px9** UX 设计系统/可访问性与试点 UAT、**O13** 客户成功与运营支持、**R10–R14**（视觉一致性、多候选抽卡、时间线/Lip-sync/多语言配音、协作增强、通知渠道扩展）、**A10** 资产模板批量导入导出与版权库、**B4** 商业运营扩展、**D6** 通用幂等中间件与事务 outbox、**L7** 模型质量评估基准；合计 **106 项**（A 8 / G 13 / R 15 / O 14 / FE 13 / S 9 / L 7 / T 8 / Px 9 / D 6 / B 4），约 **246.5 人日**。其中 S10/T7/T8/Px9 为 P1 进入 v1.6 主线；O13/R10–R14/A10/B4/D6/L7 共 10 项 P2 列入 Phase 2/3 backlog，不阻塞 v1.6.0。
> - 第四轮新增（2026-12-27）：**S11** 企业 SSO/SCIM、租户 KMS/BYOK 与数据驻留；**D7** 渐进发布/Canary 与租户灰度；**D8** 质量工程（性能/混沌/模糊/覆盖率/前端 E2E 门禁）；**D9** 发布工程（零停机/蓝绿/迁移演练）；**Px10** 法务合规文档与数据保护治理；**L8** 模型生命周期治理；**A11** 全局搜索与语义检索；**O14** 试点运营包；并将 **R14** 通知渠道扩展前移为 P1。合计 **114 项**（A 9 / G 13 / R 15 / O 15 / FE 13 / S 10 / L 8 / T 8 / Px 10 / D 9 / B 4），约 **267.5 人日**；主线 99 项/≈229 人日 + Phase 2/3 backlog 15 项（O13、R10–R13、A10、B4、D6、L7、S11、D7、D8、D9、L8、A11）/≈38.5 人日，不阻塞 v1.6.0。
> - 第五轮新增（2026-12-27）：执行/治理前置 **X1** SPIKE-0：Walking Skeleton 与技术验证、**X2** GOV-0：Iter 0 启动包与交付治理（均 P0，进入 Iter 0）；Phase 2/3 候选功能 **Px11** 多语言与本地化（I18N）、**A12** 内容/项目导入迁移、**R15** 实时协作与在线状态、**Px12** 白标与自定义域名/品牌、**O15** 租户自定义审批流配置、**Px13** 开发者门户/SDK/沙箱、**B5** 财务自动化、**T9** 数据仓库/BI/成本预测（均 P2）。合计 **124 项**（A 10 / G 13 / R 16 / O 16 / FE 13 / S 10 / L 8 / T 9 / Px 13 / D 9 / B 5 / X 2），约 **293.0 人日**；主线 101 项/≈236.5 人日（含 X1/X2）+ backlog 23 项/≈56.5 人日。**293.0 人日/270 可用人日警告：backlog 必须保持未立项；若纳入需增加 0.5–1 FTE 或延长 1.5–2 迭代。**
> - 第六轮新增（2026-12-27）：**X3** 客户验证与成本/定价模型（P0，Iter 0，2.0d）：3–5 家 MCN/短剧团队访谈、8K 渲染/图像/视频/TTS/ASR/存储/CDN 单分钟成本测算、套餐/定价/毛利与试点意向验证。无新增业务功能任务（候选池冻结）。合计 **125 项**（A 10 / G 13 / R 16 / O 16 / FE 13 / S 10 / L 8 / T 9 / Px 13 / D 9 / B 5 / X 3），约 **295.0 人日**；主线 102 项/≈238.5 人日 + backlog 23 项/≈56.5 人日。主线对 270 可用人日余量约 31.5 人日/≈11.7%，**X2 必须将主线削减至 ≤210 人日**。
> - 修正：`.env.example` 仍缺 v1.2+ 新增键（当前会话权限不可编辑，列入 D5）；前端 `frontend/` 仍不存在；`create_hold` 尚无生产调用方（G2/G4–G6/G11 接线）；preflight 估算与检查尚未注册（G10）。
> 依据：README / docs（features、architecture、deploy/docker、openapi.json、feature-breakdown）、dev 分支 `docs/plan.md`/`scope-freeze.md`/`mode-config.md`/`api.md`/`celery-tasks.md`/`model-gateway.md`、v1.3.1 代码核验。
> 阅读顺序：§1 目标 → §2 基线 → §3 任务（工程量主表）→ §4 排期 → §5 分工 → §6 门禁 → §7 立即开工。

---

## 0. 速览

| 指标 | 数值 |
|---|---|
| 规划版本 | v1.4.0「可生成」→ v1.5.0「可交付」→ v1.6.0「可试点」 |
| 迭代 | 6 个两周迭代 + 1 个春节缓冲期（2026-12-28 → 2027-04-02，共 12 周 + 2 周缓冲） |
| 任务总数 | **125** 个可执行任务（0.5–5.0 人日；合计 ≈295.0 人日；主线 102 项/≈238.5 人日 + P2 backlog 23 项/≈56.5 人日，不阻塞 v1.6.0） |
| 任务构成 | A 10 / G 13 / R 16 / O 16 / FE 13 / S 10 / L 8 / T 9 / Px 13 / D 9 / B 5 / X 3 |
| 优先级 | P0 42 / P1 46 / P2 37 |
| 关键路径 | A4→A5→A6→G2→G3→G4→G5a→G5b→G5c→R1→R6a→R6b→O7→v1.5.0 |
| 人力假设 | 后端 2、前端 1、QA 0.5–1、安全 0.5、DevOps 0.5、文档/站点 0.5、Tech Lead/PM 0.5（合计约 4.5–5 FTE；v1.6 主线约 238.5 人日对 12 周约 270 可用人日，余量约 31.5 人日/≈11.7%；含 P2 backlog 共 295.0 人日，**超过可用人日 25 人日**——X2 必须将主线削减至 ≤210 人日，backlog 不纳入承诺；若纳入需增加 0.5–1 FTE 或延长 1.5–2 迭代） |

---

## 1. 规划目标与范围

### 1.1 阶段目标

| 版本 | 主题 | 目标（一句话） | 核心范围 | 出口判据 |
|---|---|---|---|---|
| **v1.4.0** | 可生成 | 打通「资产库 → 计费预扣/结算 → 关键帧/视频/配音 → SSE → 前端分镜/资产/导出字幕编辑器」，mock 供应商下端到端可演示 | **X1/X2/X3（Iter 0）**、A3–A9、G2–G8、G10、G11、L2–L3（mock transport 契约）、L6（真实审核适配器契约）、Px7、Px9、FE1–FE7、FE11、T1、D1、D5；R5b 见 Iter 3 | Iter 0（Walking Skeleton/技术基线/范围冻结/外部依赖清单/客户验证与成本定价模型）通过；mock 供应商全链路集成测试绿；预扣并发/差额/stale/幂等通过；真实内容审核适配器契约测试通过；前端可构建并部署到 staging（静态托管/CI）；大文件分片/断点续传通过；Px9 设计系统/可访问性基线通过；前端登录→分镜→资产→生成进度→导出编辑器可用；openapi/docs/README 同步，tag `v1.4.0` |
| **v1.5.0** | 可交付 | 打通「连续性 → 审片 → 版本 → 多镜头 FFmpeg 合成导出 → 通知」，运营后台 API/UI、安全套件与 E2E 验收上线 | R1–R4、R5b、R6a–R6b、R7、G9、G12、O1a–O1b、O5a–O5b、O6–O8、O10、S2–S3、FE8–FE10c、B1、L4 | 多镜头 9:16 成片 + AI 显式/隐式标识 + 成片审核通过；审片/驳回/恢复/通知可用；运营后台 API+UI（含关停开关/套餐）；告警规则与 on-call 基线通过演练；`tests/security` 与 E2E 全绿进 CI；2FA/验证码上线；tag `v1.5.0` |
| **v1.6.0** | 可试点 | 真实供应商接入、存储/Redis/DB 角色/密钥等生产加固、备份恢复演练、SLO 与文档站点/发布流水线完备，具备试点条件 | S1、S4、S6–S10、L1、L5、L7（P2 可滑）、T2–T8、Px1–Px10、O14、R14、B2–B3、O9、O11、R8–R9（P2 可选）、D2–D4；**23 项 P2 backlog 不纳入** | 至少 1 家真实图像 + 1 家真实视频 + 1 家真实 TTS 契约测试通过；oss 实机兼容报告；非特权 DB 角色与备份恢复演练通过；数据生命周期/租户退出与 HA/DR 演练通过；计费运营对账通过；SLO 基线报告；站点/文档/OpenAPI/SDK 自动同步；S10 合规备案材料评审通过；Px10 法务/隐私/DPA 文档与数据保护治理通过；O14 试点运营包/UAT 签收；R14 至少 1–2 家 IM 通知渠道上线；T7 媒体播放/CDN 与 T8 多租户公平调度验收；tag `v1.6.0` |

### 1.2 范围内（In Scope）

- 上一版剩余任务（A3–A8、G2–G10、R1–R4、R6–R7、O1–O7、FE1–FE10）中尚未交付的部分，及 v1.2.1 已完成的 G1/S5 之外的清理项。
- v1.3.0/v1.3.1 新增能力的配套缺口：导出/ASR 计费接入（G11）、字幕文件与字幕轨（R5b）、多镜头合成渲染（R6a/R6b 复用现有导出流水线）、导出/字幕前端编辑器（FE11）、关停开关与套餐运营 UI（FE10c）、BGM/多轨混音（R8）、平台直传发布（R9）、ASR 多供应商（L5）。
- 商业化与合规：套餐/订阅/月度 credits 发放（B1）、支付/账单（B2，Phase 2 可滑）、计费运营完善（B3）、租户数据导出与审计导出（O8）、数据生命周期与租户退出（O9）。
- 第二轮补充缺口（2026-12-27）：真实内容审核适配器（L6）、大文件分片/断点续传（A9）、Provider 回调/Webhook（G12）、前端交付与 CI/CD 基座（Px7）、告警规则与 on-call（O10）、高可用与容灾（T6）、服务账号/API Key/出站 Webhook（S9）、产品分析与验收度量（Px8）、提示词/模板库与评估集（O11）。
- 第三轮补充缺口（2026-12-27）：AI 生成内容合规与备案（S10）、媒体播放与分发 HLS/CDN（T7）、多租户公平调度与资源隔离（T8）、UX 设计系统/可访问性与试点 UAT（Px9）、客户成功与运营支持（O13）、视觉一致性（R10）、多候选抽卡（R11）、时间线/Lip-sync/多语言配音（R12）、协作增强（R13）、通知渠道扩展（R14）、资产模板批量导入导出与版权库（A10）、商业运营扩展（B4）、通用幂等与事务 outbox（D6）、模型质量评估基准（L7）。
- v1.3–v1.6 增强轨：安全（S1–S10）、供应商适配器（L1–L7）、存储/基础设施（T1–T8）、平台体验/文档/站点/发布（Px1–Px9）、遗留债务清理（D1–D6）。
- **第四轮补充缺口（2026-12-27）**：企业 SSO/SCIM/租户 KMS/数据驻留（S11）、渐进发布/Canary（D7）、质量工程门禁（D8）、发布工程（D9）、法务合规文档与数据保护治理（Px10，P1 进主线）、模型生命周期治理（L8）、全局搜索/语义检索（A11）、试点运营包（O14，P1 进主线）；R14 通知渠道由 P2 前移为 P1 进主线。
- **第五轮新增（2026-12-27）**：执行/治理前置 **X1** SPIKE-0 Walking Skeleton 与技术验证、**X2** GOV-0 Iter 0 启动包与交付治理（P0，进入 Iter 0）；Phase 2/3 候选功能 **Px11** 多语言与本地化（I18N）、**A12** 内容/项目导入迁移、**R15** 实时协作与在线状态、**Px12** 白标与自定义域名/品牌、**O15** 租户自定义审批流配置、**Px13** 开发者门户/SDK/沙箱、**B5** 财务自动化、**T9** 数据仓库/BI/成本预测（8 项 P2，全部 backlog）。
- **第六轮新增（2026-12-27）**：**X3** 客户验证与成本/定价模型（P0，Iter 0）；无新增功能候选（候选池冻结）。
- **P2 backlog（Phase 2/3，不阻塞 v1.6.0）**：O13、R10–R13、A10、B4、D6、L7、S11、D7、D8、D9、L8、A11、Px11、A12、R15、Px12、O15、Px13、B5、T9（共 23 项/≈56.5 人日）；仅在迭代余量或 v1.6.0 后按业务优先级启动。**当前 4.5–5 FTE/12 周容量约 270 人日，含 backlog 共 293.0 人日超出 23 人日，不允许纳入 v1.6 承诺。**
- dev 分支 `docs/`（api、celery-tasks、schema、model-gateway、mode-config）在里程碑节点与实现对齐；`site/` 同步版本信息与路线图。
- 契约：仅做 **向后兼容的增量**（新端点、新可选字段、新状态枚举值向既有枚举追加），不改既有响应字段语义。

### 1.3 范围外（Non-Goals，明确不做）

- 完整 AI 导演/自动剪辑智能体、移动端原生 App、微服务拆分 / 独立媒体服务、ClickHouse/ES（除非 §6.2 容量基准触发阈值，另立项）；视觉一致性校验（R10）、多候选（R11）、时间线/Lip-sync（R12）等已列入 Phase 2/3 backlog，不在 v1.4–v1.6 必保范围。
- 多级审批、SSO/SCIM、开放 API/Webhook 开放平台、私有化交付包（仅交付手册+脚本，Px6）、SLA 合同（Phase 3 另立项）。
- C 端向导 personal 皮肤完整商业化（Phase 2 另立项）；本计划仅保留三种租户类型的数据/权益兼容。

### 1.4 继承的硬约束（每个任务 Definition of Done 自动包含）

1. **API 版本**：统一前缀 `/api/v1`，响应头 `X-API-Version: v1`；破坏性变更必须新开 `/api/v2` + `backend/app/modules/v2/`（import-linter 已限 v1 模式，D4 扩展 v2）。
2. **目录与模块**：业务模块位于 `backend/app/modules/v1/<module>/`；`models` 对模块外私有；`providers` 不得 import `app.modules`；模块不得直接 import boto3/botocore（走 `core/storage.py`）。
3. **多租户/RLS**：业务查询一律 `with_tenant`；跨租户资源返回 404；软删资源按 ID 访问返回 404（`/trash`、`restore` 例外）；audit 只追加；新增租户表必须显式 `GRANT app_rls` 与 FORCE RLS。
4. **合规门禁**：输入/输出内容审核（blocked → `failed moderation_blocked` + 人工复核，不自动重跑）；真人肖像/声音/版权授权校验；成片强制 AI 显式水印（可配文本）+ 隐式元数据（不可关）；独立产物写隐式元数据。
5. **计费**：生成类任务先 `erik_credit_hold` 预扣（available = balance − held − 预算占用），成功 settle、失败/取消/审核拦截/缓存命中 release；LLM 文本仍 `consume_direct`；所有路径记录 provider 实际成本。v1.3.0 的 `render.export`/`captions.transcribe` 计费缺口由 G11 收口。
6. **错误契约**：`{code, message, request_id, details?}`；分页 `{items, next_cursor}`；`Idempotency-Key` 同 key 异 payload → 409 `IDEMPOTENCY_CONFLICT`；422 不泄漏输入；业务关停返回 503 `FEATURE_DISABLED`（`details.switch`）。
7. **工程约束**：单文件 <500 行；单写者单 worktree；不提交密钥/`.env`；新迁移必须匹配单一 alembic head 并 `GRANT` 给 `app_rls`；新增/变更端点必须重新生成 `docs/openapi.json`。
8. **测试/CI 门禁**：`ruff`、`mypy app`、`lint-imports`、`pytest tests/unit`、`tests/integration`（compose 测试栈）、`tests/architecture`（import 边界、RLS 覆盖、OpenAPI 确定性、compose、CI workflow）全绿；新增安全相关任务同步更新 `tests/security`。
9. **文档同步**：功能/架构/接口/数据模型/部署变更 → 同步 `docs/features.md`、`docs/architecture.md`、`docs/deploy/docker.md`、`README*.md`；发布时同步 `site/` 与 `docs/`。
10. **版本与 tag**：SemVer `vX.Y.Z`，tag 只用版本号；release 提交在 `main`，功能提交在任务分支合入集成分支。

### 1.5 交付节奏（6 个两周迭代 + 春节缓冲）

| 迭代 | 日期 | 主题 | Exit Criteria（摘要） |
|---|---|---|---|
| **Iter 0** | 2026-12-28 – 2027-01-02（5 天，与 Iter 1 首周并行） | 启动前置：SPIKE-0 Walking Skeleton + 技术验证 + 范围冻结/治理 + 客户/成本验证 | X1 Walking Skeleton（上传→资产→关键帧→mock 视频→导出→下载）跑通并输出 8K 渲染/SSE/RLS 实测基线；X2 冻结 v1.6 承诺范围（目标 ≈200–210 人日）、确认 FTE/预算/owner/外部依赖 RAID/KPI 基线/试点客户；X3 完成 3–5 家客户访谈、单分钟成本/定价/毛利模型与试点意向 |
| Iter 1 | 2026-12-28 – 2027-01-08 | 资产库闭环 + 生成底座 + 前端地基/设计系统与交付基座 | A3–A8 集成测试全绿；G2/G3 任务编排/状态机/版本/stale 可用；FE 可登录+会话恢复+SSE 骨架；Px7 前端静态托管/CI/staging/迁移门禁通过；Px9 设计系统/可访问性基线通过；T1 补齐 worker-image/video/check/media 容器并通过 compose 架构测试 |
| Iter 2 | 2027-01-11 – 2027-01-22 | 生成流水线 + 前端分镜/资产 + 合规/大文件 → **v1.4.0** | mock 供应商：绑定→预检→关键帧→视频两段式→配音→SSE→版本/stale→预扣/结算全链路绿；FE4–FE6 可用；L2/L3、L6 真实适配器契约测试通过；A9 大文件分片/续传可用；openapi/docs 同步；tag `v1.4.0` |
| Iter 3 | 2027-01-25 – 2027-02-05 | 审片/多镜头渲染/通知/字幕/连续性 + 前端审片导出与字幕编辑器 | R1–R4、R5b、R6a–R6b、R7、G9、G12 集成与 ffmpeg 测试绿；FE7、FE11 可用；通知载荷卫生通过；渲染输出审核阻断与 AI 标识用例通过；episode `rendering` 迁移通过 |
| 缓冲 | 2027-02-08 – 2027-02-19（春节） | 低强度独立任务 + 假期余量 | 仅做无关键路径依赖的 O2/O3/O4、S1、S4、L1、D2/D3 子项；不排阻塞性任务 |
| Iter 4 | 2027-02-22 – 2027-03-05 | 运营后台 + 安全套件 + E2E + 前端运营台 + 套餐订阅 → **v1.5.0** | O1a/O1b、O5a/O5b、O6–O8、O10、S2、S3、FE8–FE10c、B1 完成；`tests/security` + E2E 全绿进 CI；2FA/验证码上线；告警规则/on-call 演练；备份脚本/runbook；tag `v1.5.0` |
| Iter 5 | 2027-03-08 – 2027-03-19 | 真实适配器 + 基础设施/公平调度 + 合规/法务与安全 + 商业化与数据治理 | L4 契约测试通过（无真实外呼）；oss 实机兼容报告；T4 运行角色集成通过；S6/S7/S10/Px10 上线；T8 多租户公平调度；Px1–Px3/Px8 站点/文档/分析自动化；B2/B3 支付/计费运营；O9 生命周期清理与租户退出 |
| Iter 6 | 2027-03-22 – 2027-04-02 | 备份恢复演练 + SLO/容量 + 安全预演 + 试点运营 + 媒体分发/高可用 → **v1.6.0** | T5/T6 演练与 HA/DR 记录；T7 媒体播放/CDN；S8 报告+整改；S9 服务账号/出站 Webhook；R14 IM 通知渠道；O14 试点运营包/UAT；Px4–Px6；O11 模板/评估；Px5 SLO 报告；R8/R9、L5（可滑）；试点就绪清单签收；tag `v1.6.0` |

> **Phase 2/3 backlog（不占 v1.4–v1.6 关键路径）**：O13、R10–R13、A10、B4、D6、L7、S11、D7、D8、D9、L8、A11、Px11、A12、R15、Px12、O15、Px13、B5、T9（P2，共 23 项/≈56.5 人日）；Iter 6 有余量或 v1.6.0 后按优先级启动；**不得挤占 v1.6 主线**。


---

## 2. 当前基线评估

### 2.1 已交付能力（v1.3.7 发布后工作树；后端指标沿用 v1.3.1 代码基线并补充 v1.3.4 安全与就绪加固与 v1.3.5 账号恢复 / SMTP / 可复现构建加固）

- **后端生产内核第一阶段（27/67）**：F1–F12、M1–M6、P1–P7、A1–A2 已交付。
- **v1.2.0 增量**：安全/限流/缓存防护、MinIO/`erikwang2013/oss` 双存储与 `S3_PRESIGN_MODE=post|put`、Anthropic/Gemini/OpenAI 兼容适配器与 10 家国内外预设、管理端配置/探测、SVG 图与 README。
- **v1.2.1 增量**：全部 P1 缺陷修复；迁移 `0003_fix_hardening`、`0004_prefix_erik`（全部表 `erik_` 前缀）；**G1 计费核心**（`create_hold/settle_hold/release_hold`、三级预算、每日上限、80%/100% 告警、单位估费、`/billing/*`、`/pricing/estimate`、`/projects/{id}/costs`、`/usage`）。
- **v1.3.0 增量**：视频导出（单源视频转码/裁剪；20 个国内外平台预设；1080p/2k/4k/5k/8k；7 种比例；fps 1–120 与源帧区间；cover/contain；码率；文字叠加烧录；AI 显式标识 + 隐式元数据；`render.export`/`worker-render`）；语音字幕与文字叠加（`purpose="video"` 上传、`captions.transcribe`/`worker-audio`、`asr_mock`/`asr_openai`、`erik_video_text_overlay` CRUD/PATCH 拖拽）；迁移 `0005_video_export_captions`。
- **v1.3.1 增量**：8 项平台级业务关停开关（`erik_feature_switch`、迁移 `0006_feature_switches`、`GET/PATCH /admin/switches`、`GET /system/switches`、503 `FEATURE_DISABLED`、worker `feature_disabled`）。
- **v1.3.5 增量**：已有未验证管理员验证恢复（`POST /api/v1/auth/verify-email/bootstrap`、`X-Admin-Bootstrap-Token`、`auth.admin_bootstrap_verified` 审计）；可选 `SMTP_*` 邮件适配器（`SMTP_HOST` 留空回落 `ConsoleMailer`，失败只记录错误类型）；`/readyz` 失败日志 + 数据库 `connect_timeout=3`；`backend/uv.lock` 入库 + `uv sync --frozen`（CI/Dockerfile）；Dockerfile `/healthz` 与 Compose `api` `/readyz` 健康检查口径对齐、引导令牌仅注入 `api`；静态站点 CSP / ARIA / 背景 inert / 53 项 `check_ui.py`。
- **代码规模事实**：`backend/app/` 139 个 `.py`（约 21.4k 行含空行）；`docs/openapi.json` **91 paths / 120 operations**（`info.version=1.3.7`）；38 张逻辑表 + 2 个审计分区、29 条 RLS policy；迁移 0001–0006；Compose 14 个服务（含 `worker-audio`、`worker-render`）；9 个 Celery 队列、7 个任务模块（含 `upload_cleanup`）；beat 含 `upload-cleanup-pending`；`frontend/` 尚不存在；`site/` 随主分支发布。
- **测试**：`pytest --collect-only` 827 tests；v1.3.7 发布时 unit+architecture 464 passed、integration 363 passed（v1.3.5 发布时 448 + 353；v1.3.4 发布时 445 + 352；v1.3.1 发布时 440 + 350）；ruff / mypy（139 files）/ lint-imports 全绿。

### 2.2 未完成项与基线缺口（开工前必须先处理）

| 类别 | 缺口 | 影响 | 处理位置 |
|---|---|---|---|
| 资产与媒体 | `erik_asset/asset_version/asset_consent` 仅建表；无 A3 媒体签名 API；导出下载直达 S3 预签名而非 `/media/` 网关 | 一致性四层与授权合规缺失；媒体链接不统一 | A3–A8 |
| 生成流水线 | 无 keyframe/video/tts service 与任务；`create_hold` 无生产调用方；preflight 无检查/估费注册；无 SSE；`beat_schedule={}` | 核心生成闭环缺失；任务无法取消/重跑/批量 | G2–G11 |
| 审片与渲染 | `review` 仅 models；`erik_review/shot_version/shot_comment` 无写路径；渲染只有单源视频导出，无按分镜 `shot_versions` 合成；无 SRT 文件；通知仅最小写入 | 审片/版本/成片交付缺失 | R1–R7（R6 复用导出流水线） |
| 运营与安全 | 无运营后台 API/UI、任务重投、熔断、break-glass、审计查询、成本看板；无定时维护/生命周期；无 `readyz`/`metrics`/结构化日志/Sentry；无备份脚本；无 2FA/验证码/字段加密/outbox；无安全/E2E 套件；运行库仍为 superuser `app` | 不可安全生产运营；不可试点 | O1–O8、S1–S8、T4 |
| 前端 | `frontend/` 不存在；v1.3.0 导出/字幕拖拽编辑器与 v1.3.1 开关管理 UI 也未实现 | 产品无可视化界面，MVP 不可交付 | FE1–FE11 |
| 商业化 | `erik_subscription` 仅建表；无套餐管理/月度 credits 发放/支付/发票 | 无法收费与续费运营 | B1、B2 |
| 环境与文档 | `.env.example` 缺 v1.2+ 新键（`CREDENTIAL_ENC_KEY`、`API_RATE_LIMIT_*`、`RATE_LIMIT_FAIL_CLOSED`、`CLAMAV_*`、`S3_PRESIGN_MODE`、`S3_UPSTREAM`、`S3_PUBLIC_ORIGIN`、`TRUSTED_PROXIES`、`SMTP_*` 等；当前会话权限不可编辑）；规划/文档基线已本文件更新 | 新环境按样例部署失败 | D5、Px2 |
| 真实与双栈验证 | 真实 image/video/tts 适配器只有 mock/default；**内容审核仅 `moderation_mock`，无真实审核 provider**；oss 与 ClamAV 实机未联调；ASR 真实适配器未契约测试 | 试点阻塞；合规审核不可用于生产 | L1–L6、T2、S7 |
| 大文件上传 | 上传默认上限 200MB，nginx `:8090` 请求体限制 512m；无分片/断点续传 | 8K / 长源视频导出场景上传失败 | A9 |
| 异步回调 | 视频两段式仅轮询（beat 10s），无供应商回调/Webhook 入口与验签去重 | 并发 >200 或轮询延迟 >30s 时触及架构扩容阈值 | G12 |
| 数据生命周期 | 高增长任务/尝试/账本/通知表无分区/归档执行；无租户注销/删除/匿名化、留存/法律保留、审计 WORM | 数据增长、隐私合规与租户退出无法闭环 | O9、O2、G9 |
| 前端交付与 CI/CD | FE 任务只覆盖应用；无前端静态托管/CI job/staging/部署回滚/迁移门禁 | 前端无法持续交付与验收 | Px7、Px2、Px3 |
| 可观测告警与高可用 | 有 O3 指标规划但无告警规则/值班/状态页；仅 Redis HA，缺 PG/RabbitMQ/对象存储跨区容灾 | 故障发现与恢复能力不足 | O10、T6 |
| 商业化运营 | 缺信用包/优惠券/阶梯计费/税票/催收/退款/对账/成本异常告警 | 收费、开票与财务对账不可闭环 | B3 |
| 企业集成与开放能力 | 无服务账号/API Key/出站 Webhook；SSO/SCIM/多级审批仍为 Phase 3 未排期 | B 端/机器集成与生态受限 | S9、S11（SSO/SCIM） |
| 产品分析与模板体系 | 验收指标无埋点/分析管线；无提示词/风格/镜头模板与评估集 | 试点度量与生成质量复现困难 | Px8、O11 |
| 企业身份与数据驻留 | 无 SSO/OIDC/SAML、SCIM、租户 KMS/BYOK、数据驻留/多区域 | 企业客户合规接入受限 | S11（Phase 3） |
| 渐进发布与质量/发布工程 | 无租户/比例灰度与自动回滚；缺持续性能/模糊/混沌/覆盖率门禁、蓝绿/零停机/迁移演练 | 发布风险不可控、质量退化难发现 | D7、D8、D9（Phase 2/3） |
| 法务与数据保护治理 | 缺隐私政策/条款/DPA/RoPA/同意/泄露通知/许可登记/security.txt；无试点运营 SOP/状态页/公告/支持值班 | 合规与试点运营无法闭环 | Px10、O14 |
| 模型生命周期与全局搜索 | 缺模型下线/价格变更/供应商数据条款治理；仅资产列表简单搜索，无全局全文/语义检索 | 模型变更不可控、素材检索受限 | L8、A11（Phase 2/3） |

### 2.3 技术债与安全缺口清单（从代码核查与上一版计划汇总）

| # | 缺口/债务 | 归属任务 |
|---|---|---|
| 1 | 应用层敏感字段加密缺失（除 provider 凭据外），密钥轮换/KMS/Vault 无抽象 | S1 |
| 2 | 无验证码/人机校验、无 IP 风险控制/黑名单、无 WAF | S2 |
| 3 | 管理端/owner 无 2FA，`/admin/*` 仅 JWT + break-glass 审计 | S3 |
| 4 | Redis 单点；缓存无启动预热/击穿指标；敏感端点限流可选 fail-closed | S6、T3 |
| 5 | 生产运行时 DB 角色仍为超级用户 `app`（`with_tenant` 靠 `SET LOCAL ROLE app_rls`，但 `SessionLocal` 旁路存在） | T4 |
| 6 | 真实图像/视频/TTS 供应商 adapter 仅有 mock；ASR 仅 OpenAI 兼容；LLM 适配器无契约 fixture | L1–L5 |
| 7 | oss 未实机验证；`/media/` 网关能力未做统一签发；`MEDIA_SIGN_SECRET` 生产约束已加 | T2、D3、A3 |
| 8 | 已提供可选 `SMTP_*` 适配器（无配置时 `ConsoleMailer`，body 已脱敏），但仍无 outbox/失败重试与真实通道验证 | S4 剩余 |
| 9 | 备份/恢复/校验脚本与演练、runbook 缺失；依赖/镜像/CVE 扫描缺失 | O4、T5、S7 |
| 10 | 测试文件超 500 行：`test_tenant_rbac.py`(973)、`test_credentials.py`(814)、`test_models_catalog_seed.py`(761)、`test_auth_email_flows.py`(738)、`test_model_admin.py`(718)、`test_auth.py`(506) | D1 |
| 11 | 导出/ASR 未接入 G1 预扣；`create_hold` 无生产调用；月度 credits 发放、订阅/套餐无写路径 | G2/G11、B1 |
| 12 | 导出为单源视频加工，无分镜合成；无 BGM/混音/封面派生；无平台 OAuth 直传 | R6a/R6b、R8、R9 |
| 13 | 前端 0 代码（含 v1.3.0 编辑器、v1.3.1 开关 UI）；FE2 需后端 refresh Cookie + CSRF、`/me` 返回 `is_platform_admin` | FE1–FE11 |
| 14 | 无 E2E 验收、无安全回归套件、无 SLO/容量基准、无数据导出/审计导出 | O7、O5a/O5b、Px5、O8 |
| 15 | `docs/openapi.json` 已同步 91 paths；`.env.example` 与文档/配置靠人工同步 | Px1、Px2、D5 |
| 16 | `render` worker 无外网隔离/资源限额；compose 缺 worker-image/video/check/media | T1 |
| 17 | 业务关停开关仅平台级，无租户级开关与前端管理界面 | FE10c（租户级可另行评估） |
| 18 | 导出下载走 S3 预签名（绕过 nginx `/media/`）；媒体访问审计与统一签名待 A3 收口 | A3 |
| 19 | 内容审核 provider 仅 mock；无审核策略版本与真实审核 SLA | L6 |
| 20 | 上传 200MB/nginx 512m 限制，无分片/断点续传 | A9 |
| 21 | 视频任务仅轮询，无 Provider 回调/Webhook 验签去重 | G12 |
| 22 | 高增长表无分区/归档执行；无租户删除/匿名化、留存/法律保留与审计 WORM | O9、O2 |
| 23 | 无前端静态托管/CI job/staging/部署回滚/迁移门禁 | Px7 |
| 24 | 无告警规则/值班/状态页/事件响应；无 PG HA/读副本/对象存储跨区容灾 | O10、T6 |
| 25 | 计费运营缺信用包/优惠券/阶梯计费/税票/催收/退款/对账/成本异常 | B3 |
| 26 | 无服务账号/API Key/出站 Webhook 签名与重试 | S9 |
| 27 | 产品分析/验收度量无埋点；无提示词/模板库与评估集 | Px8、O11 |
| 28 | 无企业 SSO/SCIM、租户 KMS/BYOK、数据驻留 | S11 |
| 29 | 无渐进发布/Canary；缺质量工程门禁（性能/模糊/混沌/覆盖率/前端 E2E）与零停机发布/迁移演练 | D7、D8、D9 |
| 30 | 缺法务/隐私/DPA/RoPA/DSR 文档与许可登记；无试点运营包 | Px10、O14 |
| 31 | 无模型生命周期治理；无全局全文/语义搜索 | L8、A11 |

---

## 3. 功能深拆到可执行任务（125 项）

### 3.1 编号与字段约定

- 沿用原编号（A3–A9、G2–G12、R1–R9、O1a/O1b、O2–O11、FE1–FE10c、S1–S9、L1–L6、T1–T6、Px1–Px8、D1–D5、B1–B3）：**已交付** F1–F12、M1–M6、P1–P7、A1–A2、G1、R5a、S5（仅 `/me` 平台管理员标记归 FE10b）；未交付 G5 拆为 G5a/G5b/G5c、R6 拆为 R6a/R6b、O1 拆为 O1a/O1b、O5 拆为 O5a/O5b、FE10 拆为 FE10a/FE10b/FE10c；第一轮新增 G11、R5b、R8、R9、O8、FE11、L5、D5、B1、B2；第二轮新增 A9、L6、Px7、G12、O9、O10、O11、T6、B3、S9、Px8。
- 每项格式：`**ID 名称** — 优先级 · 依赖 · 人日` / `目标/范围/文件/接口` / `验收` / `测试/风险回滚/文档`。优先级：P0=本版本出口必需；P1=版本质量/安全/试点必需但可滑 1 迭代；P2=可滑至下一版本。
- 估算是单写者净开发+测试人日，不含评审等待；文档同步已计入各任务或由 Px2 统一校验。

### 3.2 资产库（A3–A12）

**A3 媒体网关落地** — P0 · 依赖 F4,F1 · 2.0d
- 目标/范围/文件/接口：新建 `backend/app/core/media.py`（`sign_media_url(storage_key, ttl_s=600)`、`verify_media_token(key, exp, method, token)`、`media_token`）；定稿 `deploy/nginx/nginx.conf` `/media/`（`secure_link`、`secure_link_md5 "$secure_link_expires$uri <secret>"`、Range、`Cache-Control: private, max-age=300`、`X-Content-Type-Options: nosniff`）；token=`base64url_nopad(md5(f"{exp}/media/{key} {secret}"))`；应用层强制 `ttl_s<=600`；将现有 `GET /render-jobs/{id}/download` 302 目标切到统一 `/media/` 签名（保留现有响应码与审计，可配置回退 S3 presign）。
- 验收：Given 已上传对象 When 生成 URL 经 8080 GET Then 200，带 Range Then 206；篡改 key/exp/method 或过期 → 403；`ttl_s>600` → `ValueError`；`verify_media_token` 常量时间；经 8090 上传后 `/media/` 可读；导出下载 302 到 `/media/...` 且审计。
- 测试/风险回滚/文档：单测签名向量/篡改/过期/TTL 上限；集成走 nginx 8080+8090；架构测试断言 nginx 含 `secure_link` 与安全头。风险：nginx 配置错误 403/502 → 测试 compose 验证，移除 `/upload/` 旧路由并保留 S3 回退；回滚回退 nginx.conf+media.py。更新 `docs/architecture.md` §6、`docs/deploy/docker.md`；无新端点。

**A4 Asset/AssetVersion CRUD 与引用保护** — P0 · 依赖 A1,F11,F9 · 3.0d
- 目标/范围/文件/接口：新建 `asset/_asset_service.py`；扩展 `asset/router.py`、`asset/schemas.py`。端点 `GET/POST /api/v1/assets`、`GET/PATCH/DELETE /assets/{id}`、`POST /assets/{id}/restore`、`GET/POST /assets/{id}/versions`、`POST /assets/{id}/versions/{vid}/activate`；`asset_type ∈ {character,scene,prop,costume,style}`；`create_version` 先 `SELECT … FOR UPDATE` 锁 asset 行后 `version_no=max+1`，首版自动 current；`activate_version` 返回 `{affected_shots}`（按 `character_ids/prop_ids/costume_ids/scene_asset_id` 查未删镜头）；`ref_images[].storage_key` 必须同租户且 `erik_upload.status='ready'`，role ∈ {turnaround,front,side,face,layout,key}，否则 422 `REF_IMAGE_NOT_READY`；被未删镜头引用时 DELETE → 409 `ASSET_IN_USE`；软删/恢复写 audit。
- 验收：Given 两并发事务建版本 Then `version_no` 连续不重复；Given 未 ready/跨租户 upload 作 ref_image Then 422；Given 被镜头引用 Then DELETE 409，解除后可删；Given 激活 Then 响应含受影响镜头；跨租户/软删按 ID → 404。
- 测试/风险回滚/文档：集成 CRUD/行锁版本号/激活影响面/删除保护/跨租户/软删恢复；全部走 `with_tenant`。风险：affected_shots 查询性能 → 依赖现有 GIN 索引；回滚仅回退服务与路由（无新迁移）。更新 openapi、`docs/features.md` 资产库状态。

**A5 授权记录与生成前授权校验** — P0 · 依赖 A4,A1 · 2.0d
- 目标/范围/文件/接口：新建 `asset/consent_service.py`；扩展 `asset/router.py`、`asset/schemas.py`。端点 `GET/POST /assets/{id}/consents`、`PATCH /assets/{id}/consents/{cid}`；`consent_type ∈ {likeness,voice,copyright}`、`status ∈ {valid,expired,revoked}`；`document_storage_key` 必须 `erik_upload.status='ready'` 且 `purpose='license_doc'`；`has_valid_consent`（valid 且未过期，按租户日期）；`require_valid_consent` → 422 `CONSENT_REQUIRED`；`require_asset_consents_for_shot`：`real_person=True` 角色需 likeness，`licensed=True` 服装需 copyright。
- 验收：Given 过期/撤销/缺失授权 When 绑定或生成 Then 422 `CONSENT_REQUIRED`；Given 有效授权 Then 通过；Given 授权书未 ready Then 422；状态变更写 audit；跨租户 404。
- 测试/风险回滚/文档：集成 CRUD/过期判定（单测当天边界）/document 校验/绑定前校验/跨租户。风险：授权到期后任务被阻断属预期，文案需明确；回滚回退 consent_service 与路由。更新 openapi、features 合规。

**A6 镜头资产绑定与状态流转** — P0 · 依赖 A4,A5,P3,P7 · 2.5d
- 目标/范围/文件/接口：新建 `storyboard/bind_service.py`、`generation/state_machine.py`（首建 `transition_shot(session, shot_id, expect: set[str], to: str, **fields) -> bool`，CAS `UPDATE … WHERE status = ANY(:expect)`）；扩展 `storyboard/router.py`、`storyboard/schemas.py`。`POST /api/v1/shots/{id}/bind-assets {character_ids, scene_asset_id, prop_ids, costume_ids, ref_image_ids}`；校验类型/同租户/ref_image 属于绑定资产版本（422 `INVALID_ASSET_BINDING`）/授权；`locked` → 409 `SHOT_LOCKED`；状态需 ∈ {draft, storyboard_ready, assets_bound}；成功写字段、`rev+1`、`transition_shot(to='assets_bound')`；向 P7 注册 `SHOT_NOT_BOUND` preflight check。
- 验收：Given 合法绑定 Then status=`assets_bound`、rev+1、audit；Given 角色传 prop/跨租户/ref_image 不属于绑定资产 Then 422；Given real_person 缺授权 Then 422 `CONSENT_REQUIRED`；Given approved 状态重绑 Then 409 `STATE_CONFLICT`；Given 锁定 Then 409；Given 未绑定镜头 preflight(generate) Then blocker `SHOT_NOT_BOUND`。
- 测试/风险回滚/文档：集成状态矩阵+CAS 并发单测；`transition_shot` 为 G3 共享入口，G3 只扩展 ALLOWED 表不动签名。风险：CAS 与并发 PATCH 冲突 → 返回 409 可重试；回滚仅回退路由/服务。更新 openapi、features 状态机。

**A7 media.derive 派生媒体与隐式元数据** — P1 · 依赖 A1,F6,A4 · 2.5d
- 目标/范围/文件/接口：新建 `core/ffmpeg.py`（`run_ffmpeg(args, timeout_s)` 参数列表、无 shell、`-protocol_whitelist file,pipe`、`FFMPEG_BIN`、`has_ffmpeg()`，可复用 v1.3.0 的 ffmpeg 执行工具）、`asset/derive_service.py`、`workers/tasks/media.py`、`tests/fixtures/mock.png`。`derive_asset_version_derivatives` → `thumb`(512 webp)/`normalized`(2048)；`derive_shot_outputs` → keyframe `thumb`、video `poster`/`preview`(h264+aac 720p faststart)，写 `erik_shot_version.outputs`；隐式 AI 元数据写 XMP/EXIF（`Software=ai-short-drama`、`Comment=task:attempt:content:`）与 mp4 `comment=`；Celery `media.derive(entity_type, entity_id)` → media 队列，失败重试 ≤2 且不阻塞主状态机。
- 验收：Given 资产参考图 Then thumb/normalized 可由 Pillow 打开且元数据含内容编号；Given mock.mp4 shot_version Then poster/preview 存在，ffprobe 编码 h264/aac 且 metadata 含 content；Given 文件名含 `; rm` Then 仅作为参数传递；无 ffmpeg 测试 skip。
- 测试/风险回滚/文档：`@pytest.mark.ffmpeg` 集成 + `run_ffmpeg` 注入拒绝单测。风险：镜像缺 ffmpeg/字体（render 需要）→ T1/O4 镜像检查；回滚回退任务路由，产物可重生成。更新 architecture §6、features。

**A8 资产搜索/引用统计** — P1 · 依赖 A4,P3 · 2.0d
- 目标/范围/文件/接口：新建 `asset/query_service.py`；扩展 `asset/router.py`。`GET /api/v1/assets?type=&project_id=&tag=&q=&limit=&cursor=` → `{items:[{...,usage_count}], next_cursor}`（项目内+租户共享 `project_id IS NULL`，`(created_at,id)` 倒序）；`GET /assets/{id}/references`；`usage_count()`。
- 验收：Given type/tag/q 过滤 Then 正确且 cursor 翻页无重复/无遗漏；Given 资产被 2 个未删镜头引用 Then usage_count=2 且 references 列 2 镜头；软删镜头不计；跨租户 404。
- 测试/风险回滚/文档：集成分页边界/过滤/引用统计/软删。风险：大表 ILIKE 慢 → 记入扩容项（trigram 索引）；回滚回退 query_service。更新 openapi。

**A9 大文件分片上传与断点续传** — P1 · 依赖 A1,A2,A3 · 2.5d
- 目标/范围/文件/接口：扩展 `core/storage.py`、`asset/_service.py`、`asset/router.py`、`asset/schemas.py`：S3 Multipart Upload（MinIO/`erikwang2013/oss` 兼容）init/upload-part/list/complete/abort；`erik_upload` 增 `multipart_upload_id`/分片进度（或独立分片表，RLS/迁移）；`POST /uploads/presign` 支持 `multipart` 模式与分片签名、`POST /uploads/{id}/parts` 生成分片预签名、`POST /uploads/{id}/complete` 汇总 ETag/尺寸并校验总大小 ≤ 声明与配额；断点续传（查询已上传分片）；协调 nginx `:8090` `client_max_body_size`/分片大小（建议 ≥5MB 分片，单请求低于上游限制）；未完成分片超时清理（O2/G9 联动）。
- 验收：Given 8K/长源视频 >200MB Then 可分片上传、中断后仅补传缺失分片并完成；Given 单片超限/总大小超配额/跨租户 upload_id Then 422/409/404；Given 超时未完成分片 Then 清理且不占配额；Given 旧单段上传客户端 Then 兼容；Given `upload.scan` Then 合并后的对象正常扫描/审核。
- 测试/风险回滚/文档：单测分片签名/续传状态机/配额；集成 MinIO multipart + nginx 代理（大文件夹具或 mock）；风险：oss multipart 语义差异 → T2 验证并保留单段回退；回滚隐藏 multipart 端点，旧客户端可用。更新 openapi、features §13/上传、deploy docker（nginx/上限）、architecture §6。

**A10 资产/模板批量导入导出、项目复制与素材版权库** — P2 · 依赖 A4,A8,R8 · 2.5d
- 目标/范围/文件/接口：资产/模板批量导入导出（CSV/Excel/JSON/ZIP + 校验/去重/错误报告、异步任务进度）；项目/剧集复制（跨项目/模板化复制分镜与对白，冲突策略）；素材库：BGM/音效/模板资产类型、版权/许可元数据（author/license/expiry/source）、到期提醒（通知 R7）与引用保护；导入模板下载；审计与配额；前端批量操作入口（FE6/FE11 扩展）。
- 验收：Given 合法 CSV/JSON 批量导入 Then 生成资产/模板并可逐行报告错误，失败回滚或部分成功策略明确；Given 项目复制 Then 新项目/剧集/分镜/对白独立且资源引用正确；Given 素材版权到期 Then 提醒并阻断过期素材生成/导出；Given 未授权素材引用 Then 422/409；审计齐全。
- 测试/风险回滚/文档：集成导入导出/复制/版权校验/权限；单测解析与错误报告；风险：大文件批量导入 → 异步任务+大小/行数上限；回滚停用批量入口，保留既有数据。更新 openapi、features、schema、architecture §6。

**A11 全局搜索与语义检索** — P2 · 依赖 A8,P3,G7 · 3.0d
- 目标/范围/文件/接口：新增 `core/search.py` / `search/` 模块：Postgres 全文检索（`tsvector`/GIN）与 `pg_trgm` 模糊匹配覆盖项目、剧集、剧本、镜头、对白、资产与文字叠加；可选 `pgvector` 语义检索（资产/镜头描述 embedding，独立索引表，经 `providers/` 调用 embedding 模型）；增量索引（触发器或 outbox/异步重索引）、搜索 API（q/type/project/filter/cursor）、权限与 RLS 过滤、结果高亮与排序、性能上限/超时；不暴露跨租户结果。
- 验收：Given 全租户搜索 Then 仅返回本租户/有权项目结果；Given 中英文关键词/模糊匹配/过滤 Then 相关结果与分页正确；Given 索引异步更新 Then 最终一致可观测；Given 新数据进入 Then 索引自动更新；Given embedding 模型不可用 Then 退化到全文检索（不阻断）；Given 大结果集 Then 有上限和超时保护。
- 测试/风险回滚/文档：单测查询构建/权限/分页/高亮；集成索引同步/跨租户/降级；风险：索引表膨胀 → 分区/保留期与重建脚本，pgvector 成本评估后启用；回滚关闭语义检索/回退 FTS 端点（保留原 A8 列表搜索）。更新 architecture §3/§6、features、openapi、schema。

**A12 内容/项目导入迁移工具** — P2 · 依赖 A10,P2,P3 · 2.5d
- 目标/范围/文件/接口：新增 `project/import_service.py` 与 CLI/API：导入 Fountain/Final Draft/CSV/剪映（CapCut）草稿等剧本/分镜/对白/资产元数据（映射到 episode/scene/shot/dialogue/asset）；导入预览、校验报告、冲突映射与幂等重试；项目导出包（JSON/ZIP，含元数据与对象清单，可选脱媒）；竞品迁移指南；异步任务进度与审计；前端导入向导入口（FE4/项目列表扩展）。
- 验收：Given 合法 Fountain/Final Draft/CSV 文件 Then 生成项目/剧集/场景/镜头/对白并可审阅确认；Given 非法格式/超大文件 Then 明确错误/行级报告不污染现有项目；Given 重复导入 Then 幂等或冲突提示；Given 导出包 Then 可回导且引用一致（媒体可按策略排除）；Given 跨租户 Then 拒绝；操作审计。
- 测试/风险回滚/文档：单测解析器/映射/幂等；集成导入导出往返；风险：剪映草稿格式不稳定 → 先支持 Fountain/Final Draft/CSV，剪映标记 beta 并独立解析器；回滚停用导入入口，保留已导入数据/导出包。更新 openapi、features、architecture §6、site 迁移指南。

### 3.3 生成流水线与计费（G2–G12，含 G5a/b/c）

**G2 任务编排 prepare_task 与任务 API** — P0 · 依赖 G1,M4,M5,F9 · 2.5d
- 目标/范围/文件/接口：新建 `generation/orchestrator.py`（`prepare_task`）、`generation/router.py`。内部流程：`pg_advisory_xact_lock(hashtext(tid))` → 计数校验 `concurrency`/`max_queued_tasks`（409 `QUOTA_EXCEEDED`）→ `resolve_candidates` → 冻结快照（prompt/refs asset_version ids/候选链/单价/shot_rev）→ `create_task`（idempotency_hash）→ `create_hold`（**首个生产调用方**，`billing_hold` 开关生效）→ 可选 `transition_shot(expect,to)`。端点 `GET /tasks?project_id=&shot_id=&kind=&status=`、`GET /tasks/{id}`（含 attempts[]）、`POST /tasks/{id}/cancel`（queued→canceled+release；running 交由 poll/worker 边界）、`POST /tasks/retry`? 重投归 O1b。
- 验收：Given concurrency=1 第二个 prepare Then 409 `QUOTA_EXCEEDED`；Given 超 max_queued_tasks Then 409；Given 同 `Idempotency-Key` 同 payload Then 返回同 task、异 payload Then 409 `IDEMPOTENCY_CONFLICT`；Given queued cancel Then hold released；Given attempts Then 含 provider/model/cost/耗时/error/provider_job_id；Given `billing_hold` 关闭 Then `create_hold` 返回 503 `FEATURE_DISABLED`；跨租户 404。
- 测试/风险回滚/文档：集成并发配额/幂等/取消/跨租户；单测快照键。风险：并发计数需串行化 → advisory lock；回滚回退 orchestrator/router。更新 openapi、celery-tasks 文档。

**G3 状态机全表、版本写入与 stale** — P0 · 依赖 A6,F6 · 2.5d
- 目标/范围/文件/接口：补全 `generation/state_machine.py` 的 `ALLOWED` 表与 `can_transition`；新建 `generation/version_service.py`（`shot_snapshot`、`write_shot_version`、`update_current_version_outputs`）。`write_shot_version` 锁 shot 行、`stale = erik_shot.rev != shot_rev_at_create or erik_shot.locked`、`version_no=max+1`，非 stale 才更新 `current_version_id` 并允许推进；TTS 合并 outputs 不丢 video；失败回退边按 celery-tasks 状态表。
- 验收：Given 遍历 ALLOWED 全表 Then 合法成功/非法拒绝；Given 两并发写版本 Then version_no 连续；Given 创建后 PATCH 或锁定 Then 新版本 stale=true、current 与状态不变；Given TTS 更新 Then 保留 keyframe/video；Given 重复 `write_shot_version` 同 task Then 幂等。
- 测试/风险回滚/文档：单测状态表穷举+CAS；集成并发版本号/stale/locked/合并。风险：状态边与前端/文档不一致 → 状态图由 ALLOWED 生成并核对 celery-tasks；回滚回退表定义（无迁移）。更新 celery-tasks、features §6。

**G4 keyframe.generate** — P0 · 依赖 G1,G2,G3,A1,A5,A6,A7,P5 · 3.0d
- 目标/范围/文件/接口：新建 `generation/keyframe_service.py`、`workers/tasks/keyframe.py`；`celery_app.py` 路由 `keyframe.generate`→image。要求 `assets_bound`/未锁/未删；快照含 prompt+style prompt+当前资产版本参考图 `storage_key` 列表；缓存 key `sha256(kind|model|prompt|negative|params|ref ids)`，命中同租户 succeeded+审核 passed+policy_version 一致且对象存在 → `cache_hit_task_id`、cost 0、release hold、写版本；候选 ≤2 fallback；输出上传 `tenants/{tid}/projects/{pid}/shots/{sid}/keyframe/{attempt_id}.{ext}` + `add_storage_usage` → `guard_media(output)` → `write_shot_version`（stale：settle+succeed+notify，不推进）→ 否则 `keyframe_generating→keyframe_ready` + settle + `media.derive` 入队 + `publish_event`；全失败 → 回 `assets_bound`、`failed_stage='keyframe'`、release、notify。
- 验收：Given 正常链路 Then `keyframe_ready`、current 版本含 keyframe、attempt succeeded、hold settled、ledger 1 条、对象已传、derive 入队、事件发布；Given 同参数二次 Then 缓存命中无 provider 调用/cost 0/hold released；Given 首选 transient Then 2 attempt 次选成功；Given 输出 BLOCK Then failed `moderation_blocked`、回 `assets_bound`、moderation_record 存在、release；Given 建任务后改镜头 Then stale 分支结算+通知且不推进。
- 测试/风险回滚/文档：MockImageAdapter 集成覆盖 happy/cache/fallback/blocked/stale；风险：大参考图内存 → 单图大小上限+流式；回滚停用端点/路由任务可重放。更新 openapi、features、celery-tasks。

**G5a 视频提交（build_video_task + submit_video）** — P0 · 依赖 G4,G2,G3 · 2.0d
- 目标/范围/文件/接口：新建 `generation/video_service.py`（`build_video_task`、`submit_video`）、`workers/tasks/video.py`；路由 `video.submit`→video。`build_video_task` 要求 `keyframe_ready`，快照含 keyframe `storage_key`、运镜/动作/情绪 prompt、`duration_sec`、候选链、shot_rev；`prepare_task(kind='video', purpose='main_shot', expect={'keyframe_ready'}, to='video_generating')`；`submit_video` claim → 前置校验 → `guard_text(input)` → 缓存命中复用 G5c → `start_attempt` → `adapter.submit_video` → 写 `provider_job_id`、`next_poll_at=now+8s`、`deadline_at=now+25min`；transient fallback / content 终态。
- 验收：Given keyframe_ready Then build 后 `video_generating` 且 hold 存在；Given submit 成功 Then attempt 有 provider_job_id/next_poll_at/deadline_at；Given submit transient Then 第二候选 attempt；Given 非 keyframe_ready Then 409 `STATE_CONFLICT`。
- 测试/风险回滚/文档：集成 MockVideoAdapter submit/pending/fallback；单测时间字段。风险：submit 阻塞 worker → 只允许短调用，超时分类 transient；回滚停用视频端点。更新 celery-tasks、openapi。

**G5b poll_jobs 轮询与超时/取消** — P0 · 依赖 G5a · 2.5d
- 目标/范围/文件/接口：`generation/video_service.py` `poll_due_attempts()`、`workers/tasks/poll_jobs.py`、beat 每 10s。Redis `SET lock:poll_jobs NX EX 30` 单实例；`SELECT … WHERE attempt.status='running' AND provider_job_id IS NOT NULL AND next_poll_at<=now() AND task.status='running' ORDER BY next_poll_at LIMIT 50 FOR UPDATE SKIP LOCKED`；ThreadPoolExecutor(8) 独立 `with_tenant` session、整体 5s 预算；pending/running → next_poll 8–15s；succeeded → 入队 `video.finalize`；failed/deadline → transient 且有候选则新 attempt+submit，否则 attempt failed + task failed + 回 `keyframe_ready` + release + notify；content 不 fallback；task canceled → `adapter.cancel` + attempt canceled + release + 回退。
- 验收：Given 调一次 poll（pending）Then `next_poll_at` 后移；第二次 succeeded Then finalize 入队；Given deadline 超时 Then failed+release+回退+notify；Given 两进程并发 poll Then 仅一个执行；Given task canceled Then provider cancel 被调用且 hold 释放。
- 测试/风险回滚/文档：集成直接调 `poll_due_attempts()`（不依赖 beat）；单测锁/截止。风险：轮询延迟 → 5s 预算+SKIP LOCKED，触达 architecture §12 阈值再拆 poller；回滚停 beat 不影响已提交作业自然到期失败。更新 celery-tasks、architecture §4。

**G5c video.finalize** — P0 · 依赖 G5a,G5b,G3,G4 · 2.0d
- 目标/范围/文件/接口：`generation/video_service.py` `finalize_video`；`workers/tasks/video.py` 路由 `video.finalize`→video。`adapter.fetch(job_id)` → 上传 `…/shots/{sid}/video/{attempt_id}.mp4` + storage usage → `guard_media(output)` blocked → task failed/回 `keyframe_ready`/release；通过 → `write_shot_version` → 非 stale 才 `video_generating→video_ready` + settle + succeed + `media.derive('erik_shot_version')` + event；幂等（重复 finalize 不重复结算/写版本）。
- 验收：Given submit→poll→finalize Then `video_ready`、outputs.video 存在、attempt succeeded、hold settled、derive 入队、事件发布；Given 输出 BLOCK Then failed、回 `keyframe_ready`、release；Given 重复 finalize Then 幂等；Given stale Then 不推进但结算+通知。
- 测试/风险回滚/文档：集成 MockVideoAdapter fetch 返回仓库已有 `mock.mp4` 夹具；风险：下载大文件 → 临时文件+大小上限；回滚停 poll 后自然消化。更新 openapi、architecture §4。

**G6 tts.generate** — P0 · 依赖 G1,G2,G3,P4,A5,P5 · 2.5d
- 目标/范围/文件/接口：新建 `generation/tts_service.py`（`build_tts_task`、`generate_tts`）、`workers/tasks/tts.py` 路由 `tts.generate`→audio。按 `erik_shot_dialogue` 逐行（空回落 `erik_shot.dialogue`，均空 → 422 `NO_DIALOGUE`）；`real_person`/`cloned_voice` 或带 `voice_id` 行校验 voice consent；不占状态机；每行 attempt + 上传 `…/audio/{attempt_id}.mp3` + `guard_media(output)`；全成功 `update_current_version_outputs(shot, {"audio": lines})`（无 current 则写非 stale 版本）→ settle+succeed+event；任一行 blocked/failed → 整任务失败、清理已上传对象、release。
- 验收：Given 两行不同 voice Then 2 attempt、outputs.audio 2 条（key/voice_id/character_id/duration_sec/attempt_id）、状态不变、settle；Given 无对白行 Then 回退 shot.dialogue；Given 无台词 Then 422 `NO_DIALOGUE`；Given real_person 缺 voice consent Then 422；Given 行输出 BLOCK Then failed `moderation_blocked`、release、状态不变。
- 测试/风险回滚/文档：集成 MockTtsAdapter；风险：部分成功清理残留 → G9 兜底；回滚停端点。更新 openapi、celery-tasks。

**G7 生成端点、单镜头重跑、批量与整集 fan-out** — P0 · 依赖 G2,G3,G4,G5,G6,P3,P7 · 2.5d
- 目标/范围/文件/接口：新建 `generation/generation_router.py`、`workers/tasks/batch.py`（`batch.rerun_shots`）；`main.py` 注册。端点 `POST /shots/{id}/keyframe/generate`、`/video/generate`、`/tts/generate`（`Idempotency-Key`，202 `{task_id}`）、`POST /shots/{id}/rerun {stage}`、`POST /shots/batch-rerun {shot_ids, stage}` → `{tasks, errors}`（单批上限 200）、`POST /episodes/{id}/generate {stages}` → 先 `validate_episode('generate')`（blockers → 409 `PREFLIGHT_FAILED`）再 fan-out。rerun：keyframe 从 ready 阶段回 `assets_bound` 再 build；video 回 `keyframe_ready`；tts 直接 build；continuity 接 R4（未接前 409 `NOT_AVAILABLE`）；locked → 409 `SHOT_LOCKED`；失败回退加 audit。
- 验收：Given 合法状态 Then 202+task+hold+状态推进；Given draft 镜头 Then 409 `STATE_CONFLICT`；Given locked Then 409 `SHOT_LOCKED`；Given batch 混合 Then 逐项 errors 部分成功；Given 整集未确认 Then 409 `PREFLIGHT_FAILED`；Given 幂等重放 Then 同 task_id；Given 业务开关关闭 Then 503 `FEATURE_DISABLED`。
- 测试/风险回滚/文档：集成各端点状态矩阵/批量部分失败/幂等/fan-out 跳过不可推进镜头。风险：批量过大 → 上限 422；回滚下线路由不影响已入队任务。更新 openapi、features。

**G8 SSE 事件流与一次性 ticket** — P1 · 依赖 F1,F10,F9,G2 · 2.0d
- 目标/范围/文件/接口：升级 `core/events.py`（白名单键 `{type, project_id, entity_id, status, error?, ts}`，非法键 `ValueError`；`issue_sse_ticket`、`consume_sse_ticket` GETDEL）；新建 `project/events_router.py`；`main.py` 注册。`POST /projects/{id}/events/ticket`（会员）→ `{ticket, expires_at}`；`GET /projects/{id}/events?ticket=` `text/event-stream`、15s ping、断开清理；ticket 30s 单次且绑定 project/user/tenant。
- 验收：Given ticket 第二次/过期 Then 401 `INVALID_TICKET`；Given 跨项目 ticket Then 403；Given 发布事件 Then 收到且仅白名单字段；Given payload 含 `storage_key/url/token` Then `ValueError`；跨租户用户取票 404。
- 测试/风险回滚/文档：集成单次票/跨项目/收事件/载荷卫生；单测白名单。风险：SSE 占连接 → 独立流式路由，阈值 2k 连接（architecture §12）；回滚保留旧 `publish_event` 签名。更新 openapi、architecture §4/§7。

**G9 存储生命周期清理与对账** — P1 · 依赖 A1,G3,M5,F6 · 2.5d
- 目标/范围/文件/接口：新建 `generation/storage_service.py`（`cleanup_tenant`、`reconcile`）、`workers/tasks/storage_lifecycle.py`，beat 每日；`core/config.py` 增 `KEEP_SHOT_VERSIONS=20`、`FAILED_OUTPUT_TTL_DAYS=7`、`TASK_PAYLOAD_RETENTION_DAYS=30`；`scripts/storage_reconcile.py`。保留最近 N 版（current 永留）并删旧对象/扣 `storage_bytes`；failed/canceled 任务 7 天后清 output/raw_key；30 天后清 prompt/input_snapshot；孤儿对象（>24h 未被引用，含 v1.3.0 导出/字幕产物）删除；`reconcile` 只报告 `{missing_objects, orphan_objects}`；支持 `DRY_RUN`。
- 验收：Given 25 版含最老 current Then 清理后剩 20、旧对象删、storage_bytes 降；Given failed 8 天前 vs 2 天前 Then 前者清后者留；Given 31 天前 succeeded Then prompt/snapshot 置空；Given 25h 孤儿（含 export final）Then 删、新对象留；`reconcile` 报告准确。
- 测试/风险回滚/文档：集成注入 `now_fn` + MinIO list；风险：误删 current/render 快照 → 保护集合+dry-run 先行；回滚 `DRY_RUN=true`。更新 architecture §6、deploy docker、runbook。

**G10 Preflight 生成侧检查接入** — P0 · 依赖 P7,A5,A6,G1,G2 · 1.5d
- 目标/范围/文件/接口：新建 `generation/preflight_checks.py`（`main.py` import 即注册）。`register_check('generate')` 注册 `check_consents`（`CONSENT_REQUIRED`）、`check_active_tasks`（`TASK_ACTIVE`）、`check_credits`（按镜头 `estimate_credits` 求和填 `estimated_credits`；不足 → `INSUFFICIENT_AVAILABLE_CREDITS`；超预算 → `BUDGET_EXCEEDED`）；同步 `register_estimate`；同时为 `render` action 注册镜头状态/输出/审核检查（供 R6a 复用）。
- 验收：Given 确认+绑定+有余额 Then blockers=[] 且 estimated_credits>0；Given 缺授权/活跃任务/余额不足/超预算 Then 对应 blocker；纯读无副作用（不写 hold/task）。
- 测试/风险回滚/文档：集成 5 类 blocker+估算；风险：估费与实际价格变动 → 仅提示，权威校验在 G1/G2；回滚移除注册 import。更新 features（响应不变）。

**G11 导出/ASR 计费接入与成本对账** — P1 · 依赖 G1,G2,R6a,F1 · 2.0d
- 目标/范围/文件/接口：扩展 `billing/service.py`/`billing/estimate.py` 的导出与 ASR 计量（按视频时长/帧数/音频时长单价，`unit ∈ {second, frame, request, 1k_tokens}`），将 `create_hold/settle_hold/release_hold` 接入 v1.3.0 的 `render/export_service.py` 与 `render/overlay_service.py`/`workers/tasks/captions.py`（以及 G4–G6 的生成任务；G2 提供 `prepare_task` 接入点）；任务成功结算（ledger kind=consume 唯一）、失败/取消/`feature_disabled`/审核拦截释放；导出/字幕创建前通过 `/pricing/estimate` 返回预估；新增 `export`/`asr` 默认单价 seed；`/projects/{id}/costs` 覆盖导出/字幕成本；告警与每日上限一致。
- 验收：Given 创建导出/转写任务 Then 同事务写 hold（available 减少）；Given 渲染/转写成功 Then settle 且仅一条 consume ledger；Given 失败/功能关闭 Then release 恢复 available；Given 20 并发创建 Then 不超 available；Given 预估接口 Then 与实际结算口径一致（单位/舍入）；Given 重复结算/回调 Then 幂等。
- 测试/风险回滚/文档：集成并发/幂等/差额/释放/开关关闭；单测单位换算与舍入；与 G1 现有测试回归。风险：历史无 hold 数据兼容 → 迁移前已存在任务不追溯；回滚保留 hold 表并可停用新计费路径。更新 openapi（estimate/usage 字段说明）、features §8、celery-tasks。

**G12 Provider 异步回调与 Webhook 接入** — P1 · 依赖 G5a,G5b,F10 · 2.5d
- 目标/范围/文件/接口：新增 `providers/webhooks.py`、`generation/webhook_router.py`：`POST /api/v1/providers/webhooks/{provider_code}`（验签：HMAC/签名头+时间戳防重放，secret 加密存于 provider config/credential，错误 401/403 不泄漏细节）；事件去重表/Redis key（provider_job_id+event_id TTL）；状态映射 pending/running/succeeded/failed/canceled 到 attempt/task，幂等入队 `video.finalize`/失败处理；与 G5b 轮询状态 CAS 协调（同 attempt 终态只处理一次）；provider `webhook_enabled`/secret 轮换、管理端事件日志；无 webhook 供应商继续走 G5b 轮询（降级兼容）；请求体大小/速率限制与审计（不含媒体内容/密钥）。
- 验收：Given 供应商回调 succeeded Then 去重后入队 finalize 且状态只推进一次；Given 重复/重放/伪造签名 Then 401/幂等不重复扣费；Given 回调先于 submit 返回 Then 安全缓存或忽略并可被轮询兜底；Given 无 webhook 配置 Then 轮询行为不变；Given 并发回调与 poll 同时发生 Then 终态一致不双结算。
- 测试/风险回滚/文档：单测验签/时间戳/去重/状态映射；集成回调→finalize 幂等 + 与 poll 竞争；风险：供应商签名协议差异 → 每 provider 独立签名策略；回滚关闭 webhook 路由，轮询兜底。更新 architecture §4/§5/§12、celery-tasks、model-gateway、deploy docker（webhook 配置/暴露）。

### 3.4 审片与渲染（R1–R15，含 R5b/R6a/R6b）

**R1 审片流程（提交/队列/通过/驳回/需修改）** — P0 · 依赖 G3,G8,G1,F9 · 3.0d
- 目标/范围/文件/接口：新建 `review/_service.py`、`review/router.py`、`review/schemas.py`（models 已有）。`submit_review` 要求未删未锁 `video_ready` 且 current 非空 → `video_ready→review_pending` + 建 review + notify reviewer/producer + event；端点 `POST /shots/{id}/submit-review`、`GET /reviews?status=&project_id=&target_type=`、`GET /reviews/{id}`、`POST /reviews/{id}/approve`、`/reject {comment?, reason_code, back_to}`、`/request-changes {…}`；`reason_code ∈ {consistency,quality,content,other}` 必填 422；`back_to ∈ {storyboard,keyframe,video}` → 回对应状态；非 pending 再操作 409；权限 `project:review`；通知创建者。
- 验收：Given video_ready Then submit → `review_pending`+pending review+通知；Given approve Then `approved`+reviewer 记录；Given reject 缺 reason_code Then 422；Given reject back_to=video Then 回 `video_ready`+review rejected+通知；Given 重复操作 Then 409；非 reviewer 403；跨租户 404。
- 测试/风险回滚/文档：集成状态/权限/通知/跨租户。风险：审批与编辑并发 → CAS；回滚下线路由，数据保留。更新 openapi、features、celery-tasks。

**R2 版本 API 与恢复** — P0 · 依赖 G3,R1,P3 · 2.0d
- 目标/范围/文件/接口：新建 `review/version_router.py`；`generation/version_service.py` 增 `restore_version`。`GET /shots/{id}/versions`、`GET /shots/{id}/versions/{vid}`、`POST /shots/{id}/versions/{vid}/restore`：未锁校验；目标 snapshot 白名单字段写回 shot + `rev+1`；以目标 outputs `write_shot_version(note="restore from v{n}")` 设 current；当前状态 ∈ {approved, rendered, review_pending} → 回 `video_ready`；写 audit。
- 验收：Given v1/v2 Then 列表倒序且详含 snapshot/outputs；Given restore v1 Then 字段回 v1、新版本 v3 current、note 含 restore、状态回 `video_ready`；Given locked Then 409；跨租户 404。
- 测试/风险回滚/文档：集成恢复/锁定/跨租户。风险：恢复后的资源引用为历史快照 → 不校验存活、审片/生成时按现行校验；回滚仅退接口。更新 openapi。

**R3 审片批注** — P1 · 依赖 F6,P3,G8 · 2.0d
- 目标/范围/文件/接口：新建 `review/comment_service.py`；扩展 review/storyboard router。`GET /shots/{id}/comments`（cursor/resolved 过滤）、`POST /shots/{id}/comments {body, timecode_ms?}`（body 1..2000、timecode≥0）、`PATCH /comments/{id} {body?, resolved?}`（正文仅作者；resolve 项目成员可）、`DELETE /comments/{id}`（仅作者硬删）；audit `comment.*`、event `comment.created`。
- 验收：Given 带 timecode 新增 Then 列表可见+事件；Given 非作者改正文 Then 403；Given resolve Then resolved_at 非空；Given 空/超长 body 或负 timecode Then 422；软删 shot 404；跨租户 404。
- 测试/风险回滚/文档：集成权限/校验/软删/事件。风险：硬删不可恢复（按规格）；回滚下线接口数据保留。更新 openapi。

**R4 连续性规则与 continuity.check** — P1 · 依赖 G2,G3,A4,A5,P3,R1 · 2.5d
- 目标/范围/文件/接口：新建 `modules/v1/continuity/{__init__,rules,service}.py`、`workers/tasks/continuity.py`；`generation_router.py` 接 rerun continuity；路由 `continuity.check`→check。纯函数 `check_shot_rules(shot, prev_shot, assets_by_id)`：R1 服装突变 hard（target keyframe）、R2 轴线 hard（keyframe）、R3 站位翻转 soft、R4 语速>4 字/秒 soft、R5 参考图缺失 hard（bind→`assets_bound`）；`POST /shots/{id}/continuity-check`（要求 `video_ready`、无活跃任务）→ task + `video_ready→continuity_checking` + 入队 202；worker：无 hard → `review_pending` + 自动建 pending review + notify；有 hard → 按最高优先级 target_stage 回退 + `failed_stage='continuity_check'` + 建 review 附 issues + notify；soft 仅记录不阻断。
- 验收：Given 每规则正/反例（空锚点/跨场景不比较/prev=None）Then 判定正确；Given 无违规 Then `review_pending`+review；Given R1 Then 回 `keyframe_ready`+failed_stage+review；Given R5 Then 回 `assets_bound`；Given R4 soft Then 仍 `review_pending` 且 output 含 issue；Given rerun continuity Then 进 `continuity_checking`。
- 测试/风险回滚/文档：单测规则穷举；集成回退/自动 review/rerun。风险：误报回退 → hard/soft 分级+人工兜底，阈值可配；回滚停用 rerun 分支。更新 celery-tasks、features §7。

**R5a 语音字幕与文字叠加（已交付 v1.3.0）**
- 已交付：`erik_video_text_overlay`、ASR（`asr_mock`/`asr_openai`、`captions.transcribe`、`worker-audio`）、手动/ASR 文字 CRUD、PATCH 归一化坐标/锚点拖拽、导出烧录；详见 `docs/features.md` §13。剩余字幕文件/字幕轨由 R5b 承接。

**R5b 字幕 SRT 文件与字幕轨** — P1 · 依赖 R5a,P4,P3,A1 · 1.0d
- 目标/范围/文件/接口：新建 `render/subtitle_service.py`（`format_srt`、`build_cues`、`generate_srt`、`parse_srt`）；`workers/tasks/subtitle.py` 路由 `subtitle.generate_episode`→audio。按镜头 order_no、对白行（空回落 shot.dialogue）或 `erik_video_text_overlay` 生成 SRT；`HH:MM:SS,mmm --> HH:MM:SS,mmm`；`GET /episodes/{id}/captions/srt` 导出（302 或 attachment）；`POST /episodes/{id}/captions/srt/import` 解析 SRT 为 overlay（可替换/追加）；导出参数支持 `subtitle=false` 已存在；多语言预留 language 字段。
- 验收：Given 多镜头多对白/overlay Then 时间轴连续、比例分配、空对白跳过；格式边界（0/超 1 小时/毫秒补零）正确；给定 SRT import Then overlay 行正确、可继续拖动/编辑；对象存在含台词、任务记录存在。
- 测试/风险回滚/文档：单测格式/切分/跨镜头/SRT 解析；集成上传+任务记录；风险：极短台词 0 时长 → 200ms 保底；回滚 R6 `subtitle=false`。更新 features §13。

**R6a 多镜头渲染 API、预设与 Preflight** — P0 · 依赖 G3,R1,P5,P7,G1,A3 · 2.0d
- 目标/范围/文件/接口：在已有单源视频导出（v1.3.0：`/render/platforms`、`/render/presets`、`/episodes/{id}/exports`、`/render-jobs/*`）基础上新建多镜头合成入口：`POST /episodes/{id}/render`（或扩展 `/exports` 的 `source="shots"` 模式，二选一由 TL 在开工前确认）请求 `{preset|platform/resolution/aspect_ratio/fps, subtitle?, bgm?, ai_label?}`；`validate_episode('render')` 注册 `SHOT_NOT_APPROVED`、`MISSING_SHOT_OUTPUT`、`MODERATION_REQUIRED`、`NO_SHOTS`、`SHOT_NOT_RENDERED`（blockers → 409 `PREFLIGHT_FAILED`）；快照按 order_no 冻结 `shot_versions`；要求全部 approved/rendered、有 video output、output 审核 passed；复用 `erik_render_job`（区分 job_type=export|episode）、episode `rendering` 状态、租约/配额/下载逻辑；下载经 A3 `/media/` 签名。
- 验收：Given 未 approve/缺 video/缺审核/无镜头 Then blocker → 409；Given 合法 Then 202+job queued+episode rendering+快照冻结；Given 创建后改镜头 Then 快照不变；Given download Then 302 `/media/...`+审计；单源导出接口兼容不变。
- 测试/风险回滚/文档：单测 preflight；集成 API/快照/下载；风险：`erik_render_job` 现有字段/约束兼容 → 新迁移只加可空列/枚举值；回滚停路由+episode 状态脚本回退。更新 openapi、features、schema 文档。

**R6b FFmpeg 多镜头合成与成片审核** — P0 · 依赖 R6a,R5b,A7,P5,G1,G8 · 3.0d
- 目标/范围/文件/接口：新建 `render/episode_pipeline.py`（复用 `render/ffmpeg_pipeline.py` 的 `run_ffmpeg`/参数白名单/租约与重试模式）与 `workers/tasks/render_episode.py` 路由 `render.episode`→render。阶段：normalize（每镜头按 preset scale+pad、fps、libx264 yuv420p、aac 48k）→ concat → 字幕（`generate_srt`+烧录，字体白名单 `FONT_PATH` 默认 Noto Sans CJK SC）→ 混音（每镜头 TTS + 可选 bgm，amix+loudnorm）→ AI 标识（显式 `drawtext` 右下角+box 文案可配；隐式 mp4 metadata `comment=ai-short-drama render={job_id} content={job_id}` 不可关）→ 上传 `…/render/{job_id}/final.mp4` → `guard_media(direction=output,target_type=render)` blocked → job failed `moderation_blocked`、episode 回 `in_production`、notify；通过 → job succeeded（output_url/duration_ms/render_meta={ffmpeg_version,font,preset,template_version}）+ 快照镜头 `approved→rendered` + episode `rendered` + event + notify + audit；失败 job failed 镜头不变；同 job 重跑覆盖输出幂等。
- 验收：Given mock 片段+approved+passed 审核 Then final 存在、ffprobe 目标分辨率 h264+aac、metadata 含 render id、镜头 `rendered`、episode `rendered`；Given `subtitle=false` 不烧字幕；Given `ai_label.visible=false` Then metadata 仍在；Given 输出 BLOCK Then job failed、镜头不变、episode 回 `in_production`；Given 创建后改镜头 Then 按快照；并发触发单次执行；Given 租约过期 Then 可回收。
- 测试/风险回滚/文档：集成 ffmpeg 全流程/审核阻断/快照/幂等（`@pytest.mark.ffmpeg`）；架构断言 render worker 无外网+资源限额。风险：字体缺失 → 镜像装 fonts-noto-cjk+box 退化；注入 → 参数列表+协议白名单；回滚停 render worker 复用 v1.3.0 导出。更新 architecture §6、features §9、deploy docker。

**R7 通知中心（站内+邮件+偏好）** — P0 · 依赖 F6,F8,G1,F9 · 2.5d
- 目标/范围/文件/接口：在 `core/notify.py` 最小写入（G1 已有）基础上升级：新建 `notification/service.py`、`notification/router.py`、`workers/tasks/notify.py`；迁移 `0007_user_notification_prefs.py`（`erik_app_user.notification_prefs jsonb NOT NULL DEFAULT '{"in_app":true,"email":true}'`）；`notify(session, tenant_id, user_ids|None, kind, payload)`（None→租户 owner/admin；payload 白名单 id/数值键，禁 URL/token/PII）写 notification + email=true 入队；端点 `GET /notifications?unread=true`（cursor）、`POST /notifications/{id}/read`、`/read-all`、`PATCH /me/notification-settings {in_app?, email?}`；worker 幂等 `SETNX email:sent:{id}` TTL 1d、失败重试 3 次；v1.3.1 关停开关对通知发送的边界保持（通知非关停项）。
- 验收：Given notify Then notification 行+邮件任务入队；Given 重复 send_email Then 只发一封；Given email=false 只落站内；Given payload 含 `url/token/email` Then `ValueError`；Given unread/read/read-all Then 生效；Given reject/stale/预算告警/导出结果路径 Then 各产生通知；跨租户 404。
- 测试/风险回滚/文档：集成通知/邮件幂等/偏好/载荷卫生/业务路径；迁移 upgrade/downgrade。风险：邮件外发失败 → 重试+站内兜底，ConsoleMailer 仅 dev；回滚 drop column+停路由。更新 openapi、architecture §4/§7、deploy docker（SMTP）。

**R8 多轨音频、BGM/音效库与封面模板** — P2 · 依赖 R6b,R5b,G9 · 2.0d
- 目标/范围/文件/接口：音频素材资产类型复用 `asset_type=sound`（或 `bgm`）与上传管线；`erik_render_job.params.audio` 支持 bgm storage_key/音量/淡入淡出/人声混音；FFmpeg `amix`/`loudnorm`/`afade` 阶段；封面首帧导出/缩略图（复用 A7 `media.derive`）；片头/片尾模板占位（含 AI 标识保留）；审计与配额。
- 验收：Given 带 bgm 渲染 Then 输出含混音且响度达标；Given bgm 缺失/损坏 Then 预检阻断/任务失败不污染成片；Given 封面请求 Then 生成 poster 对象可签名访问；Given 模板关闭 Then 不插入片头。
- 测试/风险回滚/文档：ffmpeg 集成（含 `@pytest.mark.ffmpeg`）；风险：音轨版权 → 资产授权 copyright 校验；回滚 `bgm=null` 兼容旧参数。更新 openapi、features、architecture §6。

**R9 平台直传发布（OAuth/开放平台）** — P2 · 依赖 R6b,R2,M2/A1,F3 · 2.5d
- 目标/范围/文件/接口：`providers/adapters/publish_*.py` 或 `render/publish_service.py`：管理端配置平台应用凭据（加密存储，复用 `erik_provider_credential`/新表），租户绑定 OAuth 账号；`POST /render-jobs/{id}/publish {platform}` → 异步 publish 任务（上传/分片/刷新 token/失败重试/撤销）；平台清单复用 v1.3.0 20 个预设（先支持已开放 API 的 2–3 家）；审计与配额；不回显 token；完成事件/通知。
- 验收：Given 未绑定账号/未授权 Then 422/409 可读错误；Given 绑定 Then 任务成功记录 platform_video_id；Given token 过期 Then 刷新或提示重授权；Given 平台 5xx Then transient 重试上限并失败通知；Given 审计 Then 不含 token。
- 测试/风险回滚/文档：adapter 单测（mock transport）+集成发布任务；风险：平台 API 审核/配额与合规 → 先 2 家试点、不支持直传的平台保留手动下载；回滚禁用平台开关。更新 architecture §5/§6、features §13。

**R10 视觉一致性校验（人脸/服装/首尾帧）** — P2 · 依赖 R4,G3,A7,L2,L6 · 3.0d
- 目标/范围/文件/接口：新增 `continuity/visual_check.py` 与 `workers/tasks/visual_check.py`（`vision.embed` 类适配器或本地嵌入模型，经 `providers/` 抽象）；对相邻镜头/关键帧/成片做角色人脸相似度、服装主色差异、首尾帧连续性评分；输出 hard/soft issue 与证据（分数/缩略图 key，不含人脸原图外泄），阈值按项目可配（默认 advisory）；复用 `erik_generation_task(kind=continuity_check)` 或新 kind，结果进入审片/连续性面板；人工 override 写 audit；仅在用户授权/合规前提下处理人脸特征。
- 验收：Given 同角色 vs 不同角色参考图 Then 相似度阈值判定符合 golden set；Given 服装主色突变/首尾帧跳变 Then 产生 hard/soft issue；Given 阈值内 Then 不阻断；Given 人工 override Then 记录理由与审片结果；Given 未启用视觉模型 Then 仅规则版 R4 行为不变。
- 测试/风险回滚/文档：golden 样例集单测 + 集成任务/门禁/override；风险：误报/模型偏差 → 默认 advisory 并人工复核调阈值；回滚关闭视觉校验开关（保留 issue 记录）。更新 features §7、architecture §5/§6、celery-tasks、合规说明。

**R11 多候选抽卡与对比** — P2 · 依赖 G4,G5a,G7,G3 · 2.5d
- 目标/范围/文件/接口：`generation/candidate_service.py`：关键帧/视频生成支持 `candidate_count`（1–4，默认 1），同一 shot/stage 生成多个候选 attempt（每个候选独立快照/成本）；候选列表/详情/对比 API（`GET /shots/{id}/candidates?stage=`、`POST /shots/{id}/candidates/{id}/select`）与选择后成为当前版本；成本预扣按候选数计算、失败/审核拦截释放、落选候选产物清理（G9）；对比数据返回缩略图/关键帧/参数/成本差异。
- 验收：Given candidate_count=3 Then 生成 3 个候选、hold 按 3 倍计算、无活跃任务冲突；Given 选择候选 Then current_version 更新、状态推进、audit；Given 全失败/部分失败 Then 成本与状态正确；Given 落选候选超期 Then G9 清理；费用与预估一致。
- 测试/风险回滚/文档：集成候选并发/选择/计费/清理；单测候选状态与幂等；风险：成本放大 → 计划/配额限制候选数并显式提示；回滚将 candidate_count 强制为 1，兼容旧任务。更新 openapi、features、architecture §4、FE7 扩展。

**R12 时间线/多轨编辑与 Lip-sync/多语言配音** — P2 · 依赖 R6b,R8,G6,L4 · 3.0d
- 目标/范围/文件/接口：分阶段：① 时间线编辑数据模型/API（镜头顺序、每镜头入出点 trim、转场、字幕/音乐/音效多轨，`erik_render_job`/新 `erik_timeline` 快照）与导出流水线支持（复用 R6b/R8）；② Lip-sync：新增 provider kind=`lipsync` 适配器（mock + 真实可选）与 `POST /shots/{id}/lipsync` 任务/审核/计费；③ 多语言配音：对白翻译 + 目标语言 TTS（L4/L5）与多语言音频轨导出；人工审校/版本。
- 验收：Given 时间线调整镜头顺序/裁剪/转场 Then 渲染按新时间线输出且字幕/音频对齐；Given Lip-sync 任务 Then 生成对齐口型输出并走审核/计费；Given 多语言配音 Then 每语言生成独立音轨/字幕且可切换；失败可重试/回滚不破坏原成片。
- 测试/风险回滚/文档：单测时间线快照/ffmpeg 参数；集成 mock lip-sync/翻译/TTS；风险：范围大、供应商差异 → 分阶段上线（先时间线/多语言字幕，Lip-sync 可选适配器）；回滚隐藏时间线/Lip-sync 入口，旧渲染兼容。更新 openapi、features §13、architecture §5/§6、celery-tasks。

**R13 协作增强（任务分派/@/审片 SLA/评论已读）** — P2 · 依赖 R3,R7,F9 · 2.0d
- 目标/范围/文件/接口：`erik_shot.assignee_id`/`erik_shot_dialogue`? 以 `erik_shot` 分派 + 任务认领/转派；评论 `@mention`（成员校验、通知）、已读/未读游标、项目活动流（audit/events 聚合摘要）；审片 SLA：待审超时提醒/升级（R7 通知、租户可配时长）、队列筛选 assignee/status；权限与审计。
- 验收：Given 分派给成员 Then 其通知/我的任务可见，非项目成员 403/404；Given @成员 Then 仅成员被通知且不泄漏；Given 审片超 SLA Then 提醒/升级且不重复；Given 已读操作 Then 未读计数正确且跨租户隔离。
- 测试/风险回滚/文档：集成权限/通知/已读/SLA（注入时钟）；单测 mention 解析；风险：通知噪声 → 偏好与合并摘要；回滚隐藏分派/已读字段（兼容增量）。更新 openapi、features、R7 通知载荷白名单。

**R14 通知渠道扩展（IM/短信/企业微信/钉钉/飞书/Slack）** — P1 · 依赖 R7,S9 · 1.5d
- 目标/范围/文件/接口：（第四轮前移：v1.6 试点前至少上线 1–2 家渠道）`notification/channels/` 适配器接口 + 企业微信/钉钉/飞书/Slack/SMS（至少 2 家）实现；租户/用户级渠道配置与加密密钥（复用 S1 加密/S9 Webhook 签名）、模板映射、频率限制/重试/死信、开关与测试发送；通知偏好扩展（按渠道/事件类型）；审计与脱敏（不记录 token/手机号明文之外的必要信息）。
- 验收：Given 配置渠道 Then 测试发送成功、失败重试并可观测；Given 事件触发 Then 按偏好与限额发送且幂等；Given 未授权/关闭渠道 Then 不发送；Given 跨租户配置 Then 隔离且密钥只写不读；Given 日志/审计 Then 无密钥/完整手机号泄漏。
- 测试/风险回滚/文档：mock 渠道单测+集成重试/死信；风险：第三方渠道限流/审核模板 → 频率限制与模板审批说明；回滚关闭渠道按 R7 站内/邮件兜底。更新 openapi、features、architecture §7、deploy docker/env。

**R15 实时协作与在线状态** — P2 · 依赖 R3,R13,FE3 · 2.5d
- 目标/范围/文件/接口：基于 Redis pub/sub/SSE 的项目在线状态与协作事件：在线用户/当前编辑镜头/选择/输入状态（轻量 presence）；评论/审批/锁定变更的实时广播；编辑冲突提示 UX（继续以 shot.rev 乐观锁为权威）；活动流/“正在查看”指示；断线重连/权限校验/去重；前端 composable + 组件（FE5/FE8 扩展）。
- 验收：Given 两用户打开同一项目 Then 互相看到在线状态/焦点镜头；Given 一方编辑锁定/驳回/评论 Then 另一方实时收到并可刷新；Given 并发编辑冲突 Then 乐观锁仍拒绝旧 rev 并给用户明确提示，不静默覆盖；Given 跨项目/跨租户 Then 不串数据；Given 断线重连 Then 状态恢复且无重复事件。
- 测试/风险回滚/文档：presence 事件权限/去重/重连单测+集成；风险：SSE 连接放大 → 复用 G8 ticket/连接上限与降级轮询；回滚关闭 presence，乐观锁与 REST 保持不变。更新 architecture §4/§7、features、openapi、FE 文档。

### 3.5 运营后台、运维与安全（O1a/O1b、O2–O15、O5a/O5b）

**O1a 运营后台 API：租户/冻结/break-glass/审计/成本** — P0 · 依赖 M2,G1,G2,F11,F9 · 2.5d
- 目标/范围/文件/接口：新建 `modules/v1/admin/{__init__,service,router}.py`；`core/permissions.py` 支持 break-glass 下平台管理员带 `X-Tenant-Id`；`main.py` 注册。`GET /admin/tenants?q=`、`GET /admin/tenants/{id}/usage`、`POST /admin/tenants/{id}/freeze|unfreeze`（tenant.status=suspended/active + audit）、`POST /admin/tenants/{id}/break-glass {reason, ttl_minutes<=60}`（Redis `bg:{admin}:{tenant}` TTL + audit `admin.break_glass`；有效期内访问写 audit；缺失 → 403 `BREAK_GLASS_REQUIRED`）、`GET /admin/audit-logs?action=&target_type=&target_id=&from=&to=`（cursor 只读）、`GET /admin/costs?from=&to=`（按日/供应商/模型汇总 cost_amount/credits/margin）；全部 `require_platform_admin`；复用 v1.3.1 `/admin/switches`。
- 验收：Given 非平台用户 Then 403；Given freeze Then 该租户创建任务 403 `TENANT_FROZEN`，unfreeze 恢复；Given 无 break-glass 带 `X-Tenant-Id` Then 403，授权后可访问并写审计、过期失效；Given audit-logs 过滤/cursor Then 正确；Given costs Then 与 generation_attempt 聚合一致。
- 测试/风险回滚/文档：集成权限/冻结/break-glass 过期/审计/成本聚合。风险：break-glass 审计泄漏 → 仅记 reason/ids；回滚移除路由，Redis key 自然过期。更新 openapi、features 运营后台。

**O1b 熔断器与失败任务重投/取消** — P1 · 依赖 O1a,M4,G2,G4,G5 · 2.5d
- 目标/范围/文件/接口：新建 `generation/circuit_breaker.py`（`is_open/record_failure/record_success/set_state`，`cb:{provider_model_id}` 冷却 60s；连续失败≥3 或最近 transient → open）；接入 `text_call.py`、`keyframe_service.py`、`video_service.py` 候选调用前后；`admin/router.py` 增 `GET/POST /admin/circuit-breakers`、`GET /admin/tasks?status=failed`、`POST /admin/tasks/{id}/redispatch`、`POST /admin/tasks/{id}/cancel`。redispatch：镜头阶段 kind 走对应 builder 建新任务；script/storyboard/subtitle/continuity 重置原 task 为 queued 并重新入队。
- 验收：Given open Then 跳过该候选并记录跳过原因；Given close Then 恢复；Given redispatch failed keyframe Then 新任务入队+hold；Given cancel Then 走 G2 语义并 release；非平台 403。
- 测试/风险回滚/文档：集成熔断 open/close/跳过/重投/取消；单测阈值/冷却。风险：Redis 不可用 → fail-open 不阻断生成；回滚手动 close 全部 key+停用调用。更新 openapi、architecture §5。

**O2 定时任务（reaper/purge/分区维护/grant 调度）** — P1 · 依赖 G1,G2,A1,A2,F6,G9 · 2.0d
- 目标/范围/文件/接口：新建 `workers/tasks/maintenance.py`、`workers/tasks/billing_jobs.py`；`celery_app.py` 配置 beat：`workers.reap_stale_tasks` 120s、`maintenance.purge_soft_deleted` 86400s、`maintenance.ensure_audit_partitions` 每月、`billing.grant_monthly_credits` 86400s（逻辑由 B1 提供，先注册调度）。`reap_stale_tasks(now)`：running 任务 started_at < now−2×队列 timeout → failed(transient)+回退+release+notify；attempt running 且 deadline 过期 → 失败；upload scanning >10min → rejected `scan_timeout`；终态 task 遗留 held → release。`purge_soft_deleted`：deleted_at 超 30 天物理删除 project/episode/scene/shot/asset（按外键顺序）+ 删对象 + 逐租户 audit。audit 分区预创建下月分区并检查 orphan default 分区。
- 验收：Given 调早 started_at 的 running task Then failed+回退+release；Given scanning 超 10min Then rejected；Given 31 天 vs 29 天软删 Then 前者物理删除+对象删除；Given 跨月 Then 下月 audit 分区存在；Given beat 启动 Then 各任务按周期注册。
- 测试/风险回滚/文档：集成注入 `now` 时钟；风险：purge 误删 → 先删子表+dry-run 日志；回滚关闭 beat 项。更新 celery-tasks Beat 表、runbook。

**O3 可观测性（结构化日志/trace/指标/Sentry）** — P1 · 依赖 F10,F7,G1 · 2.5d
- 目标/范围/文件/接口：新建 `core/logging.py`（structlog JSON：timestamp/level/service/request_id/trace_id/event）、`core/observability.py`（OTel 可选；Prometheus `task_created_total{kind}`、`task_succeeded_total`、`task_failed_total{kind,error_code}`、`task_duration_seconds`、`provider_call_duration_seconds{provider,model,outcome}`、`credit_consumed_total`、`feature_disabled_total{switch}`；Sentry `send_default_pii=False`、`max_request_body_size="never"`、`before_send` 剥离 Authorization/token/prompt/input_snapshot）；`main.py` 增 `GET /metrics`（内网/令牌保护；`GET /readyz` DB SELECT 1 已交付）；`workers/celery_app.py` `task_prerun/postrun` 绑定并透传 request_id/trace_id；新增依赖 `prometheus-client`、`sentry-sdk[fastapi]`（OTel 可选组）。
- 验收：Given 请求 Then JSON 日志含 request_id；Given 任务入队 Then worker 日志同一 request_id；Given `before_send` 输入含 Authorization/prompt Then 输出剥离；Given 一次任务 Then 指标递增；Given `OTEL_ENABLED=false` Then 不抛错；`/readyz` DB 不可用 503。
- 测试/风险回滚/文档：单测日志/脱敏/指标/readyz；集成 task header 透传。风险：高基数标签 → 标签仅 kind/provider/model/outcome；`/metrics` 仅内网/令牌保护（nginx）；回滚环境开关降级。更新 openapi、architecture §8、deploy docker。

**O4 备份恢复脚本、镜像与 Runbook** — P1 · 依赖 F2,G9 · 2.5d
- 目标/范围/文件/接口：`backend/Dockerfile`（非 root app、固定基础镜像 digest、`uv sync --no-dev`、ffmpeg/fonts-noto-cjk/libmagic、HEALTHCHECK）；`deploy/scripts/backup.sh`（`pg_dump -Fc` 或 pgBackRest + 对象存储镜像/同步 + 清单+校验和，可选加密）、`restore.sh`（先 PG 后对象存储再 `storage.reconcile`）、`verify_backup.sh`（临时库校验）；`docs/ops/runbook.md`（备份恢复/密钥轮换/storage.reconcile/队列积压/熔断/冻结租户/遗留 hold/开关操作/上线检查）；`tests/architecture/test_deploy_artifacts.py`。
- 验收：Given Dockerfile Then `USER app`、无 `:latest`、含字体+ffmpeg；Given 三脚本 Then `bash -n` 通过且 `--help` 退出 0；Given runbook Then 含「备份/恢复/密钥轮换/storage.reconcile/故障处理/业务开关操作」章节；Given 演练环境 Then backup→清空→restore→verify 后数据与对象数一致。
- 测试/风险回滚/文档：架构测试+测试栈恢复演练（临时库/临时桶）。风险：备份未加密/未测恢复 → 演练门禁；回滚脚本只读不影响生产。更新 docs/deploy docker、README 运维、site 部署页。

**O5a 安全回归套件** — P0 · 依赖 A/G/R/O 后端任务 · 3.0d
- 目标/范围/文件/接口：新建 `backend/tests/security/{conftest,test_authz_matrix,test_cross_tenant_idor,test_rls_pool_leak,test_upload_attacks,test_xff_and_ratelimit,test_jwt_tamper,test_soft_delete_scope,test_payload_hygiene,test_hold_shortfall_and_stale}.py`；`pyproject.toml` 增 markers `ffmpeg/e2e/slow`。覆盖：全部含 `{id}` 路由 × 6 角色权限矩阵（枚举 `app.routes`）、跨租户 IDOR 全资源 404、RLS 连接池泄漏、上传攻击（伪装 MIME/SVG/HTML/zip bomb/超大图/未 ready 引用）、XFF+限流 429 Retry-After、JWT 篡改/过期/改密失效、软删 404 与 `/trash`/restore 权限、载荷卫生（事件/通知/审计无签名 URL/token/邮箱）、预扣并发/差额/stale/幂等、业务开关 503 与管理员绕过检查。
- 验收：Given 新路由未挂权限 Then 矩阵测试失败；Given 每个用例 Then Given/When/Then 符合规格；套件本机 `uv run pytest tests/security -v` 全绿，暴露缺口就地修复。
- 测试/风险回滚/文档：本任务即交付套件；CI 接入在 O5b。风险：测试数据污染 → 独立 tenant fixture+清理；回滚禁用单个误报须附 issue 不得静默 skip。更新 architecture §7。

**O5b CI 安全门禁与夜间流水线** — P0 · 依赖 O5a,F12 · 1.0d
- 目标/范围/文件/接口：`.github/workflows/ci.yml` 增 security job（`tests/security -m "not slow"` 必跑）；新建 `ci-nightly.yml`（`-m slow`、pip-audit、Trivy、gitleaks、ffmpeg/e2e）；`tests/architecture/test_ci_workflow.py` 更新。
- 验收：Given PR Then lint/unit/integration/architecture/security 全部必需；Given 夜间 Then 全量+依赖/镜像扫描；Given 人为引入越权路由 Then PR security job 失败。
- 测试/风险回滚/文档：架构测试断言 workflow；风险：GitHub 托管环境差异 → 先用 `workflow_dispatch` 验证；Gitleaks 许可（F12 已知）→ OSS 版或镜像兜底；回滚仅回退 workflow。更新 docs/README、architecture §7。

**O6 新手 Seed 与默认数据** — P2 · 依赖 P1–P4,A4–A6,P5 · 1.5d
- 目标/范围/文件/接口：新建 `project/onboarding.py`（`seed_demo_tenant` 幂等）、`backend/scripts/seed_demo.py`；`auth/service.py` register 末尾调用（失败吞异常仅记日志）。创建示例资产（主角/配角/咖啡馆/竖屏都市）、项目、1 集、3 场景、6 镜头（含对白行、已绑定、`assets_bound`）；复用 v1.3.0 导出预设可为示例生成一条演示导出任务（可选）。
- 验收：Given 新用户注册 Then 出现「示例短剧」项目（1 集 3 场景 6 镜头 4 资产、`assets_bound`、有对白）；Given 再次 seed Then 幂等不变；Given 注册事务回滚 Then 不留半个 demo。
- 测试/风险回滚/文档：集成注册/幂等/回滚。风险：注册耗时 → seed 失败不阻断注册；回滚注释调用即可。更新 README 使用说明、features。

**O7 E2E 验收链路** — P0 · 依赖全部 A/G/R/O、O6 · 3.0d
- 目标/范围/文件/接口：新建 `backend/tests/e2e/{conftest.py,test_mvp_flow.py}`、`docs/ops/acceptance.md`。fixture：TestClient + `CELERY_TASK_ALWAYS_EAGER=1` + e2e mock provider 路由 + ffmpeg 可用时渲染。单条 `test_mvp_flow`（marker `e2e`）：register(demo seed)→login→项目/剧集→导入剧本→structure→confirm→storyboard generate→presign 上传经 8090→complete→upload.scan→资产+版本+consent→bind-assets→preflight(generate)→keyframe→video submit+poll_due_attempts×2+finalize→tts→continuity→review approve→preflight(render)→render（多镜头）→download 302+`/media` 下载；断言各状态与账本（hold 全 settled、ledger 数与任务匹配、余额正确无负）。补充单源导出/ASR 链路用例（可用 v1.3.0 能力直接覆盖）。
- 验收：Given `uv run pytest tests/e2e -v` Then 全链路通过；无 ffmpeg 环境渲染步骤 skip 并显式标记；`acceptance.md` 把 PM/架构验收清单映射到用例名；Given 任一环节回归 Then E2E 失败。
- 测试/风险回滚/文档：E2E 作为发布门禁；风险：eager 与真实 worker 差异 → 关键路径显式调用 `poll_due_attempts`；回滚无（测试资产）。更新 docs/ops/acceptance.md、features §11。

**O8 租户数据导出与审计导出** — P1 · 依赖 F11,O1a,A4,G9 · 2.0d
- 目标/范围/文件/接口：新建 `audit/export_service.py`、`tenant/export_service.py`、`workers/tasks/export.py`；`GET /admin/audit-logs/export`（CSV/NDJSON，按过滤条件、cursor/上限、审计 `audit.export`）；`POST /tenants/current/export`（owner/admin，异步任务打包项目/剧集/分镜/资产元数据/账本为 NDJSON，含对象存储清单，不含凭据/密钥）→ 生成短期对象 key → `GET /tenants/current/exports/{id}` 状态/下载（签名 URL + audit）；过期清理（G9 生命周期）；导出不包含密码/token/密钥，PII 按审计脱敏规则。
- 验收：Given 导出 Then 任务成功、包内 JSONL 可解析且含租户全部项目与账本摘要；Given 导出包请求下载 Then 签名 URL 可下且过期失效；Given 非 owner/admin Then 403；Given 任意导出内容 Then 不含 secret/token/email 以外敏感字段（email 仅账号最小必要）；Given 审计导出 Then 过滤条件正确且写 audit。
- 测试/风险回滚/文档：集成导出/权限/内容卫生/过期；风险：大数据量 → 异步分块+大小上限；回滚停路由、旧任务清理。更新 openapi、features 合规、architecture。

**O9 数据生命周期与租户退出** — P1 · 依赖 O2,G9,O8,A4 · 3.0d
- 目标/范围/文件/接口：新建 `core/retention.py`、`workers/tasks/retention.py`、迁移租户删除请求表（RLS）；高增长表分区/归档执行：`erik_generation_task/attempt`、`erik_credit_ledger`、`erik_notification` 达阈值按月 RANGE 分区（阈值见 architecture §12，唯一/幂等索引按分区键调整）+ 冷月 detach/归档到对象存储清单；O2 增加分区维护；租户注销/删除流程：owner 申请（冷却期/二次确认/导出提示）→ 异步擦除/匿名化（法定账本/审计必要字段保留，删除对象存储产物清单）→ 审计 `tenant.delete`；留存策略与法律保留（hold）标记；审计日志 WORM/不可变对象存储或外部 SIEM 适配；DSR 导出复用 O8。
- 验收：Given 分表/阈值触发 Then 新数据进月分区、冷数据归档清单可校验、查询与幂等不受影响；Given 租户删除申请 Then 冷却期后可完成删除/匿名化、对象清理与审计凭据；Given 法律保留标记 Then 阻止物理删除并记录；Given 审计导出/ WORM 目标 Then 完整性可验证；Given 保留期策略 Then 自动清理符合配置（含 dry-run）。
- 测试/风险回滚/文档：集成分区/归档/删除/保留/审计 WORM（注入时钟，独立 DB 隔离）；风险：分区改约束/误删数据 → 先 dry-run + 备份 + 分批；回滚停 retention 任务/关闭删除入口，保留已归档数据。更新 architecture §3/§12、deploy docker、features §9、runbook。

**O10 告警规则、值班与事件响应** — P1 · 依赖 O3,O5a,O4 · 2.0d
- 目标/范围/文件/接口：新增 `deploy/monitoring/` 告警规则（Prometheus/Alertmanager 或 Grafana：5xx、任务失败率、队列积压/延迟、扣费失败/负余额、存储/DB/Redis 容量、备份失败、`feature_disabled` 突增、webhook 失败率）；扩展 `docs/ops/runbook.md` 告警处理/升级路径/值班联系模板；`GET /admin/system/health`（或复用 `/readyz`）聚合关键依赖状态；告警演练脚本/测试（构造阈值触发）；状态页/发布通知模板（可选）。
- 验收：Given 模拟 5xx/队列深度/任务失败率超阈值 Then 告警规则触发并可在测试环境接收通知；Given 规则集 Then 覆盖 O3 关键指标且不使用高基数标签；Given runbook Then 每类告警有处理步骤/升级路径/回滚；Given 故障演练 Then 记录检测/响应/恢复时间。
- 测试/风险回滚/文档：规则语法/指标名称匹配架构测试；演练记录；风险：告警噪声 → 阈值基线与抑制规则，先仅 P1 告警；回滚禁用规则。更新 architecture §8、docs/ops/runbook.md、deploy docker/monitoring、site 运维页。

**O11 提示词/模板库与评估集** — P2 · 依赖 G7,P5,A4 · 2.0d
- 目标/范围/文件/接口：新增 `modules/v1/template/` 或 `script/prompt_service.py` + 迁移 `erik_prompt_template`（RLS；类型 style/character/shot/negative/storyboard，版本号、变量 schema、适用模型 kind/purpose，软删/审计）；CRUD/版本发布 API（`GET/POST/PATCH /prompt-templates`，租户共享/项目覆盖）；生成请求支持 `prompt_template_id/version` 并冻结进 `input_snapshot`；内置默认模板 seed；评估集：录制样例 prompt/输出评分表（人工/AI 评审），支持 mock 回放对比；前端模板选择归 FE7/FE11 扩展。
- 验收：Given 发布模板新版本 Then 旧任务快照仍用旧版本、新任务可显式/默认引用新版本；Given 变量校验失败 Then 422 不调用 provider；Given 评估集运行 Then 输出可比对指标/差异报告；Given 删除/修改模板 Then 被引用任务不受影响；跨租户 404。
- 测试/风险回滚/文档：集成模板版本/快照/引用保护/跨租户；单测变量渲染；风险：模板变更影响生成质量 → 版本化+灰度/评估集；回滚停用 API，历史 snapshot 保留。更新 openapi、features、architecture §5、schema。

**O13 客户成功与运营支持** — P2 · 依赖 O1a,R7,Px8 · 2.0d
- 目标/范围/文件/接口：新建 `support/` 模块：租户提交反馈/工单（分类/附件/关联项目/状态 open/pending/resolved/closed），管理员列表/回复/指派/状态变更/SLA 计时与升级；站内公告/banner 与状态页/事故沟通模板（可手动发布）；帮助中心链接/FAQ 配置；租户健康度（活跃项目/任务成功率/失败率/近 7 日用量/错误/最后活跃）与风险列表；复用 R7 通知、O1a 平台管理员权限与审计。
- 验收：Given 租户提交工单 Then 管理员可见、回复触发租户通知、关闭需记录结论；Given 工单超 SLA Then 提醒/升级；Given 发布公告 Then 租户端展示且可回滚；Given 健康度指标 Then 与任务/用量数据一致；Given 跨租户 Then 404/403，操作审计完整。
- 测试/风险回滚/文档：集成工单生命周期/权限/通知、健康度聚合；风险：工单数据含敏感信息 → 附件复用上传安全与访问控制，工单导出按 O8 规则；回滚隐藏入口保留数据。更新 openapi、features、architecture、FE 运营台（可选）。

**O14 试点运营包** — P1 · 依赖 O7,Px9,O13,R7 · 2.0d
- 目标/范围/文件/接口：`docs/ops/pilot.md` 与运营脚本/模板：试点客户选择标准与 onboarding SOP、UAT 用例/反馈收集表与问题分类（阻断/高/中/低）、试点支持值班表与升级路径、状态页/公告/事故通知模板、demo 数据与账号准备、试点 KPI 周报模板（Px8 指标）、退出标准与签收单；发布/回滚/应急演练清单；与 O13 工单、R14 通知渠道联动。
- 验收：Given 试点启动 Then 客户完成 onboarding、账号/样本项目就绪、UAT 责任人已签认；Given 试点反馈 Then 全部进入问题清单并按 SLA 跟踪；Given 严重故障 Then 公告/升级路径可执行；Given 试点结束 Then 出口标准与签收记录齐全；Given 周报 Then KPI 可从 Px8/账本/任务数据获取。
- 测试/风险回滚/文档：运营文档走查与演练；集成 UAT 用例执行记录；风险：试点客户延期 → 先内部 dogfood + 备选客户名单；回滚无（文档/流程资产）。更新 docs/ops/、README、site 试用/试点说明。

**O15 租户自定义审批流与检查点配置** — P2 · 依赖 F9,P7,R1 · 2.0d
- 目标/范围/文件/接口：扩展 `erik_tenant.settings.flow` 配置模型与校验：审批链/检查点（script_confirm/storyboard_confirm/keyframe_review/video_review/final_review）可启停、审批人角色/指定成员、串行/并行与阈值（all/any）；审批/驳回状态机与 R1 审片集成；`GET/PUT /tenants/current/workflow`（owner/admin）与校验/预览/审计；套餐允许范围内可配；默认值沿用 plan；前端审批流配置 UI（FE10c/FE9 扩展，可后置）。
- 验收：Given 启用两级审批 Then 提交审片后需按顺序/规则通过才到 approved，缺级不可跳过；Given 角色/成员无权限 Then 403；Given 配置非法（未知检查点/循环/空审批人）Then 422；Given 套餐不允许自定义 Then 403 并回退默认；Given 配置变更 Then 新任务按新流程、进行中实例保持原快照并审计。
- 测试/风险回滚/文档：状态机/配置校验/权限集成测试；风险：流程配置复杂导致死锁/无人可审 → 校验至少一个 owner/admin 可审批 + 超时提醒/管理员兜底；回滚恢复默认 plan flow（保留历史配置快照）。更新 openapi、features、schema、architecture §3。

### 3.6 前端工作台（FE1–FE11，含 FE10a/b/c）

**FE1 脚手架、运行时配置、API client 与类型生成** — P0 · 依赖 F12,docs/api · 2.0d
- 目标/范围/文件/接口：新建 `frontend/`（Vite+Vue3+TS+Pinia+TanStack Query+Naive UI+vitest+msw）：`package.json`、`vite.config.ts`、`public/config.js`、`src/api/client.ts`（`apiRequest` 注入 Bearer/`X-Tenant-Id`/`X-Request-Id`/`X-CSRF-Token`；错误 envelope → `ApiError(code,message,status,request_id,details)`；401 单次 refresh 重试；`ApiError` 处理 503 `FEATURE_DISABLED`）、`src/api/schema.d.ts`（`pnpm gen:api`）、`src/router/index.ts`、`src/i18n/`、`src/stores/session.ts` 骨架；`src/composables/useSystemSwitches.ts` 读取 `/system/switches` 缓存开关状态。
- 验收：Given msw 成功 Then 泛型解析；Given 错误 envelope Then `ApiError` 字段齐全；Given 请求 Then 自动头；Given 401 Then refresh 一次后重试成功；Given `/system/switches` 返回关闭 Then 开关状态可供业务页读取；`pnpm vitest run`、`vue-tsc --noEmit`、`pnpm lint` 通过。
- 测试/风险回滚/文档：client 单测（msw）；风险：类型漂移 → Px1 校验；回滚独立目录可移除。更新 architecture §9、README 前端说明。

**FE2 认证页面与会话（Cookie refresh + CSRF）** — P0 · 依赖 FE1,F7,F8 + 后端改造 · 2.5d
- 目标/范围/文件/接口：`frontend/src/views/auth/*.vue`（Login/Register/VerifyEmail/Forgot/Reset/EmailChange）、`src/api/auth.ts`、`src/stores/session.ts`、`src/router/guards.ts`；同步修改 `backend/app/modules/v1/auth/{router,service}.py` 与 `tests/integration/test_auth.py`：login/refresh 下发 `refresh_token` HttpOnly+Secure(prod)+SameSite=Lax Cookie（path=/api/v1/auth），响应体 `{access_token, csrf_token}`；refresh 需 `X-CSRF-Token` 双提交；logout 清 Cookie。
- 验收：Given 登录 Then refresh 明文只在 Set-Cookie；Given refresh 无 CSRF 头 Then 403、带则成功；Given 刷新页面 Then `bootstrap()` 用 Cookie 恢复会话；Given refresh 失败 Then 登出跳登录；Given `TOKEN_REUSED` Then 强制重登提示。
- 测试/风险回滚/文档：后端 `test_auth.py` 更新+前端测试；风险：旧 JSON refresh 客户端兼容 → 兼容增量并保留过渡开关；回滚回退 auth 与 store。更新 openapi（响应字段增量）、docs/api。

**FE3 SSE 客户端** — P0 · 依赖 FE1,G8 · 1.5d
- 目标/范围/文件/接口：`frontend/src/api/sse.ts`、`src/composables/useProjectEvents.ts`。`start()` 先取 ticket（每次连接/重连重取）→ EventSource；去重键 `${type}:${entity_id}:${status}:${ts}`（最近 200）；按事件 invalidateQueries（shot.status_changed/task.updated/render.updated/review.created/comment.created/moderation.updated）；onerror 退避 1s→2s→5s→15s；卸载关闭。
- 验收：Given FakeEventSource Then 取票→建连→失效查询；Given 重复事件 Then 只处理一次；Given 断线 Then 重新取票重连；Given 卸载 Then 不再重连。
- 测试/风险回滚/文档：单测（注入 FakeEventSource/queryClient）；风险：SSE 不可用 → 任务页保留 5s 轮询兜底；回滚停用 composable。更新 architecture §9。

**FE4 项目/剧集/剧本页** — P0 · 依赖 FE1,FE3,P1,P2,P5 · 2.5d
- 目标/范围/文件/接口：`src/views/project/{ProjectListView,EpisodeListView,ScriptStudioView}.vue`。项目/剧集 CRUD、回收站恢复；剧本导入（显示 `max_script_chars`）、`script_status` 展示、结构化为异步（SSE/轮询到 structured）、结构化编辑、确认后跳分镜表；错误 `CONTENT_BLOCKED`/`QUOTA_EXCEEDED`/`FEATURE_DISABLED` 提示；读取 `/system/switches` 禁用被关闭入口。
- 验收：Given 创建项目 Then 列表刷新；Given 导入成功 Then imported；Given 结构化 Then structuring+任务创建（mock）；Given 确认 Then 跳 `/storyboard`；Given 超字符上限 Then 提示；Given 开关关闭 Then 禁用并提示。
- 测试/风险回滚/文档：msw 组件测试；风险：长剧本编辑性能 → textarea+字数提示；回滚路由隐藏。更新 features 流程。

**FE5 分镜表页** — P0 · 依赖 FE1,FE3,P3,P4,P6 · 3.0d
- 目标/范围/文件/接口：`src/views/storyboard/{StoryboardView.vue,ShotRow.vue,ShotDialogueDrawer.vue,useShotPatch.ts}`。场景分组+虚拟滚动镜头表（序号/景别/机位/运镜/动作/对白/情绪/时长/状态/操作）；行内编辑 `PATCH` 带 `If-Match: rev`，409 `STALE_WRITE` 重拉并提示；锁定/解锁、复制、删除、上移/下移（reorder）、批量改字段；对白抽屉 GET/PUT dialogues；生成分镜（scene/episode）与进度。
- 验收：Given 渲染 2 镜头 Then 单元格正确；Given 编辑 Then 带 If-Match；Given 模拟 409 Then 重新请求+提示；Given 锁定 Then 行编辑禁用；Given 上移 Then reorder 调用+顺序更新；Given 对白保存 Then PUT 正确。
- 测试/风险回滚/文档：组件测试（msw）；风险：>80 镜头性能 → 虚拟滚动+按场景分页生成；回滚隐藏路由。更新 features 分镜表。

**FE6 资产库页** — P0 · 依赖 FE1,A1–A5,A8 · 2.5d
- 目标/范围/文件/接口：`src/views/assets/{AssetLibraryView.vue,UploadDropzone.vue,AssetVersionDialog.vue,ConsentDialog.vue,useUpload.ts}`。上传：presign（按响应 `method`/`headers`/`fields` POST 或 PUT）→ 直传 → complete → 轮询 `/uploads/{id}` 到 ready/rejected（显示拒因）；类型/tag/搜索/分页、usage_count、归档/删除 409 `ASSET_IN_USE` 提示；版本对话框选 ready 上传作 ref_images（role 下拉）、激活返回 `affected_shots` 非空确认；授权登记（类型/主题/到期/授权书上传/状态）。
- 验收：Given 上传 Then pending→scanning→ready（mock）；Given 被拒 Then 显示原因；Given tag 过滤 Then 参数正确；Given 激活返回受影响镜头 Then 弹确认；Given consent 创建 Then 请求体正确；Given PUT 模式 Then 用 headers 而非 fields。
- 测试/风险回滚/文档：组件测试+upload composable 单测（POST/PUT 两模式）；风险：大文件直传失败 → 进度+重试；回滚隐藏路由。更新 features 资产库。

**FE7 镜头详情页** — P0 · 依赖 FE1,FE3,A6,G1,G2,G4–G7,G10 · 2.5d
- 目标/范围/文件/接口：`src/views/shot/{ShotDetailView.vue,BindAssetsPanel.vue,GeneratePanel.vue,TaskProgressPanel.vue}`。绑定面板（角色/场景/道具/服装+ref_images）提交 bind-assets；生成面板：keyframe/video/tts → 先 `GET /pricing/estimate` 显示预估 credits/可用余额/预算剩余 → 确认 → POST（Idempotency-Key）→ 进度（`GET /tasks/{id}` 轮询+SSE `task.updated`）；attempts 展开（provider/model/成本/耗时/错误）；重跑菜单（keyframe/video/tts/continuity）；锁定切换；stale 版本提示条；preflight blockers 展示。
- 验收：Given 点 keyframe Then 先 estimate 弹确认再 POST；Given 409 `STATE_CONFLICT` Then 提示；Given attempts Then 含成本/错误；Given stale 版本 Then 提示条；Given 绑定提交 Then 请求体正确；Given 余额不足 Then 禁用生成并展示原因。
- 测试/风险回滚/文档：msw 组件测试；风险：重复轮询 → SSE 驱动+5s 兜底；回滚隐藏路由。更新 features 生成流程。

**FE8 审片/版本/多镜头渲染页** — P0 · 依赖 FE1,FE3,R1–R3,R6a,R6b · 3.0d
- 目标/范围/文件/接口：`src/views/review/{ReviewQueueView.vue,ReviewDetailView.vue,VersionPanel.vue}`、`src/views/render/{RenderPanel.vue,RenderJobsView.vue}`。队列（pending+筛选）；详情：视频预览（`/media` 签名 URL）、批注列表+新增（timecode）+resolve；通过/驳回（`reason_code`+`back_to`+comment 必填校验）/需修改；版本列表/详情/恢复确认；渲染面板：预设/平台/字幕开关/可选 BGM/AI 标识文案（显式可改、隐式强制提示）、blockers、创建多镜头渲染、任务列表状态、下载（302/签名 URL）。
- 验收：Given 驳回未选 reason_code Then 不提交；Given 通过 Then 队列移除；Given 带 timecode 批注 Then 渲染；Given blockers Then 禁用提交；Given 下载 Then 走 `/media` 或签名 URL；Given 恢复 Then 确认后调 restore。
- 测试/风险回滚/文档：组件测试（msw）；风险：签名过期 → 播放失败自动刷新签名一次；回滚隐藏路由。更新 features 审片渲染。

**FE9 通知/成本/回收站** — P1 · 依赖 FE1,R7,G1,P1 · 2.0d
- 目标/范围/文件/接口：`src/views/account/{NotificationsView.vue,NotificationSettings.vue}`、`src/views/billing/CostDashboardView.vue`、`src/views/trash/TrashView.vue`。顶栏铃（未读轮询）→ 列表/已读/全部已读/偏好；成本看板：项目选择、group_by（episode/shot/day）、credits/provider_cost/margin 表格+条形图、余额/held/available、预算进度（80/100% 高亮）、流水（含导出/ASR 成本）；回收站按类型列出+恢复（409 提示）。
- 验收：Given 未读/read-all Then 请求正确；Given 切换 group_by Then 参数与金额格式（credits 2 位、成本 6 位）正确；Given 恢复成功 Then 刷新、409 提示。
- 测试/风险回滚/文档：组件测试（msw）；风险：成本大表 → 分页/虚拟滚动；回滚隐藏路由。更新 features 成本。

**FE10a 运营后台 UI：供应商/路由/审核/审计** — P0 · 依赖 FE1,M2–M4,O1a,P5 · 2.5d
- 目标/范围/文件/接口：`src/views/admin/{AdminLayout.vue,ProvidersView.vue,RoutesView.vue,ModerationQueueView.vue,AuditLogView.vue}`；`src/router/guards.ts` `meta.requiresPlatformAdmin`（非管理员 403 页）。供应商列表/新建/编辑/`/test` 结果（含 `provider-presets` 一键创建、平台密钥新增/吊销/掩码列表）、模型目录（能力/默认参数/params_schema JSON 编辑）、价格（effective_from）、路由（kind/purpose/priority、增删改、`/preview` 展示候选链与跳过原因）、审核队列（blocked/manual_review+通过/拦截）、审计日志（过滤+分页+导出入口）。
- 验收：Given 非平台管理员访问 `/admin/*` Then 403 页；Given 路由 preview Then 展示 skipped 原因；Given 用预设创建 Then 带出 adapter/base_url/credential_ref/default_models；Given `/test` Then 展示 `{ok,error}` 不泄露密钥；Given 审核操作 Then 调对应 API。
- 测试/风险回滚/文档：组件测试（msw）；风险：JSON 编辑错误 → 前端校验+后端 422 提示；回滚隐藏路由。更新 architecture §5、site 管理端截图。

**FE10b 运营后台 UI：任务/租户/成本/熔断 + `/me` 平台管理员标记** — P0 · 依赖 FE10a,O1b,O6 · 2.0d
- 目标/范围/文件/接口：`src/views/admin/{AdminTasksView.vue,AdminTenantsView.vue,AdminCostsView.vue,CircuitBreakersView.vue}`；后端 `GET /me` 返回 `is_platform_admin`（改 `auth/router.py`+测试，S5 剩余项）。失败任务列表+重投/取消；租户搜索/用量/冻结解冻/break-glass（reason+ttl）；毛利看板；熔断列表/手动 open/close。
- 验收：Given `/me` Then 含 `is_platform_admin`；Given 冻结 Then 调 API 并刷新；Given break-glass Then 展示有效期与审计提示；Given 熔断切换 Then 调 API 并更新；Given 成本筛选 Then 参数正确。
- 测试/风险回滚/文档：前后端集成测试；风险：break-glass 误操作 → 二次确认+必填 reason；回滚隐藏路由（`/me` 字段为兼容增量）。更新 openapi、features 运营后台。

**FE10c 运营后台 UI：关停开关/套餐订阅/系统状态** — P1 · 依赖 FE10a,O1a,B1,v1.3.1 switches · 2.0d
- 目标/范围/文件/接口：`src/views/admin/{FeatureSwitchesView.vue,PlansView.vue,SubscriptionsView.vue}`。开关列表（8 项定义/状态/原因/更新人/时间，开关切换确认+reason 必填可选、审计提示，503 降级说明）；套餐 CRUD（features/limits/flow/moderation/ui 表单/JSON 校验）；租户订阅查看/变更/周期与 credits 发放状态；租户端 `useSystemSwitches` 全局提示条（被关闭业务入口禁用/提示）；`FEATURE_DISABLED` 统一错误处理。
- 验收：Given 关闭某开关 Then UI 状态更新且受影响入口提示/禁用；Given 非平台管理员 Then 无法访问；Given 套餐非法 limits Then 表单校验失败；Given 租户端读取 `/system/switches` Then 正确展示；Given 开关 PATCH Then 展示审计结果。
- 测试/风险回滚/文档：组件测试（msw）；风险：误关停 → 二次确认+reason；回滚隐藏路由。更新 features §14、architecture §7、site 截图。

**FE11 视频导出与字幕拖拽编辑器** — P0 · 依赖 FE1,FE3,v1.3.0 export/overlay · 3.0d
- 目标/范围/文件/接口：`src/views/export/{ExportStudioView.vue,OverlayCanvas.vue,OverlayList.vue,CaptionJobsPanel.vue}`、`src/api/export.ts`。源视频上传（`purpose="video"`，复用 FE6 upload composable）→ 平台/预设选择（20 平台、1080p–8k、7 比例、fps/源帧区间、cover/contain、码率、AI 标识）→ 文字叠加 CRUD（手动添加/编辑/删除/样式）→ 画布拖拽（归一化 x/y + 9 anchor，PATCH `/text-overlays/{id}`）→ ASR 转写触发/任务进度/轮询（`/episodes/{id}/captions/transcribe`、`/captions/jobs/{task_id}`）→ 导出创建/任务列表/状态/下载（`/episodes/{id}/exports`、`/episodes/{id}/export-jobs`、`/render-jobs/{id}`）；开关关闭（`video_export`/`asr_captions`/`file_upload`）时禁用并提示。
- 验收：Given 选择平台 Then 自动带出建议分辨率/比例/fps；Given 拖拽文字 Then PATCH 归一化坐标且刷新后保持；Given 转写完成 Then 生成 ASR overlay 且可编辑；Given 创建导出 Then 202 任务进入列表并可下载；Given 开关关闭 Then 操作禁用/提示 503 `FEATURE_DISABLED`。
- 测试/风险回滚/文档：组件测试+拖拽单测（归一化/锚点）；风险：大视频上传 → 进度/分片提示；回滚隐藏路由。更新 features §13、README。

### 3.7 安全增强（S1–S11，S5 已完成）

**S1 应用层敏感字段加密、KMS/Vault 适配与密钥轮换** — P1 · 依赖 M3,G1 · 3.0d
- 目标/范围/文件/接口：扩展 `core/kms.py` 为 `CipherBackend` 协议（本地 AES-256-GCM；可选 Vault Transit / 云 KMS，按 env 选择、惰性加载、不引 SDK 进 modules）；密文格式 `v{ver}:{key_id}:{cipher}` 支持多密钥解密；新建 `backend/scripts/rotate_secrets.py`（重加密到新 key，旧 key 保留读取）；扩展敏感列加密：`erik_provider_credential.secret`（迁移到新格式）、`erik_asset_consent.subject_name/note`（PII，透明加解密）、`erik_app_user.totp_secret_enc`（S3）。明确范围决策：传输层由边缘 TLS 终止（runbook 固化），应用层负责落库敏感字段加密与轮换。
- 验收：Given 新密文 Then 格式含 ver/key_id；Given 轮换后 Then 旧密文可读、新写入用新 key；Given 未知 key_id Then 明确错误且不泄露密文；Given Vault 未配置 Then 本地 backend 正常；Given 只读 DB dump Then 敏感列非明文。
- 测试/风险回滚/文档：单测加解密/轮换/未知版本/KMS mock；集成 credential/consent 透明读写；风险：密钥丢失不可恢复 → 轮换保留旧 key+runbook 双人保管；回滚保留旧 key 兼容读取。更新 architecture §7、deploy docker「密钥管理」、runbook。

**S2 人机校验与 IP 风控/黑名单** — P1 · 依赖 F7,F8,v1.2 限流 · 2.5d
- 目标/范围/文件/接口：新建 `core/captcha.py`（`CAPTCHA_PROVIDER`: off/dev 通过/Turnstile/hCaptcha/自研图形；`verify(token, ip)`）、`core/risk.py`（IP 黑名单与失败计数窗口 `risk:ip:{ip}` Redis；管理员增删黑名单可选）；接入 `auth/router.py`（注册/登录/找回/邀请接受在阈值后要求 captcha；缺失/非法 → 422 `CAPTCHA_REQUIRED`）；`api` 中间件对黑名单 IP → 403 `IP_BLOCKED` + audit。
- 验收：Given 同 IP 连续失败超阈值 Then 后续要求 captcha；Given 缺/错 token Then 422；Given 黑名单 IP Then 403+审计；Given provider off（dev/test）Then 不阻断；Given 正常通过 Then 登录流程不变。
- 测试/风险回滚/文档：单测 provider/阈值/黑名单；集成登录/注册/找回；风险：供应商不可用 → 可配 fail-open（限流兜底）或 fail-closed；回滚 `CAPTCHA_PROVIDER=off`。更新 openapi、architecture §7、deploy docker env。

**S3 2FA（TOTP + 恢复码 + step-up 重认证）** — P1 · 依赖 F7,F9 · 3.0d
- 目标/范围/文件/接口：新建 `auth/twofa.py`；扩展 `auth/router.py`；迁移 `0008_user_twofa.py`（`erik_app_user.totp_secret_enc`、`totp_enabled_at`、`twofa_recovery_codes` 表：code_hash、used_at）。端点 `POST /me/2fa/setup`（secret+otpauth URI，加密存）、`POST /me/2fa/enable {code}`、`POST /me/2fa/disable {password, code}`、`POST /auth/2fa/verify {challenge_token, code}`、恢复码一次性使用；登录时已启用 → 返回 `mfa_required` 短期 challenge（Redis 单次），通过后发 access/refresh；`erik_tenant.settings.security.require_2fa` 强制 owner/admin；step-up 复用 challenge 用于 break-glass/敏感变更。
- 验收：Given 启用 2FA Then 登录先 `mfa_required`；Given 正确 TOTP Then 完成登录；Given 错误/重放 code Then 401+计数限流；Given 恢复码 Then 一次性失效；Given disable 缺密码或 code Then 422；未启用用户流程不变。
- 测试/风险回滚/文档：集成全流程/重放/恢复码/限流；单测 TOTP 窗口；迁移测试。风险：丢失设备 → 恢复码+管理员重置流程；回滚迁移 drop 列（保留备份），开关 `TWOFA_ENFORCED=false`。更新 openapi、features §3、architecture §7。

**S4 邮件 outbox、真实 SMTP 与邮件安全** — P1 · 依赖 F8,F9,R7 · 2.5d
- 目标/范围/文件/接口：扩展 `core/mail.py` SMTP 传输（`SMTP_HOST/PORT/USER/PASSWORD/TLS/FROM`）；迁移 `0009_email_outbox.py`（id, tenant_id, to_email, template, payload, status, attempts, next_attempt_at, sent_at, error）；事务内写 outbox，worker `email.send_outbox` 发送+指数退避+上限；console 仅 dev 且 token 链接脱敏；迁移/覆盖现有验证/重置/邀请/通知发送路径；保留 v1.2.1 的 `forgot-password` 时序对齐与 token 失效修复回归。
- 验收：Given 事务回滚 Then outbox 无记录；Given 发送失败 Then 重试不阻塞主请求；Given header 含 `\r\n` Then 拒绝/剥离；Given 邀请/找回 Then 响应不因邮件失败 500；Given 改密 Then 未用 change-email token 失效；Console 不打印完整 token 链接。
- 测试/风险回滚/文档：集成 outbox 幂等/重试/CRLF/吊销；单测模板；风险：SMTP 限速 → 退避+死信告警；回滚切回 direct send（保留表）。更新 architecture §7、deploy docker SMTP、openapi（无）。

**S6 缓存预热、限流韧性与 Redis 降级** — P1 · 依赖 v1.2 cache/ratelimit,G1,M4 · 2.0d
- 目标/范围/文件/接口：`core/cache.py` 增 `warmup()`（启动后台任务预热点：全局路由缓存、活跃租户权益，失败不阻断）+击穿/降级指标；`core/ratelimit.py`/`middleware.py` 支持按端点组 fail-closed（登录/注册/找回/邀请默认为 fail-closed，其余 fail-open）；Redis 不可用时统一降级日志+Prometheus `redis_fallback_total`；并入 O3 指标。
- 验收：Given 启动 Then 预热填充关键 key 且 Redis 不可用不阻塞；Given 敏感端点 Redis 宕机 Then fail-closed 429+告警；Given 普通端点 Then fail-open+指标递增；Given 并发 miss Then singleflight 只打一次 DB（回归）。
- 测试/风险回滚/文档：单测预热/降级/分组；集成 Redis 断连（无效端口）；风险：fail-closed 误伤 → 仅白名单端点默认且可 env 覆盖；回滚 `RATE_LIMIT_FAIL_CLOSED=false`。更新 architecture §7、deploy docker env。

**S7 供应链安全（依赖/镜像/SBOM/gitleaks）** — P1 · 依赖 O5b,F12 · 2.0d
- 目标/范围/文件/接口：夜间流水线增 pip-audit、Trivy（api/worker 镜像）、SBOM（syft/docker sbom）归档、基础镜像 digest 校验、gitleaks 全历史；`deploy/compose/docker-compose.yml` 镜像统一 tag+digest pin（postgres/pgbouncer/rabbitmq/redis/minio/clamav/nginx）；`tests/architecture/test_supply_chain.py`；修复扫描出的高危项。
- 验收：Given CI Then 高危漏洞/伪造 secret 使流水线失败；Given compose Then 所有镜像 pin；Given release Then SBOM 附件；Given gitleaks Then 检出测试 secret。
- 测试/风险回滚/文档：架构测试断言 pin/workflow；风险：上游通告导致构建红 → 允许周更升级+例外记录；回滚放宽级别需记录。更新 docs/deploy docker 镜像清单、architecture §8。

**S8 安全演练与渗透测试预演** — P1 · 依赖 O5a,S1–S7 · 2.5d
- 目标/范围/文件/接口：编写 `docs/ops/security-baseline.md`（威胁模型/控制项/OWASP ASVS L2 映射）；对测试栈跑 ZAP baseline+手工用例（越权、IDOR、SSRF、上传绕过、JWT、XSS/CSP、CSRF、限流、敏感信息泄露、业务开关绕过）；产出 `docs/ops/security-review-v1.6.md` 并修复 P0/P1（每项附回归测试）。
- 验收：Given 演练清单 Then 每项有通过/失败/修复记录；Given P0/P1 Then 修复+新增自动化用例；Given 风险接受项 Then 有负责人与到期日。
- 测试/风险回滚/文档：`tests/security` 回归+新增；风险：扫描误报 → 人工复核留档；回滚无（文档+修复）。更新 architecture §7、README 安全说明、site 安全页。

**S9 服务账号/API Key 与出站 Webhook** — P2 · 依赖 F7,F10,R7,G8 · 2.5d
- 目标/范围/文件/接口：迁移 `erik_api_key`（租户/用户/名称/哈希/前缀/权限范围/过期/最近使用/撤销，RLS）与 `erik_webhook_subscription`/`erik_webhook_delivery`（事件类型/目标 URL/secret 加密/状态/重试次数/死信）；`POST/GET/DELETE /tenants/current/api-keys`（仅 owner/admin，明文仅创建时返回一次）；`core/deps` 支持 `Authorization: Bearer ak_...` 机器认证 + scope 校验 + 速率限制/审计；出站 Webhook：事件选择、HMAC-SHA256 签名头+时间戳、指数退避重试（上限/死信/手动重放）、目标 URL 校验（公网 https、禁内网/元数据地址，复用 SSRF 安全 HTTP）、投递日志；`core/events.py` 接入投递队列。
- 验收：Given 创建 API Key Then 仅返回一次明文、列表仅掩码、scope 生效、撤销立即失效；Given 过期/错误 key Then 401；Given 订阅事件发生 Then 目标收到签名请求，篡改签名校验失败；Given 连续失败 Then 退避重试后进死信并可手动重放；Given 内网 URL Then 422/拒绝；Given 审计/日志 Then 无明文密钥/签名 secret。
- 测试/风险回滚/文档：单测签名/重试/SSRF；集成 API Key 权限与 Webhook 投递（mock receiver）；风险：开放 API 面扩大 → 默认关闭（plan feature/开关），scope 最小化与限流；回滚停用路由/停发投递。更新 openapi、features、architecture §7、deploy docker（出站网络）、runbook。

**S10 AI 生成内容合规与备案** — P1 · 依赖 R6b,L6,O8,O9 · 3.0d
- 目标/范围/文件/接口：`docs/compliance/` 与 `core/compliance.py`/校验脚本：显式/隐式 AI 标识规范落地（国内 AIGC 标识要求与 C2PA 元数据兼容评估、标识字段校验、成片/独立产物元数据完整性测试）；算法备案/安全评估材料清单与产品事实映射；模型供应商数据处理条款/训练使用声明/数据出境评估模板与配置字段（Provider 配置记录 region/data_policy）；Content moderation 留存期限与人工复核申诉流程；Prompt Injection/越狱基线测试集与 `guard_text` 策略加固（与 L6 联动）；发布/试点合规签核清单与 export 合规验证（`verify_ai_label`）。
- 验收：Given 导出成片/独立产物 Then 显式标签可见、隐式元数据存在且不可被普通导出选项关闭，`verify_ai_label` 通过；Given 合规检查清单 Then 每项有责任人/文档/状态并纳入发布门禁；Given Provider 配置 Then 数据区域/训练使用声明被记录并可审计；Given Prompt Injection 基线集 Then 探测/拦截并写审计；Given 监管要求变化 Then 配置/文案可更新（不硬编码单一地区规则）。
- 测试/风险回滚/文档：单测元数据验证/标识校验；集成导出/审核/Prompt Injection 用例；风险：法规地域差异与更新 → 以平台可配置策略 + 法务评审，不承诺法律意见；回滚关闭非必要校验，保留强制显隐式标识。更新 features §9、architecture §7、runbook、合规文档与站点。

**S11 企业 SSO/SCIM、租户 KMS/BYOK 与数据驻留** — P2 · 依赖 F7,F9,T6,S1 · 3.0d
- 目标/范围/文件/接口：企业身份：OIDC/SAML SSO（按租户配置 IdP、断言验签、JIT/SCIM 2.0 用户/组同步、角色映射、break-glass fallback）、租户级强制 SSO 策略；租户密钥：`erik_tenant_key`/KMS 抽象支持租户独立密钥与 BYOK（字段/对象密钥封装、轮换/吊销、审计）；数据驻留：租户 region 字段与数据路由策略（DB/对象存储/异步任务）、跨区复制/迁移流程与合规审计；管理 API/UI（FE10 扩展）；与 T6/S1/O9 协同。
- 验收：Given 企业 IdP 配置 Then 用户经 SSO 登录并映射正确角色，普通密码登录可被策略禁用但保留 break-glass；Given SCIM 同步 Then 用户/组增删改与成员一致；Given 租户密钥轮换/吊销 Then 新数据用新 key、旧数据可读/按策略重加密；Given 租户 region Then 数据只进入指定区域存储与处理并审计；跨租户配置 404/403。
- 测试/风险回滚/文档：单测断言/映射/密钥封装；集成 SSO/SCIM（mock IdP）、租户密钥轮换、region 路由；风险：SAML/OIDC 供应商差异、密钥丢失风险 → 支持多密钥保留 + runbook；回滚关闭 SSO 使用密码登录，保留配置。更新 architecture §7、features、deploy docker、schema、openapi。

### 3.8 模型与适配器（L1–L8）

**L1 文本供应商契约测试与录制 fixture** — P1 · 依赖 v1.2 adapters · 2.5d
- 目标/范围/文件/接口：新建 `backend/tests/contracts/` 与 `backend/tests/fixtures/llm/{openai,anthropic,gemini}/*.json`（成功/429/鉴权失败/内容拒绝/畸形 JSON 录制样例）；加固 `providers/adapters/{openai_compatible,anthropic,gemini}.py`（finish_reason 映射、429 Retry-After、超时分类、超大响应截断、refusal）；`backend/scripts/provider_smoke.py`（可选真实凭据冒烟，默认 dry-run，不进 CI）；`tests/unit/test_llm_contracts.py` 回放 fixture。
- 验收：Given 各 fixture Then 错误类型映射正确（transient/invalid/content）；Given user 注入文本 Then system/user 分离且 prompt 不进日志；Given 无凭据运行 smoke Then 提示后退出 0；Given 回放 Then 不触网。
- 测试/风险回滚/文档：契约测试（httpx.MockTransport+fixture）；风险：模型版本漂移 → fixture 标注录制日期+模型版本，季度更新；回滚 adapter 改动不改接口。更新 model-gateway 文档、architecture §5。

**L2 真实图像生成 adapter** — P0 · 依赖 M4,G4 · 3.0d
- 目标/范围/文件/接口：新建 `providers/adapters/image_openai.py`（Images generations/edits，b64 或 URL 经安全 HTTP 下载，size/quality/n 映射 `params_schema`，参考图 multipart）+ 至少 1 家兼容/国内实现（按商务优先级）；注册 `registry.ADAPTERS`；保留 `MockImageAdapter` 默认 dev；成本回写 `cost_amount`/`unit`（image 或 request）；`tests/unit/test_image_adapters.py`、`tests/integration/test_keyframe_real_adapter.py`。
- 验收：Given 真实 adapter+params Then 请求 URL/headers/body 符合协议（mock transport 断言）；Given 参考图 Then 以 edit/i2i 传入；Given 429/5xx Then `ProviderError(transient)` 触发 fallback；Given content 拒绝 Then 不 fallback；Given 成功 Then 字节经 A7 上传+隐式元数据。
- 测试/风险回滚/文档：单测（MockTransport）+契约 fixture；风险：计价单位差异 → `erik_model_price.unit` 与 `effective_price` 对齐（含 M4 修复）；回滚路由切回 `_mock`。更新 architecture §5、deploy docker 配置示例。

**L3 真实视频生成 adapter（两段式）** — P0 · 依赖 G5a/b/c,M4 · 3.0d
- 目标/范围/文件/接口：新建 `providers/adapters/video_*.py`（按商务选定至少 1 家，如 Sora 兼容/Kling/Runway）：实现 `submit_video/poll/fetch/cancel`、状态映射 pending/running/succeeded/failed、安全 HTTP 下载、尽力取消、能力声明 `capabilities`（duration/aspect/resolution/ref_image）；`tests/unit/test_video_adapters.py`、`tests/integration/test_video_real_adapter.py`。
- 验收：Given submit Then 返回 `provider_job_id` 且参数白名单映射；Given poll pending/running Then 可继续；Given succeeded Then fetch 返回 mp4+写 `cost_amount`；Given failed/content Then `content` 不 fallback；Given cancel Then 幂等；Given deadline Then worker 判 transient。
- 测试/风险回滚/文档：单测映射/错误分类/取消/下载 SSRF+fixture；风险：长轮询频率/成本 → `next_poll` 按供应商限流配置；回滚路由切回 `_mock`。更新 architecture §4/§5、model-gateway。

**L4 真实 TTS adapter 与音频审核** — P1 · 依赖 G6,M4 · 2.5d
- 目标/范围/文件/接口：新建 `providers/adapters/tts_openai.py`（`/audio/speech`：voice/model/format/speed → mp3）+ 可选国内 TTS；`voice_id` → provider voice 映射与默认音色；`providers/adapters/moderation_audio.py`（可选：转写/审核供应商；默认走文本词表+人工复核）；`tests/unit/test_tts_adapters.py`、`tests/integration/test_tts_real_adapter.py`。
- 验收：Given 对白行 voice_id/model Then 请求映射正确、mp3 上传+时长探测；Given 429/5xx Then transient fallback；Given 输入 BLOCK Then 不调用 provider；Given 无 voice_id Then 默认音色；Given 成功 Then 成本与 `estimate_credits` 单位对齐。
- 测试/风险回滚/文档：单测+集成；风险：音色克隆合规 → 与 A5 voice consent 联动；回滚 `_mock`。更新 architecture §5、features 合规。

**L5 ASR 多供应商适配与字幕多语言** — P2 · 依赖 R5a,R5b,L4 · 2.0d
- 目标/范围/文件/接口：在现有 `asr_openai`（OpenAI 兼容 /audio/transcriptions）基础上增加至少 1 家国内 ASR 专用适配器或预设（按商务选定）、模型预设与默认路由；`erik_video_text_overlay` / 字幕任务支持 language/翻译（可选译文 overlay，保持原文 source 标记）；`tests/unit/test_asr_adapters.py`、契约 fixture；`/render/platforms` 不受影响。
- 验收：Given 新 ASR adapter+fixture Then 时间戳/文本映射正确、超时/429 分类正确；Given language 指定 Then 转写结果语言标记正确；Given 翻译开启 Then 生成译文叠加且可编辑；Given 无凭据 Then mock 仍可用。
- 测试/风险回滚/文档：单测/契约测试；风险：翻译成本/合规 → 计费走 G11；回滚路由切回 `asr_mock`。更新 model-gateway、features §13、deploy docker。

**L6 真实内容审核适配器与策略版本** — P0 · 依赖 P5,A2,M4 · 3.0d
- 目标/范围/文件/接口：扩展 `providers/adapters/`（自带审核契约 fixture，不依赖 L1）：新增真实文本/图像/视频/音频审核适配器（至少 1 家文本 + 1 家图像/视频，优先 OpenAI 兼容 moderation 或国内内容安全 API，mock transport 契约 fixture）；`registry.ADAPTERS` 注册；`core/moderation`/`moderation/service.py` 支持策略版本 `policy_version`、输入/输出审核路由、blocked/manual_review 结果映射、供应商失败按配置 fail-open（记录告警）或 fail-closed（保持默认安全）、审核调用按 `erik_model_route` kind=`moderation` 路由与计价/attempt 记账；管理端预设增加审核预设；审核队列人工复核 SLA 字段/到期提醒（复用 R7 通知）。
- 验收：Given 配置真实审核 provider+路由 Then `guard_text/guard_media` 经适配器返回 blocked/pass/manual_review 并写 `erik_moderation_record`（policy_version/attempt）；Given 429/5xx Then 按配置 fail-open/fail-closed 并记录指标/告警，不静默通过；Given 未配置/仅 mock Then 现有 dev 流程不变；Given 审核结果变化 Then policy_version 写入且缓存 key 包含 policy_version；Given 密钥/请求日志 Then 不泄漏内容/secrets。
- 测试/风险回滚/文档：单测/契约 fixture（mock transport）+集成文本/图片/视频审核路径；风险：审核供应商延迟/可用性 → 超时分类/降级策略与人工复核兜底；回滚路由切回 `moderation_mock`，保留审计表。更新 model-gateway、features §9、architecture §5、deploy docker（env/预设）。

**L7 模型质量评估基准与路由对比** — P2 · 依赖 L1,L2–L4,L6,O11 · 2.5d
- 目标/范围/文件/接口：新增 `backend/scripts/model_eval.py` 与 `generation/eval_service.py`：跨 LLM/图像/视频/TTS/ASR/审核的 golden 提示/样例集（含人工评分 rubric 与自动指标：结构合法率、OCR/字幕准确率、相似度、审核准确率/召回）；评估运行器（mock transport 必跑，真实凭据可选）、按 route/provider/model 对比质量/延迟/成本、报告落对象存储/DB 并可管理端查询；与 O11 模板版本联动；质量下降告警（O10）。
- 验收：Given 运行 golden set Then 产出 per-provider/model 指标与对比报告，成本/延迟/质量并列；Given mock-only 环境 Then 可运行无外呼；Given 质量低于阈值 Then 生成告警/阻断路由建议（人工确认）；Given 评估样本 Then 不含生产 PII/密钥，可配置保留期。
- 测试/风险回滚/文档：单测指标计算/样本脱敏；集成 mock 评估报告；风险：评估成本/数据合规 → 小样本抽样、真实评估手动触发；回滚停止评估任务，不影响线上路由。更新 model-gateway、architecture §5、O11 文档。

**L8 模型生命周期治理** — P2 · 依赖 M4,L7,B3 · 2.5d
- 目标/范围/文件/接口：`generation/model_lifecycle.py` + 管理端 API/定时任务：模型状态 `preview|active|deprecated|sunset` 与生命周期日期；下线/替换迁移计划（自动生成候选替代路由、告警/通知管理员、到期阻断新任务并保留历史快照解释）；价格变更历史与生效提醒（与 B3 对账联动）；供应商模型数据保留/训练使用声明、区域可用性字段与审计；路由迁移演练（dry-run/preview）与回滚；管理端页面（FE10a 扩展）。
- 验收：Given 标记模型 deprecated Then 管理端/通知告警，新任务按策略提示或切换替代候选；Given sunset 到期 Then 不再允许新路由/新任务，历史任务快照可读；Given 价格变更 Then 历史账本不重算、未来计价按 effective_from 生效并记录审计；Given 数据政策字段缺失 Then 试点/企业租户告警；Given 迁移 dry-run Then 展示受影响路由/租户清单。
- 测试/风险回滚/文档：单测状态机/迁移候选/价格生效；集成路由阻断/通知/审计；风险：误停用模型 → 二次确认+延迟生效窗口；回滚恢复 active 状态，保留历史。更新 model-gateway、architecture §5、deploy docker、openapi。

### 3.9 存储与基础设施（T1–T9）

**T1 Compose worker 扩容与队列/资源** — P0 · 依赖 F2,A2,v1.3.0（已部分交付） · 1.5d
- 目标/范围/文件/接口：在现有 14 服务（已含 `worker-audio`、`worker-render -c 1`）基础上，`deploy/compose/docker-compose.yml` 增 `worker-image`(-Q image)、`worker-video`(-Q video)、`worker-check`(-Q check)、`worker-media`(-Q media)，与 api 共镜像、非 root、健康检查、`depends_on healthy`；为 `worker-render` 配置无外网网络（仅 app/data）与 CPU/内存限额；同步 `docker-compose.test.yml`；`tests/architecture/test_compose.py` 更新为 9 队列均有 worker、render worker 网络隔离、无 `:latest`、测试端口仅 loopback。
- 验收：Given `docker compose config -q` Then 通过；Given 新增容器 Then 非 root、仅 app/data 网络（render 无外网）、健康检查 `celery inspect ping`；Given 架构测试 Then 断言队列全覆盖；Given 测试 override Then 端口 loopback。
- 测试/风险回滚/文档：架构测试；风险：资源占用 → deploy limits + dev profile 精简；回滚删容器（任务留队列等待，不丢）。更新 architecture §8、docs/deploy docker 服务清单。

**T2 oss 实机兼容性与故障演练** — P1 · 依赖 v1.2 storage,T1 · 2.5d
- 目标/范围/文件/接口：按 README 搭建 `erikwang2013/oss` 实例，跑完整回归：`init_storage.py`、POST/PUT presign、nginx 8090 上传、`/media/` 网关读取（含 A3 签名）、`head` 缺失对象/缺失桶语义、bucket policy 不支持时的匿名读替代方案（文档化或 nginx 加签）；`deploy/scripts/verify_storage.sh` 一键验证；`docs/ops/storage-compat.md` 报告+故障演练（存储不可用、上传超时、策略缺失、upstream 切换）与恢复步骤。
- 验收：Given oss 实机 Then `verify_storage.sh` 全项通过或明确差异+workaround；Given 关闭存储 Then API 返回统一错误不 500 泄漏；Given 切回 MinIO Then 零代码改动；Given 演练 Then 记 RTO/RPO。
- 测试/风险回滚/文档：实机脚本+复跑 `test_upload_storage_modes.py`；风险：oss 不支持 bucket policy → runbook 给出等价方案（公开读桶或 nginx 代理改造决策）；回滚 `S3_ENDPOINT/UPSTREAM=minio`+`PRESIGN_MODE=post`。更新 docs/deploy docker oss 章节、architecture §6、site 部署文档。

**T3 Redis 高可用与缓存预热/降级** — P1 · 依赖 S6,F2 · 2.5d
- 目标/范围/文件/接口：新增 `deploy/compose/docker-compose.ha.yml`（redis 主从+Sentinel×3，或文档化托管 Redis 接入方式与 `REDIS_URL` 约定）；验证限流/锁/SSE pubsub/缓存在主从切换下的降级行为；`docs/ops/redis-ha.md`（部署/切换/监控）；`tests/architecture/test_compose_ha.py`。
- 验收：Given HA override Then compose config 通过且 sentinel 健康；Given 主节点宕机 Then 缓存/限流按 S6 策略降级、SSE 客户端重连取票；Given 切换 Then 文档步骤可复现；Given 文档 Then 标明单机 compose HA 仅演示、生产建议托管 Redis。
- 测试/风险回滚/文档：架构测试+手工故障演练记录；风险：HA 复杂度 → 默认不启用 override；回滚不使用 HA override。更新 architecture §7/§8、deploy docker、runbook。

**T4 生产 DB 非特权运行角色收权** — P0 · 依赖 F3,F6 · 2.5d
- 目标/范围/文件/接口：新增 `backend/scripts/setup_roles.py` + 迁移 `0010_runtime_role_grants.py`：`app_migrator`（owner，迁移用）、`app_runtime`（非 owner、NOBYPASSRLS、无 CREATE，仅 DML+必要 EXECUTE/序列）；`Settings`/compose 拆分 `MIGRATION_DATABASE_URL` 与 `DATABASE_URL`；清理 `SessionLocal` 超级用户旁路（auth/tenant 主租户查找改 SECURITY DEFINER 函数或 `with_tenant`，worker `_task_tenant` 收口）；`tests/integration/test_runtime_role.py`；`tests/architecture` 扫描新表 GRANT 守卫；将 `erik_feature_switch` 等 v1.3.x 新表纳入运行角色授权校验。
- 验收：Given `app_runtime` 连接 Then 非 superuser/owner/BYPASSRLS；Given 未设 tenant Then 业务表 SELECT 0 行；Given `SET LOCAL app.tenant_id` 租户 A Then 仅见 A；Given UPDATE/DELETE audit_log 或 CREATE TABLE Then 拒绝；Given migrator `alembic upgrade head` Then 成功；Given 新迁移建表 Then 架构测试提醒 GRANT；Given 开关读取/写入 Then 平台管理路径正常。
- 测试/风险回滚/文档：集成角色属性/RLS/权限+架构守卫；风险：旁路代码在运行角色下失败 → 本任务内列清单改造并用全套集成回归；回滚切回旧 `DATABASE_URL`（保留角色定义）。更新 architecture §3/§7、deploy docker（角色/迁移）、runbook。

**T5 备份恢复与升级演练** — P1 · 依赖 O4,G9,T4 · 2.5d
- 目标/范围/文件/接口：在测试/预发环境执行完整演练：PostgreSQL 全量+每日快照、对象存储镜像、加密（age/openssl）、干净环境恢复 + `storage.reconcile` + `verify_backup.sh`；`deploy/scripts/upgrade.sh`（拉新镜像→备份→migrator 迁移→滚动重启→健康检查→失败回滚上一 tag）；`docs/ops/drills/` 演练记录（RTO/RPO/改进项）；与 `docs/architecture.md` §12 PITR 说明对齐。
- 验收：Given 演练 Then PG 行数/对象数与备份时刻一致；Given 恢复后 Then `reconcile` missing/orphan 为 0 或可解释差异；Given 升级失败模拟 Then 回滚上一 tag 且健康检查通过；Given 记录 Then 含耗时与改进项。
- 测试/风险回滚/文档：脚本 `bash -n`+架构存在性+隔离环境演练；风险：数据量大 → 10% 样本+全量流程；回滚按 runbook 恢复上一备份。更新 docs/ops/runbook.md、docs/deploy docker、site 运维页。

**T6 高可用与容灾（HA/DR）** — P2 · 依赖 T4,T5,T3 · 3.0d
- 目标/范围/文件/接口：`deploy/compose/docker-compose.ha.yml` 或生产文档化方案：PostgreSQL 主从/流复制 + 只读副本路由（报表候选）、PgBouncer 多实例、RabbitMQ quorum queue/镜像策略与多节点说明、对象存储版本化 + 跨区复制（MinIO replication/oss 等价）、Redis Sentinel 由 T3 覆盖；跨区备份/恢复演练扩展 T5（RPO/RTO 目标、DNS/流量切换、密钥托管）；监控/告警接入 O10；`tests/architecture/test_ha_compose.py` + `docs/ops/dr.md`。
- 验收：Given HA 覆盖文件 Then compose/部署配置校验通过（或文档化托管服务等价方案）；Given 模拟主库/单节点故障 Then 只读/写切换或降级行为符合文档、无数据丢失（演练记录）；Given 跨区备份 Then 可恢复到隔离环境并通过 `storage.reconcile`/校验；Given 故障切换 Then 记录 RTO/RPO 与改进项。
- 测试/风险回滚/文档：架构测试+故障演练记录（测试环境）；风险：HA 复杂度/成本高 → 仅生产方案文档化+供应商托管优先，默认 compose 不启用；回滚使用单节点配置。更新 architecture §8/§12、deploy docker、runbook。

**T7 媒体播放与分发（HLS/DASH、CDN、播放鉴权）** — P1 · 依赖 A3,R6b,A7 · 3.5d
- 目标/范围/文件/接口：`media/` 或 `render/streaming.py` + `workers/tasks/media.py`：成片/预览 HLS/DASH 转码（多码率阶梯、fMP4/TS、字幕/音轨轨道，复用 ffmpeg 工具层）、播放列表/分片上传与对象 key 规范；`/media` 或新 `/stream` 签名播放令牌（短 TTL、绑定路径/方法/租户，延续 A3 secure_link 或应用层 token）；nginx/CDN 配置（缓存头、Range、防盗链/Referer 策略、HTTPS 边缘说明）；HLS 密钥/私有播放、下载 MP4 兼容保留；播放事件可选（Px8）。
- 验收：Given 成片任务完成 Then 生成可播放 HLS/DASH 清单与分片，播放器/ffprobe 验证；Given 签名播放 URL Then 过期/篡改/跨租户 403，Range/拖动正常；Given CDN 命中 Then 缓存头正确，源站回源受控；Given 旧下载/MP4 接口 Then 兼容不变；Given 转码任务失败 Then 不影响原成片并可重试。
- 测试/风险回滚/文档：ffmpeg 转码集成（`@pytest.mark.ffmpeg`）+ 签名/防盗链单测 + 架构 nginx/CDN 断言；风险：转码 CPU/存储成本翻倍 → 按需/预览优先、生命周期清理；回滚关闭流媒体入口，保留 MP4 下载。更新 architecture §6、features §13、deploy docker/CDN、openapi。

**T8 多租户公平调度与资源隔离** — P1 · 依赖 G2,T1,O3 · 2.5d
- 目标/范围/文件/接口：`workers/scheduling.py` + Celery 路由/中间件：每租户加权轮询/令牌桶并发与速率配额（配置来自 plan/tenant settings）、队列优先级与饥饿保护、`render`/`video` 重任务资源预算（CPU/并发/磁盘）、背压（队列深度/拒收 429/`TENANT_BUSY` 语义，与业务开关区分）、每租户队列深度/等待时长指标（O3）、管理端查看/覆盖配额（O1a）；抢占/取消与租约清理联动；测试与配置文档。
- 验收：Given 大租户 20 个并发渲染 Then 小租户任务仍在 SLO 内被调度、无饥饿；Given 租户超额 Then 被限流/排队并返回可读状态，不挤占其他租户；Given 管理员调整权重/上限 Then 生效并审计；Given 长任务取消/租约回收 Then 配额释放正确；Given 指标 Then 可按租户观测队列等待。
- 测试/风险回滚/文档：并发/公平性集成（多租户线程/mock worker）；单测令牌桶/权重；风险：Celery 公平性实现复杂 → 先 per-tenant Redis 信号量+路由，再评估独立队列/worker；回滚切回全局 FIFO（保留配额配置）。更新 architecture §4、celery-tasks、O3 指标、runbook。

**T9 数据仓库/BI/成本预测** — P2 · 依赖 O1a,Px8,O3,T6 · 2.5d（详细实施计划：[2026-12-28-analytics-warehouse-flink-doris-paimon.md](superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md)，13 项 / ≈14.5 人日）
- 详细方案（v1.3.6 规划）：Mode A `doris_direct`（Flink CDC → Doris）与 Mode B `lakehouse`（Flink CDC → Paimon（MinIO/S3）→ Doris，全量历史 / 对账 / 时间范围回补）；三层默认关闭（`ANALYTICS_MODE=off`、平台开关 `analytics_warehouse` `default_enabled=False`、独立 `docker-compose.analytics.yml` + `profiles: ["analytics"]`）；Doris 只读账号 `erik_ro`、租户隔离、导出审计、不落 PII；启用阈值（报表 p95 > 300ms、单表 > 5000 万行、日增 > 1000 万行、历史 / 回补 / 多消费方）见计划与 architecture §12。
- 目标/范围/文件/接口：分析数据层：只读副本或 ETL 到独立 analytics schema/ClickHouse（按 architecture §12 阈值触发）；日/周 ETL（任务/账本/用量/成本/失败/延迟）；成本预测与趋势/异常检测、租户/项目毛利看板、容量预测（存储/队列/DB 增长）；管理员/租户报表导出（CSV/API）与定时快照；数据保留与权限（脱敏）。
- 验收：Given ETL 运行 Then 与主库源数据对账一致（任务/账本/成本误差在容忍范围）；Given 成本预测/异常 Then 能输出趋势与阈值告警；Given 容量增长 Then 预测触达 architecture §12 阈值并告警；Given 租户报表 Then 仅本租户数据；Given 主库不可用 Then 不影响核心业务（异步/只读）。
- 测试/风险回滚/文档：ETL 单测/集成对账/预测边界；风险：引入 ClickHouse/OLAP 复杂度 → 先只读副本+物化视图，超过阈值再迁 OLAP；回滚停 ETL 不影响主库。更新 architecture §8/§12、deploy docker、docs/ops/runbook、site。

### 3.10 平台体验、文档、站点与发布（Px1–Px13）

**Px1 OpenAPI SDK/TS 类型生成与契约校验** — P1 · 依赖 F12,FE1,O5b · 2.0d
- 目标/范围/文件/接口：新建 `scripts/gen_sdk.sh` 或 CI job：`openapi-typescript docs/openapi.json -o frontend/src/api/schema.d.ts` 并 diff 校验；生成轻量 Python SDK 到 `docs/sdk/python/`（或 `sdk/python/`）；`tests/architecture/test_sdk_contract.py`；README/site 链接。
- 验收：Given openapi 变更未重生成 Then CI 失败；Given `pnpm gen:api` Then 与提交一致；Given release Then SDK 版本号同步 `vX.Y.Z`。
- 测试/风险回滚/文档：架构测试+CI 步骤；风险：生成器版本漂移 → 固定版本；回滚停 SDK 生成保留一致性检查。更新 docs/README、site 开发者页。

**Px2 文档自动化与版本信息同步** — P1 · 依赖 Px1,O7,D5 · 2.0d
- 目标/范围/文件/接口：新建 `scripts/check_docs.py`：校验 README/docs 版本号（含 `docs/openapi.json info.version`）、功能状态表、环境变量表与 `.env.example`/compose 一致（覆盖 D5 缺失键）、端点清单与 features 对应、规划文档与里程碑状态一致；新建 `docs/release-notes/vX.Y.Z.md` 模板；CI `docs` job；features/architecture/lifecycle/pipeline SVG 在功能变化时更新。
- 验收：Given 发布准备 Then 版本/状态/环境变量/端点同步检查全过；Given 新增端点未入文档 Then 检查告警；Given release notes Then 覆盖变更/迁移/升级/已知问题；Given `.env.example` 缺键 Then 检查失败并列出缺失键。
- 测试/风险回滚/文档：脚本单测/CI；风险：误报阻断 → 允许显式 `docs-skip` 标注+复核；回滚关闭 job。更新 docs/README、site 同步流程。

**Px3 站点同步与发布流水线** — P1 · 依赖 dev `site/`、Px2 · 2.0d
- 目标/范围/文件/接口：更新 `site/`（12 页中英文，聚焦已发布能力与版本记录）v1.4/v1.5/v1.6 内容：功能状态表、SVG、版本记录、下载/快速开始、API 文档链接；`deploy/site/` 构建部署脚本；`.github/workflows/site.yml`（死链/HTML/Lighthouse 预算、部署至 `package.erik.xyz/ai-short-drama/`）；站点与 README 版本一致性校验。
- 验收：Given 构建 Then 无死链、中英页面齐全、版本号一致；Given 静态访问 Then TTFB 达标（<10ms 量级）；Given 发布 tag Then 站点自动更新；Given 移动端/键盘导航 Then 基本可访问性通过。
- 测试/风险回滚/文档：链接检查/HTML 校验/截图；风险：`site/` 在 dev 分支与发布流程分离 → 发布说明明确合并步骤；回滚保留上一版本静态产物。更新 README 链接。

**Px4 新手体验、示例数据与快速开始** — P2 · 依赖 O6,FE4–FE7 · 1.5d
- 目标/范围/文件/接口：新建 `deploy/scripts/quickstart.sh`（生成强随机 `.env`、启动栈、alembic、seed_models、init_storage、可选 seed_demo）；`docs/quickstart.md`（15 分钟从注册到导出）；`tests/architecture/test_quickstart.py`。
- 验收：Given 全新机器 Then 按 quickstart 15 分钟内到达 seed 项目；Given 缺密钥 Then 自动生成且不回显；Given 步骤失败 Then 明确下一步提示。
- 测试/风险回滚/文档：脚本语法+文档步骤检查；风险：环境差异 → `--dry-run`+参数覆盖；回滚独立脚本。更新 README 安装步骤、docs/quickstart、site 快速开始。

**Px5 性能容量基准与 SLO** — P1 · 依赖 O3,G1,G5,R6b · 2.5d
- 目标/范围/文件/接口：基准脚本（`deploy/perf/k6/` 或 `backend/tests/perf/`）：API p95（分镜列表/资产搜索/估费）、并发预扣（20/50）、SSE 连接（500/2000）、任务吞吐（mock provider）、30 镜头渲染时长、导出/ASR 吞吐；`docs/ops/slo.md`（SLI/SLO：API 可用性/延迟、任务成功率、渲染时长、SSE 连接、扣费一致性、业务开关生效）；容量模型对应 architecture §12 阈值；扩容 runbook；架构测试检查 SLO 指标名与 O3 指标对应。
- 验收：Given 基准环境 Then 报告含 p50/p95/p99/错误率/资源占用；Given 30 镜头单集 Then 渲染时长记录并与目标对比；Given SLO 文档 Then 每项 SLI 有对应 Prometheus 指标；Given 瓶颈 Then 形成优化 ticket 或确认接受。
- 测试/风险回滚/文档：基准可重复（固定 fixture）；风险：本地硬件偏差 → 记录环境，CI 仅跑 smoke；回滚无。更新 architecture §12、docs/ops/slo.md。

**Px6 私有化部署与升级体验** — P2 · 依赖 T4,T5,Px4 · 2.0d
- 目标/范围/文件/接口：`deploy/compose/docker-compose.prod.yml`（TLS 终止建议/证书挂载、资源限额、日志轮转、备份 sidecar、可选 read-only rootfs）、`deploy/scripts/backup_cron.sh`、`.env.prod.example`、`deploy/scripts/preflight_prod.sh`（强密钥/端口/网络/磁盘检查）、`docs/deploy/private.md`（离线镜像导入/内网仓库/升级回滚）；`tests/architecture/test_prod_artifacts.py`。
- 验收：Given `.env.prod.example` Then 无真实密钥且必填项齐全（含 `CREDENTIAL_ENC_KEY`/`TRUSTED_PROXIES`/`S3_*`/`SMTP_*`/`CAPTCHA_*`/`CLAMAV_*`）；Given prod compose Then 仅 nginx 对外、数据卷持久、资源限额；Given preflight Then 弱密钥/缺项失败；Given 手册 Then 可离线部署。
- 测试/风险回滚/文档：架构测试；风险：发行版差异 → 仅支持 Docker Compose v2+说明；回滚保留原 compose。更新 docs/deploy docker/private、README、site 私有化页。

**Px7 前端交付与 CI/CD 基座** — P0 · 依赖 FE1,T1 · 3.0d
- 目标/范围/文件/接口：`frontend/` 构建产物托管（nginx 静态站点服务或 `deploy/compose` 新增 `web` 服务，与 API 同域反代 `/api/v1` 与 `/media/`，CORS/CSP/缓存策略、运行时 `config.js` 注入）；`.github/workflows/ci.yml` 增 frontend job（`pnpm install --frozen-lockfile`、lint、vue-tsc、vitest、build）；staging 环境 compose/部署脚本与配置样例（`deploy/compose/docker-compose.staging.yml` 或覆盖文件）；`deploy/scripts/deploy.sh` 增加前端构建/发布、迁移门禁（先备份+`alembic upgrade head` 成功才切流）、健康检查失败回滚上一镜像/版本；`docs/ops/runbook.md` 补发布/回滚步骤；`tests/architecture/test_frontend_pipeline.py`。
- 验收：Given PR Then 前端 lint/type/test/build 必跑；Given staging 部署 Then 浏览器可通过统一入口访问前端+API+媒体，CSP/CORS 生效；Given 迁移失败 Then 不切换流量并自动/手动回滚上一版本；Given 构建产物 Then 无密钥、版本号与 README/openapi 一致。
- 测试/风险回滚/文档：CI/架构测试+staging 冒烟；风险：前端与 API 同域/不同源配置差异 → staging 先验证，保留独立域名/环境变量覆盖；回滚保留上一镜像/静态包。更新 architecture §8/§9、deploy docker、README、Px2/Px3 联动。

**Px8 产品分析与验收度量** — P2 · 依赖 O3,O7,FE1,F11 · 2.0d
- 目标/范围/文件/接口：隐私合规事件埋点方案（注册→建项目→导入剧本→分镜→绑定→生成→审片→导出→发布；租户/项目/任务维度 id，不含 prompt/内容/PII）；新增 `core/analytics.py`（事件批量写入可选 Postgres 表 `erik_analytics_event` 或外部分析服务，采样/保留期）；`GET /admin/analytics/overview` 与项目成本/漏斗接口；验收指标（features §11：首跑成功率、重跑成功率、审核拦截率、单分钟成本、审片返工时长、首次出片时长）看板/导出；FE 埋点 SDK 与 consent/开关（租户可关闭 analytics）；测试 fixture 确保事件结构稳定。
- 验收：Given 走完 E2E 流程 Then 各关键事件落库且指标接口返回正确（首跑/重跑/成本/时长）；Given 事件 payload 含 prompt/邮箱/token Then 拒绝；Given 分析不可用 Then 业务请求不受影响（best-effort）；Given 租户关闭分析 Then 不再采集；Given 管理员查看看板 Then 数据与账本/任务一致。
- 测试/风险回滚/文档：单测事件 schema/脱敏；集成指标聚合；风险：事件量增长 → 采样/分区/保留期与异步写入；回滚关闭上报开关，业务无影响。更新 architecture §8、features §11、openapi、deploy docker。

**Px9 UX 设计系统、可访问性与试点 UAT** — P1 · 依赖 FE1 · 2.5d
- 目标/范围/文件/接口：`frontend/` 设计系统：Naive UI 主题/tokens（颜色/字体/间距/圆角/阴影）、组件规范与页面线框（FE4–FE11 关键流程）、响应式断点与移动/平板适配规范；WCAG 2.1 AA 可访问性基线（语义/对比度/键盘焦点/aria/减少动效/错误提示）；i18n 词条规范；`@axe-core/playwright` 或等价 a11y 检查纳入前端 CI；试点 UAT 手册（角色/用例/验收标准/反馈模板）与 `docs/ops/uat.md`；设计评审门禁（FE 任务开工前确认）。
- 验收：Given FE4–FE11 实现 Then 使用设计 tokens 且关键页面符合 a11y 自动检查无 critical/serious；Given 键盘导航 Then 可完成登录→分镜→审片→导出主流程；Given 中英文切换 Then 无未翻译/溢出；Given UAT 手册 Then 试点用例与验收指标可执行；Given 设计变更 Then 有版本/评审记录。
- 测试/风险回滚/文档：a11y/组件基线测试 + 人工走查；风险：设计资源不足 → 先交付 tokens+核心页面线框，余下迭代补齐；回滚保留设计文档，组件样式可回退变量。更新 architecture §9、README 前端、docs/ops/uat.md、site。

**Px10 法务合规文档与数据保护治理** — P1 · 依赖 S10,O8,O9 · 3.0d
- 目标/范围/文件/接口：法务/合规文档与流程（模板 + 站点发布 + 内部登记）：隐私政策/服务条款/DPA/子处理者清单、数据处理记录 RoPA、Cookie/同意与 Cookie 偏好（站点/前端）、数据泄露通知与事件响应流程、DSR（导出/删除）流程与 SLA（与 O8/O9 联动）、数据保留策略表、开源/字体/音乐/模型/第三方许可证登记与合规审查、DPA/SOC2/ISO 准备清单与供应商尽调模板、安全披露联系/security.txt；与 S10 技术控制、Px2 文档校验联动。
- 验收：Given 公开站点/产品 Then 隐私政策/条款/DPA/子处理者清单可访问且版本可追溯；Given DSR 请求 Then 有流程、SLA、执行记录（导出/删除）与审计；Given 新第三方依赖/模型/素材 Then 许可与数据处理登记完成；Given 数据泄露演练 Then 通知与升级流程可执行；Given 安全披露渠道 Then security.txt 可达。
- 测试/风险回滚/文档：文档/链接检查（纳入 docs 校验）+ DSR/泄露流程演练记录；风险：法律意见需外部律师审阅 → 标记模板需法务签核，不替代法律意见；回滚保留版本记录；更新 site 法律页、README、docs/compliance/、architecture §7。

**Px11 多语言与本地化（I18N）** — P2 · 依赖 FE1,R7,S4,Px10 · 2.5d
- 目标/范围/文件/接口：后端消息/错误码文案、邮件/通知模板（注册、验证/重置、邀请、审片/失败/告警、计费）多语言（zh-CN/en-US 及可扩展语言包），用户/租户 locale 偏好；日期/时间/货币/时区格式化与模板渲染；前端 i18n 词条与语言切换对齐；内容字段（错误消息、通知、帮助中心）翻译流程与覆盖检查；不翻译用户内容（剧本/对白/资产名）除非显式翻译任务（L5/R12）。
- 验收：Given 用户 locale=en-US Then 邮件/通知/API 消息/时间/金额为英文格式；Given 缺翻译键 Then 回退默认语言并记录告警，不返回空串；Given 中英文切换 Then 前端/邮件/通知一致；Given 新增语言包 Then 无需改代码（配置加载）；Given 通知/邮件模板变量渲染失败 Then 安全失败并告警。
- 测试/风险回滚/文档：模板/格式化/回退单测；集成 locale 切换邮件/通知；风险：模板与代码不同步 → Px2 键覆盖检查；回滚仅启用 zh/en 并保留提取的键。更新 features、architecture §7、docs/i18n、deploy docker（默认语言）。

**Px12 白标与自定义域名/品牌** — P2 · 依赖 Px10,FE1,T6 · 2.0d
- 目标/范围/文件/接口：租户/企业白标：自定义域名（CNAME 校验、TLS 证书签发/挂载、路由到静态前端/API）、Logo/favicon/主题色 tokens、邮件发送品牌（From 名称/模板抬头）、登录/门户页面品牌；`erik_tenant_branding` 配置/RLS 与平台审核；域名校验与审计；套餐/enterprise 才可用；不开放任意 JS/HTML 注入（防 XSS）并保留平台 AI 标识与审计。
- 验收：Given 绑定域名并完成 CNAME/HTTP 校验 Then TLS 就绪、登录/前端/邮件按品牌展示；Given 未验证/冲突域名 Then 拒绝且不改变线上；Given 主题色配置 Then 对比度/a11y 校验通过；Given 跨租户配置 Then 404/403；Given 品牌自定义 Then 平台合规标识/AI 标识不可隐藏；审计记录。
- 测试/风险回滚/文档：域名校验/品牌配置/主题/a11y/审计测试；风险：证书管理/多域名复杂度 → 先支持 1 个自定义域/租户与自动续期监控，失败回退平台域名；回滚禁用自定义域（保留配置）。更新 architecture §7/§9、features、deploy docker（Caddy/nginx/ACME 方案）、site。

**Px13 开发者门户/SDK/沙箱** — P2 · 依赖 S9,Px1,Px3 · 2.0d
- 目标/范围/文件/接口：开发者门户（静态站新增页面或独立子域）：OpenAPI 浏览、API Key 快速开始、Python/TypeScript SDK 示例与发布说明、Webhook 文档/测试控制台（收件箱/重放/签名验证示例）、沙箱租户/mock 模式（一键 seed 演示数据）、状态页/变更日志链接；SDK 生成（Px1）与版本化；访问统计/反馈。
- 验收：Given 新开发者 Then 15 分钟内按快速开始创建 API Key、上传文件并调用示例；Given Webhook 测试 Then 可发送测试事件并查看签名/重试/响应；Given 文档示例 Then 可直接复制运行（沙箱）；Given SDK 版本与 OpenAPI 同步；Given 敏感信息 Then 文档/沙箱不暴露生产数据。
- 测试/风险回滚/文档：文档链接/示例 smoke（CI 文档校验）、沙箱权限测试；风险：沙箱与生产数据隔离 → 独立租户/mock 路由与只读限制；回滚下线门户保留 API 文档。更新 docs/README、site 开发者页、README、Px1/Px2 联动。

### 3.11 商业化（B1–B5）

**B1 套餐/订阅生命周期与月度 credits 发放** — P1 · 依赖 G1,O2,F9 · 2.5d
- 目标/范围/文件/接口：扩展 `tenant/service.py`、`billing/service.py`、`modules/v1/admin/`；`GET/POST/PATCH /admin/plans`（features/limits/flow/moderation/ui 校验与审计、内置 plan 保护）；租户订阅 `GET /tenants/current/subscription`、`POST /admin/tenants/{id}/subscription`（变更套餐/周期/状态，审计）；`billing.grant_monthly_credits(session, now)`：active/trialing 且 `period_end<=now` → 滚动周期 + ledger(kind=grant, note=`period:{start}`) + 加余额 + quota_usage 重置；幂等（唯一约束/note 检查）；权益缓存失效；`erik_subscription` 正式写入；O2 beat 每日调度；事件/通知（续费/发放/到期）。
- 验收：Given 创建/修改套餐 Then 校验生效并失效缓存；Given active 订阅 period_end 到期 Then 仅一次月度 grant（重复执行幂等）、余额与 ledger 正确、周期前移、quota 重置；Given trial 到期/取消 Then 不再 grant 并产生到期通知；Given 非平台管理员 Then 403；审计齐全。
- 测试/风险回滚/文档：集成套餐 CRUD/周期滚动/幂等/并发；单测周期计算（月末/闰年）；风险：历史无 subscription → 升级迁移默认套餐规则；回滚停 beat + 保留 ledger；更新 openapi、features §8、architecture §3、schema。

**B2 支付渠道、账单与发票** — P2 · 依赖 B1 · 2.5d
- 目标/范围/文件/接口：新建 `billing/payment_service.py`、`billing/payment_router.py`、迁移 `erik_payment_order`/`erik_invoice`（RLS，`erik_` 前缀）；支付渠道适配器（Stripe/支付宝/微信选 1–2，配置在 env/加密配置）；`POST /billing/checkout`、`POST /billing/webhooks/{provider}`（验签、幂等、审计）、`GET /billing/invoices`、管理员退款/对账；订单 idempotency key；支付成功写 ledger/延长订阅；失败不改变订阅；审计与通知。
- 验收：Given 支付成功 webhook Then 订阅续期+ledger 入账+发票生成且幂等；Given 重复/伪造 webhook Then 幂等/401；Given 支付失败 Then 订阅不变+通知；Given 退款 Then ledger 冲正+审计；Given 跨租户 Then 404/403。
- 测试/风险回滚/文档：provider mock transport 单测+集成 webhook 幂等；风险：真实支付合规/密钥 → 仅适配器+env，真实上线前安全评审；回滚关闭支付路由保留订单表。更新 openapi、features §8、deploy docker、site。

**B3 计费运营完善** — P1 · 依赖 B1,B2,G11 · 2.5d
- 目标/范围/文件/接口：扩展 billing 模块：信用包/充值产品与一次性购买（`erik_credit_pack`/订单复用 B2）、优惠券/折扣码（租户/首购/活动，幂等与审计）、阶梯/按量计费规则（plan/price 可配）、税号/发票 PDF（模板/编号/下载，含退票/红冲流程可选）、失败扣款催收（dunning：重试计划+通知+宽限期/暂停）、退款/拒付入账与 ledger 冲正、日/月收入/成本/毛利对账报表（与 `erik_credit_ledger`/attempt 聚合一致）、成本异常告警（预算/日消耗突增，复用 G1/O10 通知）。
- 验收：Given 购买信用包/使用优惠券 Then 订单幂等、余额/ledger/发票一致、审计完整；Given 阶梯用量 Then 计费金额按阶梯正确舍入；Given 支付失败/宽限期到期 Then dunning 状态与通知/暂停策略生效；Given 退款/拒付 Then ledger 冲正且余额不为负；Given 对账报表 Then 与账本/成本源数据一致；Given 成本异常阈值 Then 触发告警。
- 测试/风险回滚/文档：单测计价/舍入/折扣/发票编号；集成购买/续费/退款/对账（mock 支付）；风险：财务合规/税务口径 → 与财务确认并保留人工调整审计；回滚关闭促销/自动催收，保留账本。更新 openapi、features §8、architecture §3、deploy docker、site。

**B4 商业运营扩展** — P2 · 依赖 B1–B3 · 2.5d
- 目标/范围/文件/接口：试用生命周期（trial 申请/资格/到期转换/召回通知）、年付/席位制/阶梯与按量叠加定价、企业报价/合同记录与私有优惠审批（audit）、渠道/推荐码（partner/reseller 归因与结算明细）、多品牌工作区（一个 owner 关联多个租户/品牌切换）、营收/续费/流失/ARPU/毛利看板接口（与 ledger/cost 对齐）；与 B1/B3/FE9/FE10c 联动。
- 验收：Given 试用到期 Then 自动转换/降级/通知且账本一致；Given 年付/席位/渠道码 Then 价格与归因计算正确、退款/调整审计；Given 多品牌切换 Then 数据严格隔离；Given 营收看板 Then 与账本/成本对账一致；Given 企业报价 Then 需权限与审批留痕。
- 测试/风险回滚/文档：单测计价/试用状态机/归因；集成多品牌隔离/看板；风险：定价策略未定 → 配置化+默认不启用新定价；回滚停用渠道/试用入口，保留数据。更新 openapi、features §8、architecture §3、FE 运营台（P2 可后置）、site。

**B5 财务自动化（电子发票/税务/收入确认/对账）** — P2 · 依赖 B2,B3 · 2.0d
- 目标/范围/文件/接口：财务模块扩展：中国电子发票/国际发票（VAT/GST）开票模板与外部开票接口（可配置 provider/mock）、税号/税率/免税规则、收入确认/递延收入计划（订阅周期/年付/信用包）、支付渠道结算报告与会计科目映射、月结/对账导出（CSV/API）与差异告警、审计与权限（财务角色）；与 B2/B3/ledger 对齐。
- 验收：Given 已支付订单 Then 按规则生成合规发票/税行并可下载/推送，幂等；Given 跨期订阅/年付 Then 收入确认计划正确生成并可按月出报表；Given 渠道结算单与账本差异 Then 报告并告警；Given 退款/红冲 Then 发票/收入/ledger 一致冲正且审计；Given 非财务角色 Then 403。
- 测试/风险回滚/文档：税率/舍入/收入确认单测+集成对账（mock 开票/支付）；风险：各地税务法规差异 → 配置化+法务/财务确认，先支持中国/美国/欧盟基础规则；回滚关闭自动开票改人工导出，保留账务记录。更新 openapi、features §8、architecture §3、deploy docker、site。

### 3.12 遗留债务清理（D1–D9）

**D1 超长测试文件拆分（>500 行）** — P2 · 依赖 F8/F9/M2/M3/F10/v1.3.1 测试 · 1.5d
- 目标/范围/文件/接口：拆分 `tests/integration/test_tenant_rbac.py`(973)、`test_credentials.py`(814)、`test_models_catalog_seed.py`(761)、`test_auth_email_flows.py`(738)、`test_model_admin.py`(718)、`test_auth.py`(506) 为按领域子文件，共享 fixture 提到 `conftest.py`/support 模块；合并重复 auth client fixture；用例集合保持不变；检查 v1.3.x 新增测试文件不超 500 行。
- 验收：Given 拆分后 Then 每文件 <500 行且 `pytest -q` 用例名集合与拆分前一致；Given 共享 fixture Then 无重复清理逻辑。
- 测试/风险回滚/文档：全量测试回归；风险：fixture 作用域串扰 → 逐文件迁移单独跑；回滚 git revert。

**D2 后端 minor 残留清理** — P2 · 依赖 M2,M4,M5,P5,A1,v1.2.1 · 1.0d
- 目标/范围/文件/接口：逐项复核 v1.2.1 已修项并处理残留：`build_adapter` 异常按 attempt 失败处理、preview purpose 清理、`/script/structure` 幂等头文档化、失败重构清理策略复核、`_sanitize_categories`/上传用途白名单重复维护收口；顺带修正 v1.3.0/v1.3.1 代码中发现的 minor（如 `render` 导出元数据/覆写保护回归、`system` 开关状态边界）。文件分布于 `generation/{service,route_resolver,text_call}.py`、`script/*`、`asset/*`、`render/*`、`system/*`。
- 验收：Given 每项 minor Then 有修复前失败/修复后通过的单测或集成；Given 行为微调 Then 只修测试覆盖的边界不改对外契约；Given 回归 Then unit/integration/architecture 全绿。
- 测试/风险回滚/文档：针对性单测/集成；风险：行为微调 → 只修测试覆盖的边界不改对外契约；回滚按项 revert。更新 progress 台账、dev 文档（如需）。

**D3 媒体/上传遗留收口（F4/A1/A2）** — P1 · 依赖 A3,T2,A7 · 2.0d
- 目标/范围/文件/接口：media bucket 匿名读策略 provision 脚本化+teardown 回归；nginx `/media/` rewrite 硬编码 `media` 改为可配 `S3_BUCKET`；`/upload/` 旧路由去留决策；ClamAV 镜像实机拉取验证+健康检查；PDF 元数据清洗或大小限制；`MEDIA_SIGN_SECRET` 字符集约束/envsubst 渲染测试；presign TTL 上限（与 A3 对齐）；导出/字幕产物 key 纳入 bucket 生命周期。
- 验收：Given `S3_BUCKET` 非 `media` Then 媒体网关仍可读；Given init_storage Then 策略/teardown 可重复；Given 含特殊字符密钥 Then 配置校验清晰失败或受限字符集；Given 超限 PDF Then 拒绝或清洗；Given ClamAV 容器 Then 实机健康检查通过。
- 测试/风险回滚/文档：集成上传/媒体网关回归+架构 nginx 断言；风险：模板变量变更影响部署 → 同步 compose env 与文档；回滚保留默认 `media`。更新 deploy docker、architecture §6。

**D4 架构护栏与开发体验** — P2 · 依赖 F12,T4 · 1.5d
- 目标/范围/文件/接口：import-linter `module_pattern` 支持 `app.modules.v2.*`；Alembic `env.py` 接 `Base.metadata` target_metadata（或文档化 autogenerate 约束）；OpenAPI 确定性测试改临时文件比较（不污染工作区）；CI uv 缓存 key 含依赖文件 hash；新建 `scripts/check_file_lengths.py`（对 `app/` 新增/修改文件 >500 行提醒）；pytest warning 过滤统一；`tests/architecture` 更新（含新表/新迁移 GRANT 检查、`erik_feature_switch` 权限检查）。
- 验收：Given 新增 v2 模块 Then 边界契约仍生效；Given 新增文件 >500 行 Then CI 警告（存量不阻断）；Given CI Then 缓存命中提升且 OpenAPI 校验不污染工作区。
- 测试/风险回滚/文档：架构测试；风险：护栏过严 → 仅新增文件阻断；回滚放宽配置。更新 architecture §2/§7、docs/README 开发约定。

**D5 环境变量样例与配置漂移收尾** — P1 · 依赖 Px2 · 0.5d
- 目标/范围/文件/接口：补齐 `.env.example` / `deploy/compose/.env.example`（当前会话权限受限无法编辑，需由有权限者或 CI 维护者执行）：`CREDENTIAL_ENC_KEY`、`API_RATE_LIMIT_*`、`RATE_LIMIT_FAIL_CLOSED`、`CLAMAV_*`、`S3_PRESIGN_MODE`、`S3_UPSTREAM`、`S3_PUBLIC_ORIGIN`、`S3_BUCKET`、`TRUSTED_PROXIES`、`FFMPEG_BIN`、`FFPROBE_BIN`、`RENDER_FONT_PATH`、`RENDER_JOB_LEASE_S`、`RENDER_MAX_SOURCE_DURATION_S`、`SMTP_*`、`CAPTCHA_*`、`TWOFA_*`（按最终 Settings 字段逐项核对）；同步 docs/deploy/docker 环境变量表；在 Px2 的 `check_docs.py` 加 Settings↔样例键一致性校验；`.gitignore` 确保 `.env` 不入库。
- 验收：Given 新环境按 `.env.example` 启动 Then 必需键与 compose 全部匹配、无缺失；Given Settings 新增键未入样例 Then `check_docs.py` 失败；Given 样例 Then 无真实密钥。
- 测试/风险回滚/文档：`check_docs.py` 单测+人工核对；风险：权限受限环境无法编辑 → 记录阻塞并在 CI/有权限环境执行；回滚保留旧样例。更新 docs/deploy docker、architecture §7。

**D6 通用幂等中间件与事务 outbox** — P2 · 依赖 G2,F10,S4 · 2.5d
- 目标/范围/文件/接口：`core/idempotency.py` 中间件/依赖：对写请求支持 `Idempotency-Key`（存储请求 hash/响应快照/状态，Redis+DB、TTL 可配、并发锁、同 key 异 payload → 409 `IDEMPOTENCY_CONFLICT`、同 payload 重放原响应），与现有任务级幂等兼容；`core/outbox.py` + 迁移 `erik_outbox`（业务事务内写 outbox，worker 分发邮件/事件/Webhook/任务入队，指数退避/死信/重放/清理，支持多租户与指标）；接入 S4/S9/G8/关键入队点，提供管理端查看/重放；审计与保留期。
- 验收：Given 重复提交同 key 同 payload Then 返回同一结果且无重复副作用；Given 同 key 异 payload Then 409；Given 事务回滚 Then outbox 无记录、Redis 锁释放；Given worker 崩溃/重复投递 Then 至少一次投递且消费幂等；Given 失败重试上限 Then 进死信并可重放；Given 迁移/清理 Then 保留期后数据清除且审计保留。
- 测试/风险回滚/文档：并发幂等/outbox 重试/死信集成；单测 hash/锁/TTL；风险：中间件引入性能/兼容 → 仅 JSON 写端点、响应大小上限、渐进启用；回滚关闭中间件/outbox 分发切换回现有路径（保留表）。更新 architecture §4/§7、celery-tasks、openapi、runbook。

**D7 渐进发布/Canary 与租户灰度** — P2 · 依赖 v1.3.1 switches,M4,G2,F9 · 2.5d
- 目标/范围/文件/接口：新增 `core/rollout.py`/`erik_feature_rollout`（RLS/全局配置）：发布项（功能/路由/模型/前端版本）与规则（租户 allowlist、百分比按稳定哈希、租户属性/套餐、时间窗口），与 v1.3.1 8 项 kill switch 区分（kill switch=紧急关停，rollout=渐进放量）；管理 API/审计/手动推进/暂停/一键回滚；集成模型路由/feature flag 检查/前端 config；发布观察指标（错误率/延迟/失败率）联动 O10，可配置自动回滚钩子（谨慎，需人工确认或自动暂停）。
- 验收：Given 百分比 10% Then 同一租户稳定命中且可追踪；Given 加白/黑名单 Then 即时生效并审计；Given 紧急关停 Then 优先于 rollout 生效；Given 指标超阈值 Then 可暂停/通知（自动回滚需审核）；Given 回滚 Then 新请求立即回旧行为，历史记录保留；Given 跨租户 Then 404。
- 测试/风险回滚/文档：单测哈希桶/规则优先级/审计；集成与模型路由/开关交互；风险：灰度配置错误 → 二次确认/影响面预览/审计；回滚全部置 0% 或使用 kill switch。更新 architecture §5/§7、features、openapi、runbook。

**D8 质量工程：性能/混沌/模糊与覆盖率门禁** — P2 · 依赖 O3,O5a,O7,Px5 · 2.5d
- 目标/范围/文件/接口：CI/nightly 质量门禁：覆盖率阈值（backend unit/integration，新增代码不降低）；API fuzz/契约模糊测试（schemathesis 或等价，基于 OpenAPI）；前端 Playwright E2E 关键流程与 a11y 检查（与 Px9 协同）；混沌/故障注入用例（Redis/PG/RabbitMQ/对象存储/provider 超时与不可用，验证降级与恢复）；性能回归基线（Px5 指标接入 nightly，阈值告警）；质量看板与报告归档；不阻断普通 PR 的慢测试放 nightly。
- 验收：Given 新代码低于覆盖率基线 Then CI 失败/告警；Given OpenAPI 模糊测试发现 5xx/契约违约 Then 报表可复现并阻断 nightly；Given 注入 Redis/PG/provider 故障 Then 服务按设计降级不丢数据/不 500 泄漏；Given 性能回归超阈值 Then 告警并附基线对比；Given 关键 E2E 流程 Then CI 可跑。
- 测试/风险回滚/文档：门禁脚本/CI 配置与架构测试；风险：假阳性/耗时 → 分级门禁（PR 轻量、nightly 全量）、白名单需评审；回滚关闭单个门禁需记录理由。更新 architecture §8、docs/README、CI workflow、runbook。

**D9 发布工程：零停机/蓝绿与迁移演练** — P2 · 依赖 Px7,T5,D4 · 2.5d
- 目标/范围/文件/接口：`deploy/scripts/deploy.sh` 升级为蓝绿/滚动发布（新版本健康检查通过后切流、旧版本保留快速回滚）；扩展 `deploy/scripts/upgrade.sh`（T5）与迁移策略：expand-contract 检查清单、O9 分区/归档迁移演练、数据备份与回滚步骤；发布观察窗口与指标门禁（错误率/延迟/队列，联动 O10/D7）；发布日历/变更冻结/紧急发布流程；演练环境验证与 runbook。
- 验收：Given 发布新版本 Then 零停机切换或滚动，失败自动/手动回滚且健康检查恢复；Given expand-contract 迁移 Then 旧版本代码仍可运行（向后兼容）并可回滚；Given 分区/归档迁移 Then 预演通过并有备份/回滚记录；Given 发布后指标超阈 Then 按 runbook 回滚；Given 变更冻结期 Then 普通发布被流程阻断。
- 测试/风险回滚/文档：staging 演练记录/脚本 bash -n/架构测试；风险：双写/迁移不可逆 → 先备份、expand-contract 分阶段、禁止破坏性迁移一步到位；回滚保留上一版本镜像/静态包与数据库备份。更新 architecture §8、docs/ops/runbook、deploy docker、site 运维页。

### 3.13 执行与治理（X1–X3）

**X1 SPIKE-0：Walking Skeleton 与技术验证** — P0 · 依赖 当前代码基线 · 5.0d
- 目标/范围/文件/接口：Iter 0（1–2 周）：用现有基础设施 + mock provider + 真实 FFmpeg 跑通单租户垂直切片：上传 → 资产/版本 → 关键帧(mock) → 视频两段式(mock) → 导出/下载；同时验证 RLS + PgBouncer + Celery + SSE 并发、一次 8K 导出实测（CPU/内存/耗时/存储/成本）、真实图像/视频/审核供应商 API 契约与限额调研、HLS/CDN/ASR 技术验证；产出 `docs/ops/spike-0-report.md`（实测基线、风险、排期修正建议）并同步更新 Px5/Px7 基线；实现代码落在临时 spike 分支/可复用原型，不作为正式功能验收。
- 验收：Given Iter 0 完成 Then 垂直切片在一套本地 Compose 环境可复现跑通并附命令/耗时/资源数据；Given 8K 导出 Then 记录真实 ffprobe 输出、耗时、峰值内存、临时/最终存储大小；Given 真实供应商评估 Then 至少 2 家（图像/视频/审核）给出契约、价格、限流、合规结论；Given SSE/RLS/Celery 压测 Then 给出实测数字与瓶颈；Given 产出 Then 更新后续任务估算并识别必须前置的阻塞项。
- 测试/风险回滚/文档：spike 原型与报告；风险：spike 范围膨胀 → 严格单链路 1–2 周 timebox，超时立即砍细节只交结论；回滚丢弃 spike 分支，不影响 main。更新 docs/ops/spike-0-report.md、architecture §12、development-plan 估算。

**X2 GOV-0：Iter 0 启动包与交付治理** — P0 · 依赖 无 · 2.5d
- 目标/范围/文件/接口：冻结 v1.6 承诺范围（目标 ≈200–210 人日/保留 20–30% buffer；23 项 backlog 标记未立项/未预算）；确认团队实际 FTE/预算/首发区域/定价策略；指定 Design/UX、Legal/Compliance、Procurement、Pilot Ops 四类 owner；建立外部依赖 RAID 台账（供应商/支付/平台资质/合规评审/oss/ClamAV 等负责人+截止日+备选）；KPI/OKR 基线（北极星、质量/成本/时延/留存）与周报/月度评审机制；ADR/变更控制（新任务须等量替换已排期项）；确定 1–2 家试点客户候选与验收签署人；创建 `feat/v1.4`、SDD 台账、Iter 0/1 任务 brief。
- 验收：Given X2 完成 Then 有一页式 v1.6 承诺范围与 backlog 清单、负责人签认；Given 外部依赖清单 Then 每项有 owner/截止日/状态/备选方案；Given KPI 基线 Then 可在 Px8/Px5 中测算；Given 变更申请 Then 按变更控制流程记录/替换；Given 试点客户 Then 至少 1 家意向确认与验收人；Given Iter 0 启动物料 Then worktree/台账/brief 齐备。
- 测试/风险回滚/文档：管理产物走查（范围/RAID/KPI/ADR 模板）；风险：管理层未确认 FTE/预算 → 以保守范围启动并记录假设；回滚无（治理文件保留版本）。更新 docs/ops/iter0.md、development-plan §7、README 运营说明。

**X3 客户验证与成本/定价模型** — P0 · 依赖 无 · 2.0d
- 目标/范围/文件/接口：Iter 0（与 X1/X2 并行）：访谈 3–5 家 MCN/短剧工作室（剧本/分镜/资产/生成/审片/导出/成本痛点与付费意愿）；基于 X1 实测与供应商报价测算单分钟成本（8K/1080p 渲染、图像/视频/TTS/ASR/审核、存储/CDN/带宽）；形成套餐/定价/毛利/配额建议与 1–2 家试点意向/LOI；输出 `docs/ops/market-validation.md`；反馈修正 Px8 KPI 与 B1–B5 优先级（不新增功能任务，只调优先级）。
- 验收：Given Iter 0 完成 Then 访谈记录 ≥3 家（可匿名）与需求优先级矩阵；Given 成本模型 Then 覆盖各生成/渲染/存储/CDN 单项与单分钟成本、目标毛利与套餐价格带；Given 试点意向 Then 至少 1 家明确意向/验收人；Given 结论 Then 对 v1.6 范围/B1–B5 优先级给出书面调整建议；Given 数据 Then 不记录客户敏感信息/未授权 PII。
- 测试/风险回滚/文档：访谈提纲/成本模型表格/评审记录；风险：客户难约 → 内部/合作伙伴替代并标注样本偏差；回滚无（研究文档保留）。更新 docs/ops/market-validation.md、features §11、development-plan 范围/定价假设。

### 3.14 任务统计

| 轨 | 任务 | 数量 | 人日 | P0 | P1 | P2 |
|---|---|---|---|---|---|---|
| A 资产 | A3–A12 | 10 | 24.5 | 4 | 3 | 3 |
| G 生成/计费 | G2–G4,G5a–c,G6–G12 | 13 | 30.0 | 9 | 4 | 0 |
| R 审片/渲染 | R1–R4,R5b,R6a,R6b,R7–R15 | 16 | 37.0 | 5 | 4 | 7 |
| O 运营/运维 | O1a,O1b,O2–O11,O13–O15,O5a,O5b | 16 | 35.5 | 4 | 8 | 4 |
| FE 前端 | FE1–FE9,FE10a–c,FE11 | 13 | 31.0 | 11 | 2 | 0 |
| S 安全增强 | S1–S4,S6–S11 | 10 | 26.0 | 0 | 8 | 2 |
| L 适配器 | L1–L8 | 8 | 21.0 | 3 | 2 | 3 |
| T 存储/基础设施 | T1–T9 | 9 | 23.0 | 2 | 5 | 2 |
| Px 平台/文档/站点 | Px1–Px13 | 13 | 29.0 | 1 | 6 | 6 |
| D 债务 | D1–D9 | 9 | 16.5 | 0 | 2 | 7 |
| B 商业化 | B1–B5 | 5 | 12.0 | 0 | 2 | 3 |
| X 执行/治理 | X1–X3 | 3 | 9.5 | 3 | 0 | 0 |
| **合计** | | **125** | **295.0** | **42** | **46** | **37** |

> 校验：42+46+37=125；各轨人日合计 295.0。v1.6 主线为 102 项/≈238.5 人日（含 X1/X2/X3 与第四轮 P1），P2 backlog 23 项/≈56.5 人日（O13、R10–R13、A10、B4、D6、L7、S11、D7–D9、L8、A11、Px11、A12、R15、Px12、O15、Px13、B5、T9）不阻塞 v1.6.0。已交付基线：F1–F12、M1–M6、P1–P7、A1–A2、G1、R5a、S5（`/me` 平台管理员标记归 FE10b），不计入上表。总人日 295.0（不含评审/等待），按 4.5–5 FTE × 12 周（+缓冲）≈270 可用人日：主线余量约 31.5 人日/≈11.7%（健康缓冲应 ≥20–30%）；含 backlog 超出 25 人日、无法在 12 周内完成——**X2 必须将主线削减至 ≤210 人日、backlog 不纳入承诺；若纳入需增加 0.5–1 FTE 或延长 1.5–2 迭代**。

---

## 4. 依赖与并行策略

### 4.1 依赖图（关键边）

```mermaid
graph LR
  subgraph 资产
    A3; A4-->A5-->A6; A4-->A7; A4-->A8; A1done[A1 已交付]-->A9; A3-->A9; A4-->A10; A8-->A10; R8-->A10; A4-->A11; A8-->A11; G7-->A11; P2done[P2 已交付]-->A12; A10-->A12
  end
  subgraph 计费与任务
    G1done[G1 已交付]-->G2-->G3; G1done-->G10; G1done-->G11; A5-->G10; A6-->G10; G2-->G10
  end
  subgraph 生成
    G2-->G4; G3-->G4; A5-->G4; A6-->G4; A7-->G4
    G4-->G5a-->G5b-->G5c
    G2-->G6; G3-->G6; A5-->G6
    G3-->G7; G4-->G7; G5a-->G7; G6-->G7
    G2-->G8; G3-->G9; G2-->G11
    P5done[P5 已交付]-->L6; L6-->G4; L6-->G6
    G5a-->G12; G5b-->G12
  end
  subgraph 审片与渲染
    G3-->R1; G8-->R1; G1done-->R1
    G3-->R2; R1-->R2
    G8-->R3
    G2-->R4; G3-->R4; R1-->R4
    G3-->R6a; R1-->R6a; A3-->R6a; R6a-->R6b; A7-->R6b; G1done-->R6b; R5b-->R6b
    R5a-->R5b; R6b-->R8
    R6b-->R9
    G1done-->R7; R6b-->R8
    R4-->R10; G4-->R11; G5a-->R11; R6b-->R12; R8-->R12; G6-->R12
    R3-->R13; R7-->R13; R7-->R14; S9-->R14
    R3-->R15; R13-->R15; FE3-->R15
  end
  subgraph 运营
    G1done-->O1a; G2-->O1a-->O1b
    G2-->O2; G9-->O2; G1done-->O2
    G5c-->O7; R6b-->O7; O1a-->O7; O6-->O7
    G1done-->B1; O2-->B1; B1-->B2
    O1a-->O8; A4-->O8; G9-->O8
    G9-->O9; O2-->O9
    O3-->O10; O5a-->O10
    G7-->O11
    O1a-->O13; R7-->O13; Px8-->O13
    B3-->B4
    O7-->O14; Px9-->O14; O13-->O14; R7-->O14
    P7done[P7 已交付]-->O15; R1-->O15
  end
  subgraph 前端
    FE1-->FE2; FE1-->FE3-->FE4; FE3-->FE5; A4-->FE6; G1done-->FE7; G3-->FE7; R1-->FE8; R6a-->FE8; FE10a-->FE10b; O1a-->FE10a; B1-->FE10c; FE10a-->FE10c
    FE1-->FE11
    FE1-->Px7; T1-->Px7; FE1-->Px9
  end
  subgraph 加固
    G5c-->L3; G4-->L2; G6-->L4; R5b-->L5; A3-->D3; T2-->D3
    G1done-->T4-->T5-->T6
    O2-->B1; D5-->Px2
    B2-->B3; G11-->B3
    O3-->Px8; O7-->Px8
    F1done[F1 已交付]-->S9; S9-->R9
    L6-->S10; R6b-->S10; O8-->S10
    R6b-->T7; A3-->T7; G2-->T8; T1-->T8
    G2-->D6; S4-->D6; L1-->L7; L4-->L7; L6-->L7; O11-->L7
    S1-->S11; F7done[F7 已交付]-->S11; T6-->S11
    M4done[M4 已交付]-->L8; L7-->L8; B3-->L8
    F9done[F9 已交付]-->D7; G2-->D7; M4done-->D7
    O5a-->D8; Px9-->D8; O7-->D8
    Px7-->D9; T5-->D9; D7-->D9
    S10-->Px10; O8-->Px10; O9-->Px10
    R7-->Px11; S4-->Px11; Px10-->Px11
    Px10-->Px12; T6-->Px12
    S9-->Px13; Px1-->Px13
    B2-->B5; B3-->B5
    O1a-->T9; Px8-->T9; O3-->T9
    X1; X2; X3
  end
```

> 注：`F*`/`M*`/`P*`/`A1`/`A2`/`G1`/`R5a` 已交付，视作已完成节点；第二轮新增以 A9/G12/L6/O9/O10/O11/Px7/Px8/T6/B3/S9 加入图中；第三轮新增以 S10/T7/T8/Px9/O13/R10–R14/A10/B4/D6/L7 加入图中；第四轮新增以 S11/D7/D8/D9/Px10/L8/A11/O14 加入图中（R14 前移 P1）；第五轮新增以 X1/X2/Px11/A12/R15/Px12/O15/Px13/B5/T9 加入图中；第六轮新增 X3（客户验证/成本定价）加入图中；未画出的次要边见各任务「依赖」字段。

### 4.2 并行泳道（按角色）

| 时间窗 | 后端-生成/计费（Backend A） | 后端-审片/运营/安全（Backend B） | 前端（FE） | QA/安全 | DevOps/基础设施 | 文档/站点 |
|---|---|---|---|---|---|---|
| Iter 0 | X1 Walking Skeleton/8K 实测 | X2 治理/范围冻结/RAID | Px7/Px9 预研 | X1 验证 | X1 staging/CI 基线 | X3 客户访谈/成本定价；文档基线（125 项） |
| Iter 1 | G2→G3、A3/A9 支援 | A4/A5/A6/A8,A7 | FE1→FE2→FE3、Px7/Px9 协同 | D1,D5 | T1、Px7 staging/CI | 文档基线维护（本轮 125 项已更新） |
| Iter 2 | G4,G5a,G5b,G5c,G6,G7,G10,G11、L6/A9 | G8,L1 预研 | FE4→FE5→FE6 | L1/L6 契约夹具（QA 起） | T1 收尾、Px7 验收 | OpenAPI/docs 同步→**v1.4.0** |
| Iter 3 | G9、R6b（与 B 协同） | R1,R2,R3,R4,R5b,R6a,R6b,R7,G12 | FE7→FE11 | L2/L3/L6 回归 | O4 脚本预研 | Px2 草案 |
| 缓冲（春节） | 余量/返工 | O2,O3,O4、S1,S4 | 缓冲 | L1 收尾、D2/D3 | S4 预研 | site 文案 |
| Iter 4 | O1b、O6、B1 协同 | O1a,O5a,O5b,O6,O7,O8,O10,S2,S3,B1 | FE8→FE9→FE10a→FE10b→FE10c | O5b、O7 E2E、O10 演练 | O5b CI、S7 | 发布说明→**v1.5.0** |
| Iter 5 | L2,L3,L4 缺陷、L5、B3 | S6,S7,S10、Px10、O1b 收尾、O9 | FE 缺陷与 FE10c 收尾 | L4 契约、Px8、S8 起 | T2,T3,T4、T8、Px1/Px2/Px3 | Px3 站点同步/法务文档 |
| Iter 6 | L5,B2 缺陷、T7、D2/D4 | S8、S9、O11、O14、R14、R8/R9 | 试点反馈修复 + UAT | Px5 基准、O7 回归 | T5,T6、Px6 | Px4,Px6、site 同步→**v1.6.0** |
| Phase 2/3 backlog | L7/L8、D6–D9、A11、A12、T9（余量时） | O13、O15、S11、R10–R13、A10、B4、B5（按优先级） | Px11/Px12/Px13/R15 UI 扩展 | 评估/回归 | 无阻塞任务 | 文档按需 |

### 4.3 关键路径

`A4 → A5 → A6 → G2 → G3 → G4 → G5a → G5b → G5c → R1 → R6a → R6b → O7 → v1.5.0`

- 缓冲点：A4（Iter 1 第 2 天）、G2（Iter 1 第 5 天）、G4（Iter 2 第 5 天）、R6b（Iter 3 第 8 天）、O7（Iter 4 第 8 天）。
- 关键路径上的任务不得并行压缩：任何一天延期直接顺延里程碑；非关键任务（A3/A7/A8/A9/G6/G8/G9/G10/G11/G12/L*/O1–O4/O8–O11/S*/T*/Px*/D*/B*）应优先吸收延期。
- Iter 0 前置：`X1 → X2 → Iter 1..6`（Walking Skeleton/技术基线与范围冻结/治理必须在 Iter 1 前完成或与首周并行）；
- 次关键路径：`FE1 → Px7/Px9 → FE4–FE11（前端交付/CI 与设计系统/可访问性）`、`L6 → G4/G6（真实审核）`、`G5a/G5b → G12（Provider 回调）`、`L6 → S10 → 试点合规签核`、`G2/T1 → T8（公平调度）`、`R6b → T7（媒体播放）`；L6/A9/Px7/Px9 为 P0/P1 早期任务，Iter 1–2 并行且不得挤占无剩余空间。P2 backlog（O13、R10–R14、A10、B4、D6、L7）不进入关键路径。
- 前端关键链 `FE1 → FE2 → FE3 → FE4 → FE6 → FE7 → FE8 → FE10a → FE10b` 与后端并行，接口契约以 `docs/openapi.json`+`api.md` 为准，FE 用 msw 解耦；后端端点变更须当天推送 openapi 更新（Px1 校验）；FE11（导出/字幕编辑器）依赖 v1.3.0 已交付 API，可与 Iter 2–3 并行；Px7 前端静态托管/CI/staging 随 FE1 同步启动。

### 4.4 里程碑甘特表

| 迭代 | 周期 | 任务集合 | 出口判据（Exit Criteria） | Owner 角色 |
|---|---|---|---|---|
| **Iter 0** | 12-28–01-02（与 Iter 1 首周并行） | X1,X2,X3 | Walking Skeleton 跑通并输出 8K 渲染/SSE/RLS/Celery 实测基线；v1.6 承诺范围冻结（目标 ≈200–210 人日）、backlog 23 项未立项、FTE/预算/owner/外部依赖 RAID/KPI/试点客户就绪；X3 客户访谈/成本定价/试点意向完成 | TL + PM + DevOps + QA + Ops + Sales |
| Iter 1 | 12-28–01-08 | A3,A4,A5,A6,A7,A8,G2,G3,T1,Px7,Px9,FE1,FE2,FE3,D1,D5 | 资产库 CRUD/版本/授权/绑定/派生/搜索集成绿；任务编排/取消/幂等、状态机/版本/stale 绿；FE 登录+会话+SSE 骨架；Px7 前端构建/静态托管/CI/staging/迁移门禁绿；Px9 设计系统/可访问性基线绿；worker 架构测试绿（9 队列） | TL + Backend A/B + FE + QA + DevOps |
| Iter 2 | 01-11–01-22 | G4,G5a,G5b,G5c,G6,G7,G8,G10,G11,L2,L3,L6,A9,FE4,FE5,FE6 | mock 全链路（绑定→关键帧→视频→配音→SSE→版本/stale→预扣/结算/导出/ASR 计费）集成绿；FE4–FE6 可用；L2/L3/L6 适配器契约测试绿（无外呼）；A9 大文件分片/续传绿；openapi/docs/README 同步；**tag `v1.4.0`** | TL + Backend A + FE + Security |
| Iter 3 | 01-25–02-05 | R1,R2,R3,R4,R5b,R6a,R6b,R7,G9,L4,G12,FE7,FE11 | 审片/版本/批注/连续/SRT/多镜头渲染/AI 标识/通知/e2e 子集集成绿；G12 Provider 回调验签/与轮询竞争幂等绿；ffmpeg 流水线测试绿；storage lifecycle 测试绿；FE7、FE11 可用 | Backend B + FE + QA |
| 缓冲 | 02-08–02-19 | O2,O3,O4,S1,S4,L1,D2,D3 子项 | 独立任务可完成；无阻塞性未完成项 | 全员轮值 |
| Iter 4 | 02-22–03-05 | O1a,O1b,O5a,O5b,O6,O7,O8,O10,S2,S3,B1,FE8,FE9,FE10a,FE10b,FE10c | 运营后台 API+UI（含开关/套餐）；安全套件+E2E 进 CI 全绿；O10 告警规则/on-call 演练；2FA/验证码；备份脚本/runbook；seed demo；套餐/月度发放；**tag `v1.5.0`** | Backend B + FE + QA + DevOps |
| Iter 5 | 03-08–03-19 | L4 回归,L5,S6,S7,S10,T2,T3,T4,T8,Px1,Px2,Px3,Px8,Px10,O9,B2,B3 | 真实图像/视频/TTS 契约测试绿；oss 兼容报告；运行角色集成绿；缓存/限流韧性/供应链扫描上线；S10 合规备案材料评审；Px10 法务/隐私/DPA 文档与 DSR 流程评审；T8 多租户公平调度验收；SDK/文档/站点/分析自动化；O9 生命周期/租户退出；B2 支付/账单、B3 计费运营 | Backend A + Security + DevOps + Docs |
| Iter 6 | 03-22–04-02 | T5,T6,T7,S8,S9,R14,O14,Px4,Px5,Px6,R8,R9,O11,D4,D2 收尾 | 备份/HA-DR 演练、T7 媒体播放/CDN 验收、安全预演、SLO 基准、quickstart/私有化/发布流水线完成；S9 API Key/Webhook；R14 IM 通知渠道；O14 试点运营包/UAT 签收；O11 模板/评估；BGM/平台发布等 P2 可滑；**tag `v1.6.0`**；试点就绪签收 | TL + DevOps + Security + Docs + Ops |
| Phase 2/3 backlog | v1.6.0 后/迭代余量 | O13,R10,R11,R12,R13,A10,B4,D6,L7,S11,D7,D8,D9,L8,A11,Px11,A12,R15,Px12,O15,Px13,B5,T9 | 不阻塞 v1.6.0；按业务优先级启动；每项独立验收（见 §3）；**23 项不得挤占 v1.6 主线** | TL + Backend A/B + FE |

---

## 5. 团队分工与协作机制

### 5.1 角色与职责（兼岗假设）

| 角色 | 人数 | 主责 | 关键交付 |
|---|---|---|---|
| Tech Lead / PM | 0.5 | 范围冻结、任务派发/验收、合并门禁、发布与版本 | 里程碑 tag、范围变更裁决、进度看板 |
| Backend A（生成/计费/适配器） | 1 | G2–G12、L1–L8、A9–A12、S4、D6、T9 | 生成流水线、账本、供应商/审核适配器、大文件上传/导入、评估与模型生命周期 |
| Backend B（审片/运营/安全） | 1 | R1–R15、O1a/O1b、O2/O6/O8–O15、S2/S3/S6/S10/S11、B1–B5、D6–D9 | 审片渲染/视觉一致性/实时协作、运营后台/试点、通知渠道、告警/数据生命周期、审批流、合规与订阅计费 |
| Frontend | 1 | FE1–FE11、Px7/Px9/Px11–Px13 协同、FE2 后端 cookie 改造、FE10b `/me` | 工作台、导出/字幕编辑器、运营后台 UI、前端 CI/staging、设计与本地化/白标/门户 UI |
| QA / Test | 0.5–1 | O5a、O7、D1、O3 回归、L1/L6/L7 契约夹具、Px5/Px8 基准、X1 验证 | 测试资产、E2E/安全套件、验收度量、模型评估、Walking Skeleton 实测 |
| Security | 0.5 | S1–S11、O5a 评审、L6/S10/Px10 会签、S8 演练 | 安全基线、审核/AI 合规、法务治理、整改闭环 |
| DevOps / Infra | 0.5 | T1–T9、O3/O4/O9/O10 部署面、O5b/S7 CI、Px7 部署、Px6、X1 | Compose/CI/备份/告警/HA/CDN/公平调度/升级脚本/BI 数据层 |
| Docs / Site | 0.5 | Px1–Px5/Px10–Px13、release notes、README/docs/site 同步 | 文档站点、法务/I18N/开发者门户与发布说明 |
| TL/PM + Governance | 0.5 | X2/X3、范围/预算/风险/干系人治理 | v1.6 承诺冻结、RAID/KPI/变更控制、客户验证/成本定价、试点/验收 |

### 5.2 RACI 摘要

| 工作域 | TL/PM | Backend A | Backend B | Frontend | QA | Security | DevOps | Docs |
|---|---|---|---|---|---|---|---|---|
| 资产/生成/计费 A* G* | A | R | C | C | C | C | I | I |
| 审片/渲染 R* | A | C | R | C | C | C | I | I |
| 前端 FE* | A | C | C | R | C | C | I | I |
| 运营/安全 O* | A | C | R | C | R(O5a/O7) | C | R(O3/O4/O5b) | I |
| 安全增强 S* | A | C | C | I | C | R | C | I |
| 适配器 L* | A | R | I | I | C | I | I | I |
| 基础设施 T* | A | I | I | I | C | C | R | I |
| 商业化 B* | A | C | R | C | C | C | I | I |
| 文档/站点/发布 Px* | A | I | I | C | C | C | C | R |
| 债务 D* | A | C | C | I | R | C | I | I |
| 执行/治理 X* | R/A | C | C | C | C | C | C | C |
| 里程碑发布 | R | C | C | C | C | C | C | C |

> R=负责执行，A=最终问责（TL/PM 或域主），C=协作/评审，I=知会。安全合规模板（consent/审核/AI 标识）由 Security 会签。

### 5.3 分支、worktree 与合并策略

- **基线**：代码基线 tag `v1.3.1`（`5b62f08`）+ v1.3.2/v1.3.3/v1.3.4/v1.3.5 安装链路、安全 / 就绪、账号恢复 / SMTP 与文档更新 + v1.3.6 大数据分析链路规划（文档发布）+ v1.3.7 安全 / 计费 / 可靠性 / 运维加固；规划文档基线 `main` / tag `v1.3.6`（125 项计划）；同步 `dev` 与 `site/`。
- **每任务一 worktree + 一分支**：`feat/v1.4-<taskid>`（如 `feat/v1.4-G4`），基于集成分支；一任务一写者；共享文件（`main.py`、`celery_app.py`、`docker-compose.yml`、`docs/openapi.json`、`pyproject.toml`）由 TL/集成 owner 合并，其他任务通过 PR 提交变更意图。
- **合并**：PR 到 `feat/v1.4`，需 1 名评审（安全相关需 Security 评审）+ CI 全绿；迭代末 `feat/v1.4` 合入 `main`、打 tag、同步 `dev`（docs/`site/`）。禁止直接推 `main`；tag 只用 `vX.Y.Z`。
- **SDD 流程**：每任务先写 `task-<ID>-brief.md`（或复用现有 brief）→ 实现→测试→自检→review→修复轮（≤5）→ `task-<ID>-report.md` 更新 `progress.md`；任务报告必须列出偏离、风险、测试命令结果。
- **接口先行**：后端先提交 openapi/schema 变更或契约文档，前端以 msw 先行；跨轨共享的 `transition_shot`/`prepare_task`/`events`/`create_hold` 签名在 §3 已冻结，变更需 TL 批准并通知 FE/QA。

### 5.4 评审与测试门禁

1. 代码评审：规格符合性 + 质量（可读/边界/错误/日志/无密钥）+ 安全（权限/RLS/输入校验/载荷卫生）。
2. 每任务 Definition of Done：lint（ruff）、mypy、lint-imports、相关 unit+integration+architecture 全绿；新增端点 openapi 已再生；文件 <500 行；无新增 secret；docs 更新或标注由 Px2 同步。
3. 安全影响任务（A5/A6/G1/G2/G11/G8/O1a/O5/S*/T4/FE2）：额外跑 `tests/security` 相关用例并让 Security 会签。
4. 发布门禁：全量 `pytest`（unit+integration+architecture+security+e2e）绿；单 head alembic；已执行升级/回滚演练（v1.4+）；已更新 release notes；业务开关相关回归全绿。

### 5.5 协作节奏

- 每日异步站会（15 分钟）：昨日完成/今日计划/阻塞；阻塞 >4h 升级 TL。
- 每周二/四：设计评审+代码评审窗口（每次 ≤45 分钟）。
- 迭代节奏：Day 1 启动（范围确认、任务认领、依赖复核）→ Day 4-5 中期检查（燃尽/阻塞）→ Day 9 代码冻结 → Day 10 验收/回顾/发布。
- 度量：迭代燃尽、CI 绿率、review 返工轮数、新增测试数/覆盖率变化；连续 2 天偏差 >20% 触发范围调整（砍 P2 → 砍 P1 顺序由 TL 决定）。

### 5.6 风险登记（Top 10）

| # | 风险 | 概率 | 影响 | 缓解 | 触发条件/应对 |
|---|---|---|---|---|---|
| 1 | 真实视频/图像/TTS/审核/视觉模型供应商接入的不确定性（商务、配额、API 变更、内容安全与合规资质）与 8K 渲染成本未知 | 高 | 高 | X1 在 Iter 0 实测 8K 渲染/SSE/RLS/Celery 并调研 ≥2 家供应商；L2/L3/L4/L6/L7 以 mock transport+录制 fixture 先行；供应商可配置；`_mock` 永久兜底；Iter 2 前拿 L2/L3/L6 凭据/文档，Iter 5 前拿 L4 凭据；S10 合规清单提前法务评审 | 触发：X1 实测超限或 Iter 2 前无 L2/L3/L6 凭据 → 以 mock 契约交付并把真实外呼冒烟降级为「试点时执行」，版本注记已知限制；L6/S10 不可用则保持 fail-closed + 人工复核并阻断试点 |
| 2 | FFmpeg 渲染稳定性/字体/CPU 资源 | 中 | 高 | 镜像固定 ffmpeg+fonts-noto-cjk；独立 render worker 限资源（T1）；分阶段产物；`@pytest.mark.ffmpeg` 集成；字体缺失退化 box 水印 | 触发：render 失败率 >10% 或 p95 >10min → 降并发/拆阶段/增 worker，必要时降级 720p 预设 |
| 3 | 应用层加密/密钥管理导致凭据不可读或数据丢失 | 中 | 高 | 多 key 版本 `v{ver}:{key_id}:`；轮换保留旧 key；runbook 双人保管；预发演练 | 触发：解密失败告警 → 回退到上一 key 并保留新旧并存，禁止直接覆盖旧 key |
| 4 | 生产 DB 角色收权破坏现有 superuser 旁路（auth/tenant/worker） | 中 | 高 | T4 内先盘点并改造 `SessionLocal` 旁路为 SECURITY DEFINER/`with_tenant`；全量集成在 `app_runtime` 下回归；分阶段切换 | 触发：staging 切换后 5xx/RLS 拒绝 → 立即切回旧 `DATABASE_URL`，修复后再切 |
| 5 | 前端工作台进度滞后/设计系统缺位阻塞试点；前端缺 CI/staging/部署基座 | 中 | 高 | FE1–FE3、Px7、Px9 首迭代完成（构建/CI/staging/静态托管/设计系统与 a11y 基线）；后端先推 openapi/契约；msw 解耦；P2/P1 可滑；FE11 复用 v1.3.0 API 先行 | 触发：Iter 2 末 FE5 未完成 → 砍 FE9 高级图表、FE10c P2 项，保 FE4–FE8 主链路；Px7/Px9 未完成则阻断 v1.4.0 |
| 6 | 计费口径偏差（hold 差额、单位、并发超扣、缓存计费、导出/ASR 计费） | 中 | 高 | G1 并发/幂等/估算单测+集成；G11 统一导出/ASR 计量；L2–L4 与 `unit` 对齐；对账脚本（成本 vs ledger）；缓存命中 release | 触发：对账差 >1% 或负余额频发 → 冻结结算发布 hotfix + 重算对账 |
| 7 | 安全/合规缺口（2FA/验证码/加密/真实审核/AI 标识与备案/法务文档/DSR/审计 WORM 未上线，或安全套件发现高危） | 中 | 高 | S 轨排入缓冲/Iter 4–6；L6 审核、S10 AI 合规与备案、Px10 法务/隐私/DPA 文档、O9 数据生命周期、O5a/O5b 进 CI；S8 预演；合规检查点进发布清单 | 触发：安全套件红或 S8 P0/P1 或 L6/真实审核/S10/Px10 不可用 → 阻断发布/试点，修复+回归后再发 |
| 8 | oss 实机兼容性差异（bucket policy/HEAD 404/presigned POST 不支持） | 高 | 中 | T2 实机验证；`verify_storage.sh`；runbook 给出替代方案（put 模式、公开读桶或 nginx 代理） | 触发：verify 失败 → 切 `S3_PRESIGN_MODE=put`+按 runbook 配置；仍失败则 v1.6 仅支持 MinIO 并注明 |
| 9 | Worker/队列/资源争用与多租户噪声（RabbitMQ 积压、render CPU 抢占、poll 延迟、大租户挤占） | 中 | 中 | T1 容器隔离+资源限额；T8 多租户公平调度/配额；队列深度/轮询延迟指标（O3）；扩容阈值（architecture §12） | 触发：队列深 >100 或 poll 延迟 >30s 或租户间等待差异超 SLO → 增 worker 副本/启用 T8 加权调度/render 独立主机 |
| 10 | 迭代范围膨胀（125 项/295.0 人日；主线 102 项/238.5 人日；含 backlog 超 270 可用人日 25 人日） + 春节假期造成里程碑滑坡 | 高 | 高 | **规划冻结（第六轮）**：候选池不再新增；P2 全部可滑（R8/R9、S9、O11、Px4/Px6、T6、Px8；plus backlog 23 项：O13、R10–R13、A10、B4、D6、L7、S11、D7–D9、L8、A11、Px11、A12、R15、Px12、O15、Px13、B5、T9）；**backlog 23 项不得纳入 v1.6 承诺**；X2 在 Iter 0 将主线削减至 ≤210 人日；春节缓冲只排独立任务；燃尽图跟踪 | 触发：连续 2 天偏差 >20% 或 X1 实测显示主线超容量 → X2 按预案砍 P2→P1 最低价值项并公告；若纳入 backlog 则 v1.6.0 必须延后 1.5–2 迭代并增加 0.5–1 FTE |

---

## 6. 质量与安全验收门禁

### 6.1 阶段测试矩阵

| 阶段 | 单元 | 集成 | 架构 | 安全 | 契约 | E2E | 性能/演练 |
|---|---|---|---|---|---|---|---|
| Iter 0 | Spike 原型单测/基准脚本 | Walking Skeleton E2E（mock provider + ffmpeg） | X1 环境/基线证据 | — | 供应商/审核 API 调研 | ▲ 垂直切片 | 8K 渲染/SSE/RLS/Celery 实测基线；X2 范围/RAID/KPI 签认；X3 客户访谈/成本定价/试点意向 |
| Iter 1 | 状态机/CAS、媒体签名、账本舍入、upload composable 单测、前端构建、设计 tokens/a11y 基线 | 资产 CRUD/版本/授权/绑定/派生/搜索、任务 API、状态机 | 新模块 import 边界、RLS 覆盖、compose worker、nginx、前端 CI 流水线 | 越权/跨租户/载荷卫生用例（随任务） | openapi diff、前端类型 | — | staging 部署/回滚冒烟、a11y 扫描 |
| Iter 2（v1.4.0） | 生成服务分支、SSE 白名单、提示词快照、导出/ASR 计费单位、分片签名 | keyframe/video 两段式/tts/rerun/batch/preflight/SSE/导出与 ASR hold 结算、A9 分片续传 | import 边界、OpenAPI 确定性、alembic 单 head | 生成权限/幂等/预扣越权/开关 503 | openapi diff、L2/L3/L6 fixture | ▲ E2E 子集（无渲染） | — |
| Iter 3 | 连续性规则穷举、SRT 格式/解析、版本恢复、多镜头流水、G12 验签 | 审片/批注/连续性/字幕/多镜头渲染/通知/G9/G12 | worker 隔离、RLS、render 无外网 | 审片权限/通知载荷卫生/回调伪造 | — | ▲ E2E 子集（含渲染） | ffmpeg 本地基准 |
| Iter 4（v1.5.0） | 熔断/2FA/验证码/套餐周期/导出包、O10 规则 | 运营后台、break-glass、redispatch、seed、邮件、B1 月度发放、O8 导出 | CI workflow、deploy 产物、compose | 全套 `tests/security` 进 CI | — | ✅ 全链路 `test_mvp_flow` | 备份恢复脚本冒烟、告警演练 |
| Iter 5 | KMS 轮换、captcha、outbox、adapter 单测、支付 webhook、B3 计价、S10 标识/合规校验、T8 公平调度单测、Px10 DSR/泄露流程 | oss 实机、运行角色、邮件出箱、真实 adapter（mock transport）、缓存降级、O9 生命周期、B3 对账、Px8 指标、T8 多租户公平性、DSR 导出/删除演练 | supply-chain pin/SBOM | 安全套件回归+新用例、Prompt Injection 基线 | LLM/图像/视频/TTS/ASR/审核 契约 fixture | 回归 | oss 故障演练、生命周期 dry-run、合规/法务评审 |
| Iter 6（v1.6.0） | 零散、S9 签名、T7 流媒体签名/防盗链、R14 渠道适配器 | 全量回归、T6 HA/DR 演练、S9 Webhook 投递、T7 HLS/DASH 转码与播放、R14 渠道发送/O14 UAT 演练 | 全部 | S8 整改项回归 | SDK/TS 类型 diff | E2E 全量 | 基准报告、备份/HA-DR 演练、SLO 基线、CDN 缓存/播放、试点 UAT |
| Phase 2/3 backlog | Px11/A12/R15/Px12/O15/Px13/B5/T9 等单测（按任务） | 对应功能集成（按任务） | 按需 | 按需 | 模型评估报告（L7/L8） | 按需 | 按需 |

> 图例：✅ 必跑且阻断发布；▲ 发布前必跑（可在分阶段 E2E 内）；— 不适用。每个任务的测试要求见 §3 各任务行。

### 6.2 性能与容量目标（与 architecture §12 阈值一致）

| 指标 | 目标 | 测量/触发 |
|---|---|---|
| 读接口 API p95（分镜列表/资产搜索/估费） | ≤300ms（本机基线） | Px5 基准；超阈值先查 N+1/缺索引 |
| 任务创建 p95（含预扣与配额校验） | ≤500ms | 并发预扣测试 |
| 并发预扣无超扣 | 20/50 并发 0 超扣、0 负 available | G1/G2/G11 集成 + Px5 |
| SSE 连接 | 单实例 2k 连接无错误（网关前） | 超阈值→多实例/网关调优（architecture §12） |
| 异步任务轮询延迟 | poll 间隔 8–15s，poll_jobs 批处理 ≤5s | 超阈值→增加 poller 实例 |
| 单集 30 镜头渲染时长 | ≤10 分钟（预发硬件）；超 10min 触发阈值评估 | R6b/Px5 基准 |
| 导出任务（单源） | 1080p 1 分钟视频 ≤60s（渲染 worker 单并发） | Px5 基准 |
| 任务成功率 | 单镜头首跑 ≥70%（mock/真实试运行校准），重跑后 ≥90% | features §11 验收指标 |
| 单集 30 镜头人工 | ≤1 天（试点校准） | 试点度量 |
| 容量扩展触线（另立项） | 生成表 >50M 行、任务并发 >200、SSE >2k、episode >80 镜头 | architecture §12 |

### 6.3 合规检查点（每版本必须逐项签核）

- [ ] **AI 标识**：成片显式水印/角标（文本可配，不可缺省关闭）+ 隐式元数据（render_job_id、content 编号）；独立产物（关键帧/视频/配音/派生图）写隐式元数据；单源导出与多镜头合成均覆盖；C2PA/国内标识要求与 `verify_ai_label` 校验通过（S10）；算法备案/安全评估材料与供应商数据条款已评审。
- [ ] **授权留痕**：A5 consent 有效（likeness/voice/copyright）；真人肖像/声音克隆未授权时 422 `CONSENT_REQUIRED`；授权到期/撤销阻断生成；BGM/音效版权校验（R8）。
- [ ] **内容审核门禁**：文本/参考图/关键帧/视频/配音/成片输入输出均过 `guard_*` 并留 `erik_moderation_record`；blocked 不自动重跑，仅人工复核；真实审核 provider（L6）已配置且策略版本（`policy_version`）写入；审核不可用时按 fail-closed + 人工复核；Prompt Injection 基线测试通过（S10）。
- [ ] **审计只追加**：管理操作/break-glass/预算 force/冻结/密钥吊销/提权/导出下载/开关操作/数据导出均写 audit；事件/通知/审计/日志不含签名 URL/token/PII。
- [ ] **隐私最小化**：载荷白名单（G8/R7/S9）；数据留存清理（G9/O9）；软删与回收站语义一致；错误响应不泄漏输入（422 去 ctx）；数据导出（O8）脱敏；租户注销/匿名化与留存/法律保留可执行；审计 WORM 可验证。
- [ ] **凭证安全**：无密钥入库/入日志；凭据密文 + 轮换（S1）；SMTP/第三方/支付密钥仅 env 或加密存储 + 脱敏探测（M2/S4/B2）；企业 SSO/SCIM/租户 KMS（S11，Phase 3）。
- [ ] **法务与数据保护文档**：隐私政策/条款/DPA/子处理者清单/RoPA/Cookie 同意/DSR 流程/数据泄露通知/许可登记/security.txt 已评审发布（Px10）；数据驻留与租户密钥方案已确认（S11，Phase 3）；财务/税务规则与电子发票方案确认（B5，Phase 2）。
- [ ] **多语言与白标合规**：邮件/通知/API 消息本地化覆盖与回退检查（Px11，Phase 2）；白标自定义域/品牌不隐藏平台合规/AI 标识且通过 XSS/a11y 校验（Px12，Phase 3）。
- [ ] **质量与发布门禁**：覆盖率/性能/模糊/混沌/E2E 门禁（D8）；蓝绿/零停机/expand-contract 迁移演练（D9）；渐进发布/回滚演练（D7，Phase 2）。
- [ ] **访问控制**：`/admin/*` 仅平台管理员；2FA 可强制（S3）；break-glass 带 TTL+reason+audit；跨租户 404；RLS 在运行角色下生效（T4）；业务关停开关不可关闭审核/审计/登录/读取。
- [ ] **业务连续性**：备份/恢复演练通过（T5）；`/readyz`、指标与告警可用（O3/O10）；关停开关可运行时降级（v1.3.1）；staging 部署与回滚演练通过（Px7）；设计系统/可访问性与 UAT 基线通过（Px9）；数据生命周期/租户退出演练通过（O9）；媒体播放/CDN（T7）与多租户公平调度（T8）验收通过；试点运营包/UAT 签收（O14）；IM 通知渠道（R14）验收。

### 6.4 发布检查清单（每个 `vX.Y.Z` tag 前）

1. [ ] 版本号同步：`backend/pyproject.toml`、README/README.en、docs 标题版本与日期、`docs/openapi.json info.version`、`site` 版本记录、`frontend/package.json`（如有）。
2. [ ] 变更审阅：所有 PR 已合并到 `main`；CHANGELOG/release notes（`docs/release-notes/vX.Y.Z.md`）完成；范围外变更已确认。
3. [ ] 数据迁移：`alembic heads` 仅 1 个；在旧库上执行 `alembic upgrade head` 通过；新迁移向后兼容/可回滚；新表/列 `GRANT` 完成。
4. [ ] 测试门禁：lint/unit/integration/architecture/security（+e2e，v1.5+）全绿；`docs` 一致性检查通过；OpenAPI 确定性 diff 为空；SDK/TS 类型已再生。
5. [ ] 文档与站点：features/architecture/deploy/README 更新；dev 分支 `docs/` 同步；`site/` 构建无死链并更新版本记录；`check_docs.py` 通过（含 `.env.example` 键一致性）。
6. [ ] 部署演练：在 staging 按 release 镜像执行部署/升级脚本（Px7 迁移门禁）、前端构建发布、健康检查 `/healthz`（+`/readyz`）、回滚上一 tag 演练；备份已执行（升级前）；告警规则已加载（O10）。
7. [ ] 发布操作：release 提交（仅版本号信息）+ annotated tag `vX.Y.Z` + GitHub Release（notes、镜像 digest、SBOM 附件）+ 静态站点发布。
8. [ ] 回滚方案：记录上一稳定 tag、镜像 digest、迁移回滚/兼容策略（expand/contract）、数据备份位置与恢复命令；watch 24h 关键指标（5xx、任务失败率、队列深度、扣费一致性、feature_disabled 计数）。
9. [ ] 签核：TL/PM 最终确认；Security 对合规检查点签核（§6.3）；S10 AI 合规/备案与法务评审通过（试点前）；Px9 UAT 签字（试点前）；P2 backlog 是否纳入本次发布已确认。

---

## 7. 近期 2 个迭代启动清单（Next Actions，33 项）

> 目标：Iter 0–2（2026-12-28 → 2027-01-22）可立即派发。每项标注理由与依赖；#31/#32/#33（X1/X2/X3）为 Iter 0 开工前置。

| # | 任务 | 理由 / 为何现在做 | 依赖 | 责任 | 建议起止 |
|---|---|---|---|---|---|
| 1 | **规划基线更新收尾**：v1.3.1 基线与 125 项 v1.4–v1.6 计划已更新至 `feature-breakdown.md`/`development-plan.md`；同步 docs/README/README*/features/architecture/deploy 中的旧计数引用；D5 的 `.env.example` 缺键需在有权限环境补（当前会话权限受限） | 前五轮 124 项基线已落地；第六轮新增 X3（P0 Iter 0）并宣布**候选池冻结**；**X2 必须将 v1.6 主线削减至 ≤210 人日、23 项 backlog 不纳入承诺，不再新增任务** | 无 | TL + DevOps | 12-28（0.5d） |
| 2 | **T1 Compose worker 扩容** | G4/G5/G6/R4/R6 本地/集成运行前提；已交付 worker-audio/render，仍缺 image/video/check/media；render 需无外网+限额 | F2/A2✓、v1.3.0 worker 部分✓ | DevOps | 12-28 → 12-30（1.5d） |
| 3 | **A3 媒体网关** | 小体量、贯通媒体读链路；统一导出下载到 `/media/`；解锁 A7/R6/FE 预览 | F4✓/F1✓ | Backend A | 12-28 → 12-29（2d） |
| 4 | **A4 资产/版本 CRUD** | 资产库核心，A5/A6/A7/A8/FE6/G4 的共同前置；先做可并行铺开 | A1✓/F11✓ | Backend A | 12-29 → 01-02（3d） |
| 5 | **A5 授权记录与校验** | 合规硬要求；A6/G4/G6 依赖 | A4 | Backend A | 01-02 → 01-04（2d） |
| 6 | **A6 绑定 + `transition_shot`** | 状态机入口；同时解锁 G3/G4/G10；`transition_shot` 签名冻结 | A4/A5/P3/P7✓ | Backend A | 01-04 → 01-06（2.5d） |
| 7 | **A7 media.derive** | 生成产物缩略图/预览/隐式元数据依赖；R6b 依赖 ffmpeg 工具层；复用 v1.3.0 ffmpeg | A1✓/A4 | Backend B | 01-02 → 01-05（2.5d） |
| 8 | **A8 资产搜索/引用统计** | 影响面小、解耦；FE6 列表接口 | A4 | Backend B | 01-05 → 01-07（2d） |
| 9 | **G2 `prepare_task` + 任务 API** | G4/G5/G6/G7/G10 的统一任务入口；含幂等/取消/首个 `create_hold` 接线 | G1✓、A6（状态入口可并行） | Backend A | 01-05 → 01-08（2.5d） |
| 10 | **G3 状态机全表 + 版本写入/stale** | G4/G5/R2 依赖；A6 已建 `transition_shot` | A6 | Backend A | 01-07 → 01-09（2.5d） |
| 11 | **FE1 脚手架/API client** | 前端前置；openapi 类型生成与错误 envelope 先固化 | F12✓/docs/api | Frontend | 12-28 → 12-30（2d） |
| 12 | **FE2 认证页 + Cookie/CSRF 后端改造** | 所有页面入口；后端 auth 改动必须尽早以暴露兼容问题 | FE1/F7✓/F8✓ | Frontend + Backend B | 12-30 → 01-04（2.5d） |
| 13 | **FE3 SSE 客户端** | FE4–FE8 进度刷新统一入口；按 G8 契约先行 mock | FE1（G8 契约） | Frontend | 01-04 → 01-06（1.5d） |
| 14 | **D1 测试文件拆分 + D5 配置样例** | 后续 30+ 任务会加测试；先把 6 个 >500 行文件拆掉；`.env.example`（权限允许后）补键并接入 Px2 校验 | F8/F9/M2/M3/F10✓、Px2 草案 | QA + DevOps | 12-29 → 12-31（1.5d + 0.5d） |
| 15 | **G10 Preflight 检查接入（前置准备）** | A5/A6/G1/G2 依赖；先与 A6/G2 协同注册 check/estimate 钩子；Iter 2 完成 | A5/A6/G1✓/G2 | Backend A | 01-06 → 01-08（起） |
| 16 | **L1 契约夹具与 provider smoke 脚本** | 可与 Iter 1 并行；为 Iter 2/5 的真实 adapter 定回放基线 | v1.2 adapters✓ | QA + Backend A | 01-06 → 01-08（2.5d 起） |
| 17 | **O4 备份脚本/Runbook 初稿** | 运维独立、春节缓冲期主力；先写脚本骨架+runbook，T5 演练依赖 | F2✓/G9（可先含 PG 部分） | DevOps | 01-07 → 01-09（起） |
| 18 | **Px1/Px2 文档自动化预研** | 小改动换长期契约保障；本轮计划更新后立即接上版本/环境变量/端点一致性检查 | F12✓/FE1、D5 | Docs + FE | 01-06 → 01-08（起） |
| 19 | **FE11 导出/字幕编辑器先行** | v1.3.0 API 已稳定，可与 Iter 2–3 并行；复用 FE1/FE3 与上传 composable | FE1、FE3（契约）、v1.3.0 export/overlay✓ | Frontend | 01-11 起（3d，Iter 2–3） |
| 20 | **Iter 1 启动包**：冻结本计划、创建 `feat/v1.4` 集成分支、建 SDD 台账（`progress-v1.4.md`）、每任务 brief/worktree、确认 Iter 1 任务认领 | 无启动包则并行工作会互相踩文件 | 无 | TL | 12-28 上午 |
| 21 | **Px7 前端交付与 CI/CD 基座（先行）** | 前端 0 代码且无 CI/部署/staging；与 FE1 同步搭静态托管、CORS/CSP、前端 CI job、staging 与迁移门禁 | FE1、T1 | Frontend + DevOps | 12-29 → 01-08（3d，Iter 1） |
| 22 | **L6 真实内容审核适配器与策略版本** | 当前仅 `moderation_mock`，合规硬要求；先做契约 fixture 与真实 provider 评估/凭据 | P5✓/A2✓/M4✓、L1 契约 | Backend A + Security | 01-08 起（3d，Iter 2） |
| 23 | **A9 大文件分片/断点续传** | 8K/长源视频受 200MB/nginx 512m 上限；与导出链路联调 | A1✓/A3 | Backend A + DevOps | 01-08 起（2.5d，Iter 2） |
| 24 | **Px9 UX 设计系统/可访问性与试点 UAT（先行）** | 前端 0 代码且缺设计系统/设计稿/a11y 规范；与 FE1/Px7 同步定 tokens、核心页面线框与 UAT 手册 | FE1 | Frontend + QA + PM | 12-29 → 01-08（2.5d，Iter 1） |
| 25 | **S10 AI 生成内容合规与备案（前置准备）** | C2PA/国内标识要求、备案/安全评估材料、供应商数据条款需法务提前评审，不能等试点前 | L6、R6b、O8 | Security + Docs + TL | 01-15 起（3d，Iter 5 前准备） |
| 26 | **T8 多租户公平调度与资源隔离（设计）** | 大租户 8K/并发渲染将挤占全局 worker；先做配额/加权/背压设计评审 | G2、T1、O3 | Backend A + DevOps | 02-22 起（2.5d，Iter 5） |
| 27 | **T7 媒体播放与分发（设计预研）** | 当前仅 MP4 下载；HLS/CDN/签名播放需提前确定边缘与存储方案 | A3、R6b、A7 | Backend A + DevOps | 03-08 起（3.5d，Iter 6） |
| 28 | **Px10 法务合规文档与数据保护治理（前置准备）** | 隐私/DPA/RoPA/DSR/泄露响应/许可登记需与 S10 同步法务评审，不能临时补 | S10、O8、O9 | Legal + Docs + TL | 01-15 起（3d，Iter 5） |
| 29 | **O14 试点运营包（前置准备）** | 试点客户/UAT/支持值班/状态页/公告/验收标准需在 Iter 4 前启动 | O7、Px9、O13、R7 | Ops + PM + QA | 02-01 起（2d，Iter 6 签收） |
| 30 | **R14 通知渠道扩展选型（前移）** | 试点前至少 1–2 家 IM/短信渠道；先选定企业微信/钉钉/飞书/Slack 并申请凭据 | R7、S9 | Backend B + DevOps | 03-01 起（1.5d，Iter 6） |
| 31 | **X1 SPIKE-0：Walking Skeleton 与技术验证（Iter 0，立即）** | 先验证未证明的架构假设/8K 成本/供应商契约，避免 238.5 人日基于未验证估算 | 当前代码基线 | TL + Backend A/B + DevOps + QA | 12-28 → 01-02（5d，Iter 0） |
| 32 | **X2 GOV-0：Iter 0 启动包与交付治理（Iter 0，立即）** | 冻结 v1.6 承诺（目标 ≤210 人日）、backlog 23 项未立项、确认 FTE/预算/owner/外部依赖 RAID/KPI/试点客户 | 无 | TL/PM | 12-28 → 12-31（2.5d，Iter 0） |
| 33 | **X3 客户验证与成本/定价模型（Iter 0，立即）** | 访谈 3–5 家 MCN/短剧团队，测 8K/生成/存储/CDN 单分钟成本与定价毛利，确认试点意向 | 无（与 X1 并行） | Ops + Sales + PM | 12-28 → 01-02（2.0d，Iter 0） |

**Iter 0 验收（2027-01-02）需检查**：X1 Walking Skeleton 报告（8K/SSE/RLS/Celery 实测基线、供应商契约调研）、X2 治理包（v1.6 承诺范围 ≤210 人日、backlog 23 项未立项、FTE/预算/owner/RAID/KPI/试点客户）与 X3 客户访谈/成本定价/试点意向全部完成并签认；若 X1 显示主线超容量，立即按 X2 规则砍范围后再启动 Iter 1。

**Iter 1 验收会（2027-01-08）需检查**：A3–A8、G2、G3、FE1–FE3、T1、Px7、Px9、D1、D5 全部有报告并合入 `feat/v1.4`；§1.5 Iter 1 Exit Criteria 逐项勾选；风险登记 #4/#6 有结论；Iter 2 任务（G4–G8、G10、G11、L2、L3、L6、A9、FE4–FE6、FE11）已认领。

---

## 附录 A：本次核验的基线事实（只读）

- 仓库：代码基线 tag `v1.3.1`（`5b62f08`）+ v1.3.2/v1.3.3/v1.3.4/v1.3.5 安装链路、安全 / 就绪、账号恢复 / SMTP 与文档更新 + v1.3.6 大数据分析链路规划（文档发布）+ v1.3.7 安全 / 计费 / 可靠性 / 运维加固；规划文档基线 `main` / tag `v1.3.6`（125 项计划）；工作树仅 `.gitignore` 修改及未跟踪工具文件（`.agents/`、`.claude-flow/`、`.claude/`、`.mcp.json`、`.swarm/`、`AGENTS.md`、`CLAUDE.md`、`backend/.claude-flow/`、`ruvector.db`）。
- 代码：`docs/openapi.json` 91 paths / 120 operations（`info.version=1.3.7`）；`backend/app` 139 个 `.py`（约 21.4k 行含空行）；`backend/tests` 827 tests collected；`backend/alembic/versions` 6 个迁移（0001–0006）；`deploy/compose/docker-compose.yml` 14 服务；`frontend/` 不存在；`site/` 随主分支发布。
- v1.3.0 增量：`render/export_service.py`、`render/ffmpeg_pipeline.py`、`render/overlay_service.py`、`render/presets.py`、`workers/tasks/render.py`、`workers/tasks/captions.py`、`providers/adapters/asr.py`、迁移 `0005_video_export_captions`；v1.3.1：`core/switches.py`、`modules/v1/system/*`、11 处守卫、迁移 `0006_feature_switches`、`tests/unit/test_switches.py` + `tests/integration/test_feature_switches_*.py`。
- 未直接核验/受限项：`.env.example` 因权限设置无法读取/修改，其缺键结论沿用历史报告与部署文档；真实供应商外呼、oss 实机、ClamAV 镜像实机未验证。

## 附录 B：原 67 项任务 → 本计划映射

- 已完成（不改）：F1–F12、M1–M6、P1–P7、A1–A2、G1、R5a、S5（仅 `/me` 归 FE10b）。
- 未完成一对一：A3–A8、G2–G4、G6–G10、R1–R4、R7、O2–O7、FE1–FE9。
- 拆分：G5 → G5a/G5b/G5c；R6 → R6a/R6b；O1 → O1a/O1b；O5 → O5a/O5b；FE10 → FE10a/FE10b/FE10c；R5 剩余 → R5b。
- 第一轮新增：G11、R8、R9、O8、FE11、L5、D5、B1、B2（以及上一版的 S1–S8、L1–L4、T1–T5、Px1–Px6、D1–D4 继续保留）。
- 第二轮新增：A9、L6、Px7、G12、O9、O10、O11、T6、B3、S9、Px8（合计 92 项）。
- 第三轮新增：S10、T7、T8、Px9、O13、R10、R11、R12、R13、R14、A10、B4、D6、L7（合计 106 项；其中 S10/T7/T8/Px9 进入 v1.6 主线，其余 10 项为 Phase 2/3 backlog）。
- 第四轮新增：S11、D7、D8、D9、Px10、L8、A11、O14，并将 R14 由 P2 前移为 P1（合计 114 项；主线 99 项/≈229 人日，backlog 15 项/≈38.5 人日）。
- 第五轮新增：X1、X2（P0，Iter 0）与 Px11、A12、R15、Px12、O15、Px13、B5、T9（P2，backlog）（合计 124 项；主线 101 项/≈236.5 人日，backlog 23 项/≈56.5 人日）。
- 第六轮新增：X3 客户验证与成本/定价模型（P0，Iter 0），无新增功能任务；候选池冻结（合计 125 项；主线 102 项/≈238.5 人日，backlog 23 项/≈56.5 人日）。
