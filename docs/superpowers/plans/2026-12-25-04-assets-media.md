# 04 Assets / Uploads / Media Implementation Plan（W3）

> Executor: superpowers:executing-plans / subagent-driven-development。总纲见 `2026-12-25-ai-short-drama-mvp.md`。
> Spec: `docs/api.md` §6、`docs/schema.sql`（upload/asset/asset_version/asset_consent）、`docs/plan.md` §4（9/15/24/40/60/70）、`docs/celery-tasks.md` 任务 3 / 9b、`docs/adr/0002`。

### Task A1: 上传预签名、完成确认与存储配额

**Files:**
- Create: `backend/app/core/storage.py`（S3 兼容：MinIO 或 erikwang2013/oss，`S3_PRESIGN_MODE=post|put`）, `backend/app/modules/asset/{__init__.py,_service.py,schemas.py,router.py}`, `backend/tests/integration/test_uploads.py`
- Modify: `backend/app/core/config.py`（`S3_PUBLIC_ORIGIN`, `S3_BUCKET`, `MAX_UPLOAD_MB_DEFAULT=200`）、`backend/app/main.py`

**Interfaces:**
- Consumes: F6（Upload/QuotaUsage 模型）、F9（`resolve_entitlements`）、F10（errors）、F11（audit）
- Produces:
  - `core/storage.py`：`class Storage`（boto3 client，`endpoint_url=S3_ENDPOINT`，内部用）；`put(key, data, content_type) -> None`、`get(key) -> bytes`、`head(key) -> dict | None`、`delete(keys) -> None`、`presign_post(key, content_type, max_size) -> dict`（用 `S3_PUBLIC_ORIGIN` 的独立 client，path-style，Conditions: `content-length-range 0..max_size`、`Content-Type`、`key` 固定）；`get_storage()`
  - `STORAGE_PERIOD = date(1970, 1, 1)`；`storage_used_bytes(session, tenant_id) -> int`（`quota_usage(metric='storage_bytes')`）；`add_storage_usage(session, tenant_id, delta_bytes: int)`
  - 端点：`POST /api/v1/uploads/presign`：body `{filename, content_type, size, purpose: Literal["asset_ref","license_doc","cover","other"]}`；校验 purpose→content-type 白名单（asset_ref: image/png|jpeg|webp；license_doc: application/pdf|image/png|jpeg；cover: image/png|jpeg|webp）、`size <= min(limits.max_upload_mb, MAX_UPLOAD_MB_DEFAULT)*1024*1024`、`storage_used + size <= limits.storage_gb*1024^3`（超限 409 `QUOTA_EXCEEDED`）；服务端生成 key `tenants/{tenant_id}/{uuid4()}.{ext}`；插入 `upload(status='pending', storage_key, filename, content_type, size_bytes=size, purpose)`；返回 `{upload_id, upload_url, fields, storage_key, expires_at}`
  - `POST /api/v1/uploads/{id}/complete`：校验 row 属于租户且 `status='pending'`；`head(storage_key)` 存在且大小 ≤ 声明 → 更新 `size_bytes` 实际值、`status='scanning'`、`add_storage_usage(+size)`、入队 `upload.scan[str(upload_id)]`；返回 `{status:"scanning"}`；不存在 422 `UPLOAD_NOT_FOUND`
  - `GET /api/v1/uploads/{id}` → `{id, status, reject_reason, storage_key, purpose}`

- [ ] **Step 1: 写失败测试** `test_uploads.py`：presign 返回 fields 含 `content-length-range` 与 `Content-Type`、key 以 `tenants/{tid}/` 开头；非法 content_type（`image/svg+xml`、`text/html`）→ 422；超 `max_upload_mb` → 422；存储配额超 `storage_gb` → 409 `QUOTA_EXCEEDED`；complete 前 MinIO 无对象 → 422，写入对象后 complete → `scanning` + 入队（eager/spy）+ storage_bytes 增加；重复 complete 幂等；跨租户 upload id → 404。
- [ ] **Step 2: 跑失败**：`cd backend && uv run pytest tests/integration/test_uploads.py -v` → FAIL。
- [ ] **Step 3: 实现**（`s3` 用 `S3_ENDPOINT=http://minio:9000`，测试环境 `http://127.0.0.1:9000`；bucket 由 compose init 容器创建）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_uploads.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: upload presign complete with quota enforcement"`

