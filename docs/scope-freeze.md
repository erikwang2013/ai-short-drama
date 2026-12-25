# 范围冻结记录（第五轮评审结论）

> 日期：2026-12-25
> 结论：**不再新增 P0 功能或安全项。MVP 范围冻结，进入 W1 实现。**

## 1. 评审收敛情况

- PM 评审四轮（`pm-additions.md` / `r2` / `r3` / `r4`）：P0 全部已合入基线；P1/P2 在各文档 backlog。
- 架构评审两轮（`architecture-review.md` / `r2`）：A1–A5、B1–B6 已合入；ADR-0001–0005。
- 多模型接入：`model-gateway.md` 已合入（provider / provider_model / provider_credential / model_route / model_price）。
- 第五轮检查结论：**没有必须在上线前补的 P0**。继续加需求只会挤占 10 周排期、增加回归面；以下仅登记为 backlog，不占 MVP。

## 2. 第五轮仅登记 backlog 的项（不实现，不排期）

| 项 | 归属 | 说明 |
|---|---|---|
| 可观测性采集脱敏 | W9 顺手并入 | OTel/Sentry 关闭请求体/SQL 参数采集、`send_default_pii=false`、trace attributes 脱敏（防 prompt/PII 进 trace） |
| 审计与业务同事务 | Phase 2 实现约定 | 关键变更的 `audit_log` 与业务写同事务（审计失败则回滚）；外部副作用走通知表 |
| 资产生成质量反馈 | Phase 2 / 试点后 | 对镜头版本 👍/👎 + 原因标签，沉淀为 golden set 与选型依据 |
| 授权到期提醒 | Phase 2 | `asset_consent.expires_at` 到期前 30/7 天通知管理员并提示续期（过期阻断已有） |
| 跨集连续性 | Phase 2 | 角色服装/道具状态跨集延续（现有连续性规则限于场景内相邻镜头） |
| 套餐/订阅运营后台 | Phase 2 | 套餐 features/limits 在线编辑、订阅手工调整、用量阈值提醒（避免改套餐要改库） |
| 个人数据删除请求 | Phase 2 | 个人信息删除/查阅请求工作流（区别于租户注销） |

## 3. 变更控制（冻结后生效）

1. 冻结后只接受：**线上缺陷、P0 级安全漏洞、合规硬要求、种子试点阻塞项**。
2. 任何新增需求必须写明「替换掉哪个已排期项」并由项目负责人确认，否则进 Phase 2 backlog。
3. 排期以 `plan.md` §6 为准：9 周计划 + W10 buffer（共 10 周）；W6 末做需求冻结复核（只留 bug/安全/合规）。
4. 试点（W7 起）反馈按「是否阻塞 30 镜头单集跑通」分级，不阻塞的一律 backlog。

## 4. 下一步

1. W1：按 `docs/plan.md` §6 起脚手架、compose、DDL/RLS、auth 全闭环、CRUD、CI 安全门禁。
2. 把 `pm-additions*.md` 第 6 节与 `architecture-review*` 第 6 节的验收清单合并为一份可执行验收用例（W1 完成）。
3. 确认 `plan.md` §10 未决项（供应商与报价、合规口径、私有化环境、支付渠道、种子客户）。
