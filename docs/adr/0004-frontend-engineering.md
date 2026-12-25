# ADR-0004 前端工程

- 状态：已接受（2026-12-25）
- 关联：`docs/architecture-review.md` §3

## 决策

- 保持 Vue3 + TypeScript + Vite + Vue Router + Pinia。
- **服务器状态用 TanStack Query（@tanstack/vue-query）**；Pinia 只存会话、UI 偏好、草稿等客户端状态。
- 组件库定为 **Naive UI**（B 端表格型优先），不混用。
- 用 **OpenAPI 生成 TS client**（orval / openapi-typescript）替代手写 API 类型，CI 校验生成物与后端一致。
- vue-i18n 从第一天接入（默认 zh-CN）；时间统一 UTC 存储、本地展示。
- 分镜表虚拟滚动；SSE 客户端封装：ticket 获取、重连重新取 ticket、事件 id 去重、丢失时 REST 拉最新状态。
- 乐观锁：编辑带 `If-Match: <rev>`，收到 409 `STALE_WRITE` 提示刷新/合并。

## 为什么

- 手写 API 类型会随 API 演进漂移；服务器缓存/重试/失效逻辑自己写成本高且易错。
- 多人协作编辑冲突需要前端明确处理。