### Task A2: `upload.scan`（magic bytes / ClamAV / 去 EXIF / 图片审核）

**Files:**
- Create: `backend/app/workers/tasks/upload_scan.py`, `backend/app/modules/moderation/media_guard.py`, `backend/tests/integration/test_upload_scan.py`, `backend/tests/unit/test_file_validation.py`
- Modify: `deploy/compose/docker-compose.yml`（新增 `clamav` 服务）、`backend/app/core/config.py`（`CLAMAV_HOST`, `CLAMAV_PORT`, `CLAMAV_ENABLED=true`）、`backend/app/modules/moderation/service.py`（`guard_media` 复用）、`backend/app/workers/celery_app.py`（`upload.scan` → `moderation` 队列）

**Interfaces:**
- Consumes: A1（Upload/Storage）、P5（`moderation_record`、`MODERATION_POLICY_VERSION`）、M4（`resolve_candidates(kind='moderation', ...)` 可选）
- Produces:
  - `moderation/media_guard.py`：`guard_media(session, *, tenant_id, project_id, target_type, target_id, data: bytes, content_type: str, direction) -> ModerationRecord`（若有 `moderation` 路由 → adapter.moderate；否则按 content_type 默认通过；写 `moderation_record`，`raw_key` 存 MinIO 原始结果）
  - `workers/tasks/upload_scan.py`：`scan_upload(session, upload_id) -> Upload`（服务函数，供 task 调用）：
    1. `status in ('scanning','pending')` 才处理（否则返回，幂等）
    2. 下载对象；按 `purpose` 校验 magic bytes（python-magic 检测类型 ∈ 白名单且与 `content_type` 兼容），拒 SVG/HTML/压缩包（`zip`/`gzip`）→ rejected
    3. ClamAV（`clamd` TCP；`CLAMAV_ENABLED=false` 时跳过并 warn）→ 感染 rejected `virus`
    4. 图片：Pillow `verify()`，像素上限 40MP（防解压炸弹），重编码为原格式（JPEG 质量 90 / PNG）**去除 EXIF**，覆盖写回 storage_key；`content_type` 以实际为准
    5. `guard_media(direction='input')` → blocked → rejected `moderation`
    6. 通过 → `status='ready'`；否则 `status='rejected'` + `reject_reason`；写 audit
  - Celery task `upload.scan`：`with_tenant`（upload.tenant_id）→ `scan_upload`
- [ ] **Step 1: 写失败测试**：`test_file_validation.py`：伪装扩展名（PNG 内容声明 jpeg 可校正/伪装 txt 拒）、SVG/HTML/zip 拒、超大像素 PNG（用 Pillow 构造 metadata 或小图改 header）拒、EXIF 被剥离；`test_upload_scan.py`：正常 PNG → ready 且对象大小/EXIF 变化；`BLOCK` 内容（MockModeration 通过 route 注入或本地词表）→ rejected `moderation`；ClamAV 感染（fake scanner）→ rejected `virus`；重复执行幂等。
- [ ] **Step 2: 跑失败**：两条 pytest FAIL。
- [ ] **Step 3: 实现**（扫描器抽象 `VirusScanner` Protocol，`ClamAVScanner` + 测试 `FakeScanner`；Pillow 固定版本）。
- [ ] **Step 4: 跑通过**：两条命令 PASS。
- [ ] **Step 5: 提交**：`git add backend deploy && git commit -m "feat: upload scan pipeline with clamav, exif strip and media moderation"`

### Task A3: 媒体网关落地（`core/media.py` + nginx 配置定稿）

**Files:**
- Create: `backend/app/core/media.py`, `backend/tests/unit/test_media.py`, `backend/tests/integration/test_media_gateway.py`
- Modify: `deploy/nginx/nginx.conf`（`/media/` 与 `/{bucket}/` 上传代理按 F4 PoC 定稿；bucket 名取 `S3_BUCKET`）

