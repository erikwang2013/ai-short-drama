# 三种模式配置表

实现方式：`tenant.type` 决定前端皮肤与默认配置；`plan.features` + `tenant.settings` 是可覆盖的开关；流程检查点来自配置，不写死在代码里。新增模式 = 新增一条 plan/preset 配置，不新增系统。

## 1. 能力矩阵

| 维度 | 快速创作 personal（P1） | 工作室生产 team（P0 / MVP） | 企业项目 enterprise（P2） |
|---|---|---|---|
| 目标用户 | C 端个人创作者 | MCN / 小工作室 | B 端制作团队 |
| 前端皮肤 | 向导：模板→一键生成→换镜头/角色/配音→导出 | 专业台：分镜表 / 资产库 / 批量任务 / 审片队列 / 成本看板 | 专业台 + 管理后台 |
| 暴露对象 | 镜头卡片、成片（隐藏状态机/版本） | 项目/剧集/场景/镜头/资产/任务/版本 | 同左 + 组织/审批/审计/API |
| 租户类型 | personal（1 用户） | team（多用户） | enterprise（多组织/大团队） |
| 角色 | owner | owner/admin/producer/editor/reviewer/viewer | + 组织管理员、审计员、SSO 映射角色 |
| 流程检查点 | 无（自动通过），仅成片确认 | 关键帧确认 + 成片确认（可关） | 剧本确认/分镜确认/关键帧/视频/成片 + 多级审批 |
| 内容审核门禁 | 强制（不可关） | 强制（不可关） | 强制 + 可配严格级别与人工复核 SLA |
| AI 生成标识 | 强制（显式水印 + 隐式元数据） | 强制 | 强制（可配水印样式/位置） |
| 通知 | 站内 | 站内 + 邮件 | 站内 + 邮件 + Webhook |
| 2FA | 可选（P1） | 可选（P1） | 强制可配（管理端必须） |
| 审批级数 | 1 | 1 | 可配置多级 |
| 自动推进 | 一键跑完整条（失败才停） | 手动或按阶段触发 | 手动/API 触发，每级审批后才推进 |
| 分镜编辑 | 隐藏（只换镜头） | 完整分镜表编辑 | 完整 + 审批锁定 |
| 资产库 | 模板 + 角色包（租户私有） | 团队共享 + 项目隔离 + 资产复用 | 组织资产隔离 + 跨项目共享 + 权限 |
| 版本 | 隐藏，自动保留最近 N 版 | 可见、对比、回滚 | 同左 + 审批留痕 |
| 批量任务 | 单任务、并发 1–2 | 批量重跑、并发按套餐 | 高并发 + 优先队列 |
| 成本治理 | credits 余额 + 单次预估 | 项目/剧集/镜头三级预算 + 成本看板 + 超预算阻断 | + 部门/组织预算、对账、结算 |
| 模型接入与路由 | 固定默认（便宜优先） | 按 kind×purpose 路由（平台配置） | 租户自定义路由 + BYOK + 私有模型 |
| 计费 | 订阅 + credits + 模板/角色包 | 席位 + credits + 并发任务包 + 资产容量 | 年费 + 私有化 + API 配额 + 定制 + SLA |
| API | 无 | 可选少量（Phase 2） | 开放 API + 配额 + Webhook |
| 审计 | 内部操作日志 | 操作日志（谁改/谁重跑/谁审批/花多少） | 审计导出 + 留存策略 + 合规核查 |
| 部署 | SaaS | SaaS | SaaS / 私有化（compose→helm） |
| SLA | 无 | 标准 | 合同 SLA |

## 2. 配置结构

最终配置 = `plan.features/limits` 打底，`tenant.settings` 按白名单覆盖（如 admin 可改 flow、ui）。

```json
{
  "tenant_type": "team",
  "flow": {
    "checkpoints": ["keyframe_review", "final_review"],
    "approval_levels": 1,
    "auto_advance": false,
    "auto_pass_on_review_timeout": false
  },
  "moderation": {
    "level": "standard",
    "manual_review": true,
    "review_sla_hours": 24
  },
  "features": {
    "quick_mode": false,
    "studio_mode": true,
    "storyboard_edit": true,
    "asset_library": true,
    "batch_rerun": true,
    "version_compare": true,
    "cost_dashboard": true,
    "review_flow": true,
    "byok": false,
    "custom_model_route": false,
    "export_audit": false,
    "api": false,
    "sso": false,
    "private_deploy": false
  },
  "limits": {
    "seats": 10,
    "concurrency": 4,
    "storage_gb": 200,
    "max_upload_mb": 200,
    "max_shots_per_episode": 80,
    "max_script_chars": 30000,
    "max_queued_tasks": 20,
    "daily_credit_cap": 3000,
    "api_rpm": 0
  },
  "ui": {
    "hide_state_machine": false,
    "hide_versions": false,
    "wizard": false
  }
}
```

