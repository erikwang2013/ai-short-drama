# ADR-0002 媒体访问链路与大对象存储

- 状态：已接受（2026-12-25）
- 关联：`docs/api.md`、`docs/schema.sql`、`docs/architecture-review.md` A3

## 决策

- 对外媒体访问统一走**媒体网关**：`GET /media/{key}?t=...`，由 API 签发短时签名 token（或 nginx `secure_link` / `auth_request` + 内部代理到 MinIO）；支持 Range（视频拖动）、下载审计。
- 上传也经网关对外域名（presigned POST policy 用对外域名签发）；**MinIO 只在内网**，不暴露公网端口。
- **大对象不进 PG**：`generation_task.output` 只存摘要 + `storage_key`；provider 原始报文写 `provider_raw_key`（MinIO），审核大报文写 `moderation_record.raw_key`；DB 只留判定结果与耗材字段。

## 为什么

- 私有化/内网部署时浏览器访问不到 MinIO 预签名地址；MinIO 暴露公网扩大攻击面。
- provider 原始响应可达几十 KB~MB，存 JSONB 膨胀数据库与备份。

## 后果

- `api.md` 所有媒体 URL 格式统一为 `/media/...`；`render-jobs/{id}/download` 302 到网关签名 URL。
- compose 网络分段（edge / app / data），MinIO 只加入 data 网络；nginx 配置媒体路由。

## 存储后端兼容

- 对象存储统一走 S3 兼容协议（boto3 SigV4，path-style）：默认 MinIO，也可指向自研分布式对象存储 [erikwang2013/oss](https://github.com/erikwang2013/oss)（`S3_ENDPOINT` 切换，无需改业务代码）。
- 浏览器直传签名支持两种模式：`S3_PRESIGN_MODE=post`（presigned POST policy，MinIO 默认）或 `put`（presigned PUT，后端未实现 POST policy 时使用）；两种都约束 key 前缀、大小与 Content-Type。
- 所需最小 S3 API：PutObject / HeadObject / GetObject(Range) / DeleteObject(s) / ListObjectsV2 / presigned POST 或 PUT。