**Interfaces:**
- Consumes: F4（PoC 的签名公式）、F1（`Settings.MEDIA_SIGN_SECRET`）
- Produces:
  - `media_token(storage_key, exp: int, method: str = "GET") -> str` = `base64url_nopad(md5(f"{exp}/media/{storage_key} {secret}".encode(), binary=true))`（与 nginx `secure_link_md5 "$secure_link_expires$uri <secret>"` 一致；`uri=/media/{key}`）
  - `sign_media_url(storage_key, ttl_s=600) -> str` → `/media/{storage_key}?e={exp}&s={sig}`（`ttl_s` 上限 600，超出抛 ValueError）
  - `verify_media_token(storage_key, exp: int, method: str, token: str) -> bool`（常量时间比较，过期 false）
  - nginx：`location = /media/…` 校验失败 403；`location /{bucket}/` 代理 presigned POST 到 MinIO（保留 Host=对外域名，MinIO 校验签名）；响应头 `X-Content-Type-Options: nosniff`、`Cache-Control: private`

- [ ] **Step 1: 写失败测试**：`test_media.py`：签名与 F4 Python 公式一致；篡改 key/exp/method → verify false；`ttl > 600` ValueError；`sign_media_url` 输出 `/media/…` 路径。`test_media_gateway.py`（复用 F4 环境）：MinIO 写入对象 → `sign_media_url` 返回 URL 经 nginx 8080 GET 200/206；篡改 key/method 403；过期 403；用 presign fields 经 nginx POST 到 `{origin}/{bucket}/{key}` 上传成功（MinIO 侧 head 可见）。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/unit/test_media.py tests/integration/test_media_gateway.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：两条 PASS。
- [ ] **Step 5: 提交**：`git add backend deploy && git commit -m "feat: media url signing and nginx media gateway"`

### Task A4: Asset 与 AssetVersion CRUD（版本号行锁、激活影响面、删除保护）

**Files:**
- Create: `backend/app/modules/asset/_asset_service.py`, `backend/tests/integration/test_assets.py`
- Modify: `backend/app/modules/asset/router.py`

**Interfaces:**
- Consumes: A1（upload ready 校验）、F11、P3（shots 引用查询由 A8 提供）
- Produces:
  - 端点：`GET/POST /api/v1/assets`（`asset_type, name, description, attributes, tags`）、`GET/PATCH/DELETE /assets/{id}`、`POST /assets/{id}/restore`、`GET /assets/{id}/versions`、`POST /assets/{id}/versions {description, attributes, ref_images:[{storage_key, role}]}`、`POST /assets/{id}/versions/{vid}/activate`
  - `ref_images` 校验：`storage_key` 必须属于同租户且对应 `upload.status='ready'`，否则 422 `REF_IMAGE_NOT_READY`；`role ∈ {turnaround,front,side,face,layout,key}` 可空
  - 版本号：`create_version` 对 `asset` 行 `SELECT … FOR UPDATE` 后 `version_no = max+1`；首个版本自动设为 `current_version_id`
  - `activate_version`：更新 `current_version_id`，返回 `{affected_shots: [shot_id...]}`（查引用该 asset 的未删镜头：`character_ids @> ARRAY[id]` 等）
  - DELETE：若被任何未删 shot 引用 → 409 `ASSET_IN_USE`；否则软删
  - `asset_service.get_applicable_asset(session, tenant_id, asset_id, asset_type)`

- [ ] **Step 1: 写失败测试** `test_assets.py`：创建/更新/软删/恢复；5 种 asset_type 校验；ref_image 引用未 ready upload → 422、他租户 upload key → 422；两个并发事务创建版本号不重复（顺序模拟）；首版自动 current；activate 返回 `affected_shots` 正确；被引用资产删除 409 `ASSET_IN_USE`，解除引用后可删；跨租户 404。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_assets.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_assets.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: assets and versions with activation impact and delete protection"`

### Task A5: 授权记录与生成前授权校验

**Files:**
- Create: `backend/app/modules/asset/consent_service.py`, `backend/tests/integration/test_asset_consents.py`
- Modify: `backend/app/modules/asset/router.py`