### 三套预设

| 字段 | personal（快速创作） | team（工作室） | enterprise（企业） |
|---|---|---|---|
| flow.checkpoints | `["final_review"]` | `["keyframe_review","final_review"]` | `["script_confirm","storyboard_confirm","keyframe_review","video_review","final_review"]` |
| flow.approval_levels | 1（自动通过） | 1 | 可配置 2–3 |
| flow.auto_advance | true | false | false |
| batch_rerun | false | true | true |
| version_compare | false | true | true |
| cost_dashboard | false | true | true |
| api / sso / export_audit | false | false | true |
| byok / custom_model_route | false | false | true |
| limits.concurrency | 1–2 | 4 | 16+ |
| ui.wizard | true | false | false |
| ui.hide_state_machine | true | false | false |

落库与读取：

- `plan.features` / `plan.limits` 存各套餐默认值；`tenant.settings` 按白名单覆盖（含 flow、moderation、ui）。
- **合规与安全项（内容审核门禁、AI 生成标识、授权校验、安全基线）不在 features 里，任何模式不可关闭**；`moderation` 只调整严格级别、是否人工复核、复核 SLA。
- 所有模式共用同一套安全基线（Argon2id、refresh 轮换、限流、上传扫描、RLS、审计只追加）；`limits` 在入口执行（presign 存储配额、任务队列上限、剧本/镜头数、每日消费上限）；存储配额核算包含生成产物，过期版本按保留策略（保留最近 N 版 / 失败产物 TTL）清理。
- 模型供应商/模型/单价/路由由平台后台配置（`provider` / `provider_model` / `model_price` / `model_route`），客户端不能指定 provider/model；`byok` 允许租户自带密钥（`provider_credential`），`custom_model_route` 允许租户配置路由候选链覆盖全局。
- 流程层读取合并结果，决定：每个检查点是否停下等人工、是否允许 `auto_advance`、审批级数。
- 多级审批 Phase 3 加 `review_action` 表，按 `flow.approval_levels` 逐级流转；MVP 只用单级。

## 3. 同一内核的复用方式（不另起系统）

| 差异点 | 快速创作 | 工作室 | 企业 | 复用手段 |
|---|---|---|---|---|
| 创建项目 | 模板 / 一句话 | 建项目 + 导剧本 | 同左 + 组织模板 | 同一 API；向导只是编排层（`/quick/*`） |
| 分镜生成 | 自动 + 隐藏 | 生成后可编辑 | 同左 + 分镜确认审批 | 同一 `storyboard.generate_scene`；`flow.checkpoints` 决定停在哪 |
| 改镜头 | 换镜头/角色/配音 | 全字段编辑 | 全字段 + 审批锁定 | 同一 PATCH / bind / rerun；权限与 `ui` 配置控制可见性 |
| 审核 | 自动通过 | 关键帧/成片确认 | 多级审批 | review 表 + stage / flow 配置 |
| 内容审核 / AI 标识 / 授权 | 强制 | 强制 | 强制（可配严格级别/水印样式） | 同一门禁与 `moderation_record`/`asset_consent`，不可由租户关闭 |
| 导出 | 一键 | 审完导出 | 审完导出 + 审计 | 同一 render API |
| 计费 | credits | 席位 + credits | 年费 + API | plan / subscription / ledger 同一套 |

## 4. 权限（RBAC）最小集

| 角色 | 范围 | 典型权限 |
|---|---|---|
| owner | 租户 | 全部 + 计费 + 删租户 |
| admin | 租户 | 成员、设置、模型路由、套餐内配置 |
| producer | 租户/项目 | 建项目、审批、批量重跑、看成本 |
| editor | 项目 | 分镜编辑、资产绑定、发起生成 |
| reviewer | 项目 | 审片 approve / reject |
| viewer | 项目 | 只读 |

- 租户角色在 `tenant_member.role`，项目角色在 `project_member.role`；接口校验取「租户角色 ∪ 项目角色」。
- 企业额外能力（Phase 3）：SSO 属性映射角色、审批流配置（`tenant.settings.flow`）、审计导出（`audit_log` 查询）。

## 5. 计费 / 配额映射（简化版）

| 动作 | 扣费 | 校验点 |
|---|---|---|
| LLM 结构化 / 分镜 | 按 token 折算 credits | 调用前预算校验 |
| 关键帧 / 视频 / TTS | 按模型单价 credits | 入队前估算 + 成功入账 |
| 缓存命中（同 input_hash） | 0 | 不解锁预算 |
| 渲染导出 | 按分钟 / 次 | 入队前 |
| 超预算 | 阻断 409 BUDGET_EXCEEDED；`force=true` 需 producer 权限并写 audit | — |