**Interfaces:**
- Consumes: A4、A1
- Produces:
  - 端点：`GET/POST /api/v1/assets/{id}/consents`、`PATCH /assets/{id}/consents/{cid}`
  - `consent_type ∈ {likeness, voice, copyright}`；`expires_at` 为日期，可空；`document_storage_key` 可选，若给必须 `upload.status='ready'` 且 `purpose='license_doc'`
  - `has_valid_consent(session, tenant_id, asset_id, consent_type) -> bool`（`status='valid'` 且 `expires_at is null or expires_at >= today`）
  - `require_valid_consent(session, tenant_id, asset_id, consent_type) -> AssetConsent`（否则 `AppError("CONSENT_REQUIRED", 422)`）
  - `require_asset_consents_for_shot(session, tenant_id, shot) -> None`：对 `character_ids` 中 `attributes.get("real_person") is True` 的资产要求 `likeness`；`costume_ids` 中 `attributes.get("licensed") is True` 要求 `copyright`

- [ ] **Step 1: 写失败测试** `test_asset_consents.py`：新增/列表/更新状态；过期 consent 不通过 `has_valid_consent`；`require_valid_consent` 无记录/过期 → 422 `CONSENT_REQUIRED`；`document_storage_key` 指向 pending upload → 422；`require_asset_consents_for_shot`：real_person 缺证 → 422、有证通过；非 real_person 无需证；跨租户 404。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_asset_consents.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_asset_consents.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: asset consents and pre-generation consent checks"`

### Task A6: 镜头资产绑定（`bind-assets`）与状态流转

**Files:**
- Create: `backend/app/modules/storyboard/bind_service.py`, `backend/tests/integration/test_bind_assets.py`
- Modify: `backend/app/modules/storyboard/router.py`、`backend/app/modules/generation/state_machine.py`（若 G3 已存在则复用；否则本任务建 CAS helper，G3 扩展）

**Interfaces:**
- Consumes: A4、A5、P3（shot rev/locked）、P7（preflight 注册）
- Produces:
  - `transition_shot(session, shot_id, expect: set[str], to: str, **fields) -> bool`（本任务先建此函数于 `state_machine.py`；G3 加入全状态表与 stale helper）
  - 端点 `POST /api/v1/shots/{id}/bind-assets`：body `{character_ids: [UUID], scene_asset_id: UUID, prop_ids: [UUID], costume_ids: [UUID], ref_image_ids: [UUID]}`；规则：`scene_asset_id` 必须存在且 `asset_type='scene'`；`character_ids` 非空且全部为 `character`；`prop_ids` 全为 `prop`；`costume_ids` 全为 `costume`；`ref_image_ids` 必须为该镜头绑定资产某版本的 id（且 `asset_version.asset_id` 在绑定资产集合内）；全部同租户（否则 422 `INVALID_ASSET_BINDING`）；`require_asset_consents_for_shot`（构造临时绑定后校验）；`locked` → 409 `SHOT_LOCKED`；当前 status 必须在 `draft|storyboard_ready|assets_bound`（否则 409 `STATE_CONFLICT`）；写入字段 + `rev+1` + `transition_shot(... to='assets_bound')`；返回 shot
  - 注册 preflight generate check：镜头未绑定（`status in draft/storyboard_ready` 或 `scene_asset_id is None` / `character_ids` 空）→ blocker `SHOT_NOT_BOUND`

- [ ] **Step 1: 写失败测试** `test_bind_assets.py`：合法绑定 → `status=assets_bound`、rev+1、字段写入；缺 `scene_asset_id` / 空 `character_ids` → 422；类型不匹配（character 传 prop）→ 422；跨租户 asset → 422；real_person 角色无 likeness → 422 `CONSENT_REQUIRED`；已 approved 状态绑定 → 409 `STATE_CONFLICT`；locked → 409 `SHOT_LOCKED`；`ref_image_ids` 不属于绑定资产 → 422；preflight 对未绑定镜头返回 `SHOT_NOT_BOUND`。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_bind_assets.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_bind_assets.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: bind assets to shot with validation and status transition"`

### Task A7: `media.derive`（缩略图 / poster / H.264-AAC 预览 / 隐式 AI 元数据）

**Files:**
- Create: `backend/app/core/ffmpeg.py`, `backend/app/modules/assets_media_derive.py`（放 `backend/app/modules/asset/derive_service.py`）、`backend/app/workers/tasks/media.py`, `backend/tests/integration/test_media_derive.py`, `backend/tests/fixtures/mock.png`, `backend/tests/fixtures/mock.mp4`
- Modify: `backend/app/workers/celery_app.py`（`media.derive` → `media` 队列）

**Interfaces:**
- Consumes: A1（Storage）、F6（AssetVersion/ShotVersion 模型）
- Produces:
  - `core/ffmpeg.py`：`run_ffmpeg(args: list[str], *, timeout_s: int) -> None`（subprocess 参数列表、绝不拼 shell、`-protocol_whitelist file,pipe`、固定 ffmpeg 路径 env `FFMPEG_BIN`、失败抛 `FFmpegError`）；`has_ffmpeg() -> bool`
  - `derive_service.derive_asset_version_derivatives(session, asset_version_id)`：对每个 image ref image 生成 `thumb`（最长边 512，webp）+ `normalized`（最长边 2048，png/jpg）写入 `asset_version.derivatives`（key `tenants/{tid}/derivatives/{asset_version_id}/{role}_thumb.webp`）
  - `derive_service.derive_shot_outputs(session, shot_version_id)`：为 `outputs.keyframe` 生成 `thumb`；为 `outputs.video` 生成 `poster`（第 1 秒帧 jpg）与 `preview`（H.264/AAC 720p max, `-movflags +faststart` mp4）；写回 `shot_version.outputs.{thumb,poster,preview}`；**隐式 AI 元数据**：对图片写 XMP/EXIF（`Software="ai-short-drama"`, `Comment=task:{task_id} attempt:{attempt_id} content:{shot_version_id}`），对 mp4 写 `-metadata comment=...`
  - Celery task `media.derive(entity_type: Literal["asset_version","shot_version"], entity_id: str)`：`with_tenant`（从实体行取 tenant_id）→ 调对应 derive；异常只记日志不重试超过 2 次，不反向影响主状态
- [ ] **Step 1: 写失败测试** `test_media_derive.py`（标记 `@pytest.mark.ffmpeg`，无 ffmpeg 时 skip；CI 镜像安装 ffmpeg）：用 `mock.png` 创建资产版本 → `derivatives.thumb/normalized` 存在且可被 Pillow 打开、EXIF 含内容编号；用 `mock.mp4` 创建 shot_version outputs.video → `poster/preview` 存在、preview `ffprobe` 编码 h264/aac、mp4 metadata 含 `content:`；`run_ffmpeg` 拒绝 shell 注入参数（传含 `; rm` 的路径不执行 shell——仅作为参数传递）。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_media_derive.py -v` → FAIL（缺 fixture/实现）。
- [ ] **Step 3: 实现**（fixture：用 Pillow/ffmpeg 生成或提交小样本二进制；derive 服务不 commit 由调用方提交）。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_media_derive.py -v` PASS。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: media derive for thumbnails, previews and implicit ai metadata"`

### Task A8: 资产搜索、引用统计与 `references`

**Files:**
- Create: `backend/app/modules/asset/query_service.py`, `backend/tests/integration/test_asset_search.py`
- Modify: `backend/app/modules/asset/router.py`

**Interfaces:**
- Consumes: A4、P3（Shot 字段）
- Produces:
  - `GET /api/v1/assets?type=&project_id=&tag=&q=&limit=&cursor=`：返回 `{items:[{…, usage_count}], next_cursor}`；`q` 对 name/description ILIKE；`tag` 用 `tags @> ARRAY[tag]`；含项目内 + 租户共享（`project_id IS NULL`），按 `(created_at, id)` 倒序 cursor
  - `GET /api/v1/assets/{id}/references` → `{count, shots: [{id, scene_id, episode_id, order_no, status}]}`（未删镜头；匹配 `character_ids`/`prop_ids`/`costume_ids` 数组包含 或 `scene_asset_id = id`）
  - `usage_count(session, tenant_id, asset_id) -> int`（复用上面的引用查询）

- [ ] **Step 1: 写失败测试** `test_asset_search.py`：两个资产不同 tag/名称，按 tag/q/type 过滤正确；cursor 分页翻页无重复；引用被 2 个镜头使用的 asset → `usage_count=2` 且 references 返回两个 shot；软删镜头不计入。
- [ ] **Step 2: 跑失败**：`uv run pytest tests/integration/test_asset_search.py -v` → FAIL。
- [ ] **Step 3: 实现**。
- [ ] **Step 4: 跑通过**：`uv run pytest tests/integration/test_asset_search.py -v` PASS；`ruff`、`mypy` 通过。
- [ ] **Step 5: 提交**：`git add backend && git commit -m "feat: asset search, usage count and references"`
