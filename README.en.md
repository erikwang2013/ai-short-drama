[简体中文](README.md) | English

# AI Short Drama Production System

![Project pet: Drama Sprite](assets/pet/pet-wave.svg)

**One production core + three workbench skins**: turn stories/scripts into structured shots, bind characters, scenes, props, costumes and other assets, then generate keyframes, videos, voice-over and subtitles through an async pipeline and compose/export the final cut — with human review, versioning, batch reruns, cost governance and multi-tenant collaboration.

[Erik (艾瑞可)](https://erik.xyz) · [Website / Docs](https://package.erik.xyz/ai-short-drama/) · [GitHub](https://github.com/erikwang2013/ai-short-drama) · [Docker Deployment](docs/deploy/docker.md) · [License Apache-2.0](LICENSE) · Commercial licensing: [erik@erik.xyz](mailto:erik@erik.xyz) · [Development branch dev](https://github.com/erikwang2013/ai-short-drama/tree/dev)

## Project Overview

This system is a **short-drama production state management system** that supports AI video generation:

- **The structured Shot is the aggregate root**: shot size, camera angle, camera movement, action, dialogue, emotion, duration, asset bindings and continuity anchors are all persisted and driven by a state machine.
- **Asset library guarantees consistency**: characters / scenes / props / costumes / styles share `erik_asset + erik_asset_version`; four layers of protection — reference-image injection, axis/blocking constraints, post-generation rule checks and human review.
- **State machine + task queue make everything rerunnable**: any shot and any stage can be rerun individually or in batch; every provider call is recorded in `erik_generation_attempt`, so failures are traceable.
- **Review & versions make output deliverable**: review queue, version snapshots and restore, staged FFmpeg composition/export, explicit + implicit AI labeling.
- **Multi-tenancy & billing serve three customer types**: one core configured into three modes and billing models via `erik_plan + erik_tenant.settings`.
- **Model gateway isolates providers**: `erik_provider → erik_provider_model → erik_model_route → erik_model_price`, fully DB-driven — multi-model onboarding, purpose-based routing, transient fallback, tenant BYOK.
- **AI video generation is the v1.4–v1.6 mainline**: image-to-video with the two-phase `video.submit → providers.poll_jobs → video.finalize` flow, generation endpoints / rerun / batch (G5a–G5c, G7), provider callback webhooks (G12) and a real video adapter (L3) are on the v1.4.0 "generable" and v1.6.0 "pilot-ready" milestones; only mock / default video adapters exist today, and real video generation is not delivered yet.
- **Security by default**: PostgreSQL RLS + object-level authorization, upload scanning, moderation gates, consent records, credit holds, immutable audit trail, SSRF/sandbox protections.

Current version **v1.3.7**: security, billing, reliability and operations hardening — closes the unsigned nginx `/upload/` media bypass (the `:8090` upload proxy accepts only POST/PUT and rejects anonymous reads); real LLM/ASR adapters settle from reported usage / cost (unit-aware `settled_amount`, falling back to the estimate), text and ASR tasks use `create_hold` / `settle_hold` / `release_hold`, direct charges enforce tenant status, daily caps, project/episode/shot budgets and alerts, exports reject frozen tenants, and insufficient credits roll back and fail the task; `/auth/register` gets a dedicated rate limit (20 attempts / 15 minutes / IP), allowlisted platform-admin emails always require the bootstrap token, and SMTP delivery failures return 502 `EMAIL_SEND_FAILED`; production config validation requires HTTPS origins, a strong admin token and secrets; script/storyboard enqueue failures compensate and return 503, concurrent script import marks the old task stale via `FOR NO KEY UPDATE` without overwriting the new script, abandoned uploads are cleaned up with object deletion / quota refund, captions cap source duration and audio size, render leases are 2400s with claim-token stale protection, Compose adds restart policies / log rotation / resource limits, CI runs on push / PR with static-site plus Compose / shell checks, and the static site fixes no-JS mobile navigation / focus order with a clear no-frontend-workbench disclosure. OpenAPI stays at 91 paths / 120 operations (`info.version` 1.3.7); no database migration and still 14 Compose services. Includes v1.3.6 analytics warehouse planning, v1.3.5 account recovery / SMTP / reproducible builds, v1.3.4 security & readiness hardening, v1.3.3 install-path fixes, v1.3.2 installer, v1.3.1 runtime business switches, v1.3.0 video export & captions / text overlays and v1.2.x billing / dual storage. The static site (synced to v1.3.7, under `site/`) and development docs ship with the main branch.

## Launch Film

[![Launch film poster: AI Short Drama Production System](docs/media/cinetic/out/poster.png)](docs/media/cinetic/out/cinetic-launch.mp4)

A 21.5 s launch film (1920×1080 · 30 fps · original synthesized score, code-rendered with Cinetic Studio): one shot `EP01 · SC03 · SH07` travels through script → storyboard → assets → generation → review → export. Editable source, timeline and rebuild instructions: [docs/media/cinetic/](docs/media/cinetic/).

## Core Capabilities

| Area | Capabilities |
|---|---|
| Script & Storyboard | Script import → LLM structuring (scenes/characters/actions/dialogue) → human confirmation → per-scene storyboard generation (add/delete, duplicate, reorder, lock, batch field edits, dialogue lines) |
| Asset Library | Character/scene/prop/costume/style assets and versions, reference images, tags, consent records (likeness/voice/copyright), reference protection, derived media (thumbnails/poster/preview) |
| Generation Pipeline | Keyframes, video (two-phase submit→poll→finalize), TTS (per dialogue line), SRT subtitles, continuity checks, review, staged FFmpeg render/export |
| Consistency | Asset ID binding → reference-image injection → axis/blocking/costume continuity rules → post-generation checks + human review; stale results never overwrite the current version |
| Model Gateway | Multi-provider/model configuration, kind × purpose priority routing, capability checks, params allow-list, transient fallback (≤ 2), circuit breaker, effective-dated pricing, tenant BYOK |
| Billing & Cost | Credits ledger, `erik_credit_hold` reserve/settle/release, three-level budgets (project/episode/shot), daily cap, 80%/100% alerts, cost-to-revenue margin |
| Video Export & Captions | 20 domestic/international platform presets, 1080p/2K/4K/5K/8K, 9:16/16:9/1:1/4:5/4:3/21:9/16:10, fps & frame-range adjustment, burned-in text overlays + AI label; ASR auto captions, draggable text positions and editing |
| Moderation & Compliance | Bidirectional input/output moderation gates + manual review queue, explicit + implicit AI labels, implicit metadata on standalone outputs, consent checks |
| Security Baseline | RLS + object-level authz, cross-tenant 404, Argon2id + JWT rotation/reuse detection, upload scanning / EXIF stripping / bomb protection, SSRF/DNS-rebinding protection, append-only audit, secret encryption & rotation |
| Ops & Kill Switches | 8 platform-level business kill switches (registration / tenant creation / member invites / file uploads / LLM generation / ASR captions / video export / billing holds) with runtime admin toggle, audit and tenant status API |
| Collaboration | Review queue, timestamped comments, notification center (in-app + email), trash/restore, audit log, admin console |
| Three Modes | Quick creation (personal) / Studio production (team) / Enterprise projects (enterprise) share one core with configurable checkpoints and permissions |

### Three Working Modes

| Mode | Users | Core needs | Form |
|---|---|---|---|
| Quick Creation | Individual creators (C-end) | Low barrier, fast output, cheap | Wizard, templates, one-click generation, minor swaps |
| Studio Production | MCNs / small studios | Batch, collaboration, asset reuse, cost control | Storyboard table, asset library, batch tasks, review queue, cost dashboard |
| Enterprise Projects | B-side production teams | Permissions, approvals, audit, private deployment, SLA | Multi-level approvals, audit export, API, private deployment, org isolation |

## Feature Design

![Feature design](docs/assets/en/features.svg)

| Stage | Feature | Status |
|---|---|---|
| Accounts & Tenants | Registration/login/email verification/password reset/email change, JWT rotation & reuse detection, sessions, tenants/members/invites, RBAC, entitlements | ✅ Delivered |
| Projects & Script | Projects/members/trash, episodes & script import, LLM structuring (scenes/characters/actions/dialogue), confirmation into scenes | ✅ Delivered |
| Storyboard | Scene/shot CRUD, `rev` optimistic lock, lock, reorder, duplicate, batch update, dialogue lines, per-scene storyboard generation + episode fan-out, preflight | ✅ Delivered |
| Model Gateway | Provider/Model/Route/Price config, encrypted credentials & BYOK, params merge & capability checks, transient fallback, direct billing, model catalog & seed, domestic/international LLM presets | ✅ Delivered (real image/video/TTS providers pending vendor onboarding) |
| Uploads & Assets | Presigned uploads (MinIO/oss POST/PUT), completion & quota, magic bytes/ClamAV/EXIF stripping/media moderation | 🟡 Uploads & scan delivered; asset versions / consents / binding / derivation are not available yet |
| Generation & Export | Keyframes, video (AI image-to-video, two-phase), TTS, subtitles, continuity checks, review, staged FFmpeg render/export | 🟡 Video export (20 platform presets / 5 resolutions / 7 ratios / frame adjustment / burned text / AI label) and ASR captions + text overlays delivered; keyframe / video / TTS / review flows are planned for v1.4–v1.6 (G2–G12, L3), with only mock / default video adapters today |
| Billing & Cost | Direct credit billing / available credits, `erik_credit_hold` hold / settle / release, three-level budgets, daily cap, alerts and cost/usage endpoints | ✅ Delivered |
| Platform | Multi-tenant RLS, append-only audit, soft delete, API conventions/OpenAPI, global API rate limit & cache hardening, CI guardrails, admin APIs | ✅ Delivered (frontend workbench not included in this repository yet) |
| Ops & Kill Switches | 8 platform-level business kill switches (registration / tenant creation / member invites / file uploads / LLM generation / ASR captions / video export / billing holds), runtime admin toggle, audit and tenant status API | ✅ Delivered |

## AI Video Generation Plan (v1.4–v1.6)

AI video generation is the core of the v1.4.0 "generable" milestone. The scope is **image-to-video**: the shot keyframe is the first frame and the shot must be `keyframe_ready`.

| Task | Release | Scope |
|---|---|---|
| G5a Video submit | v1.4.0 | `video.submit`: validate → input moderation → `adapter.submit_video` → store `provider_job_id` / `next_poll_at` / `deadline_at`; transient failures fall back along the candidate chain |
| G5b Polling & timeout | v1.4.0 | `providers.poll_jobs` (beat every 10s, Redis single-instance lock, `FOR UPDATE SKIP LOCKED`) polls due jobs and enqueues `video.finalize`; timeouts / cancellations roll back by rule |
| G5c Video finalize | v1.4.0 | `video.finalize`: fetch → output moderation → `shot_version` → `video_ready` → settle hold → derive preview / poster |
| G7 Generate & rerun | v1.4.0 | `POST /api/v1/shots/{id}/video/generate`, single-shot rerun, batch rerun and episode fan-out |
| G12 Callback webhook | v1.5.0 | Provider async callbacks (signature verification, deduplication, idempotent coordination with polling) |
| L3 Real video adapter | v1.4.0 | Two-phase `submit_video / poll / fetch / cancel` with capability declarations, at least one vendor chosen commercially (e.g. Sora-compatible / Kling / Runway); v1.6.0 acceptance requires at least one real video provider contract test |

- **Current status**: only the `video_mock` / `video_default` adapters exist; `generation/video_service.py` and the `video.submit` / `video.finalize` workers are not implemented yet (v1.4.0 first proves the full chain with the mock adapter).
- **Scope boundary**: the plan covers image-to-video only; text-to-video, first/last-frame and video extension are not on the v1.4–v1.6 mainline, and lip-sync is Phase 2/3 backlog; the candidate pool is frozen, so new asks must replace a scheduled item or go to backlog.
- **Compliance & billing**: video inputs / outputs pass moderation gates and write `erik_moderation_record`; standalone outputs carry implicit AI metadata; tasks use credit hold / settle / release.

## Architecture

![System architecture](docs/assets/en/architecture.svg)

![Production pipeline](docs/assets/en/pipeline.svg)

## Request Lifecycle

![Request lifecycle](docs/assets/en/request-lifecycle.svg)

API requests flow through nginx → Request-Id / SecurityHeaders / BodySizeLimit / ApiRateLimit (per-IP + tenant `api_rpm`) → JWT auth and `auth_version` check → tenant/project RBAC and entitlements → service (`with_tenant` sets `app_rls` and `app.tenant_id` to enforce RLS) → PostgreSQL / Redis / MinIO or oss; async tasks enter RabbitMQ queues consumed by `worker-orch` / `worker-llm` / `worker-moderation`. Responses carry `X-Request-Id` and `X-API-Version: v1`; errors use `{code, message, request_id, details?}`; rate limits return 429 + `Retry-After`.

## Lifecycle

![Shot and task lifecycle](docs/assets/en/lifecycle.svg)

Shot state machine: `draft → storyboard_ready → assets_bound → keyframe_generating → keyframe_ready → video_generating → video_ready → continuity_checking → review_pending → approved → rendered`; failures roll back to the failed stage (`failed_stage` / `last_error`), patching an approved/rendered shot resets it to `storyboard_ready`, and results whose `rev` changed or shot is locked are marked `stale=true` without touching the current version. Task lifecycle: `queued → running → attempt(s) → succeeded/failed`, transient errors fall back at most twice, content/invalid errors do not fall back, and successful calls charge actual credits into `erik_credit_ledger`.

**Tech stack**: Python 3.12 · FastAPI · Pydantic v2 · SQLAlchemy 2 (sync + psycopg3) · Alembic · Celery + RabbitMQ · Redis · PostgreSQL 18 (`uuidv7()`, RLS, monthly audit partitions) · MinIO or [erikwang2013/oss](https://github.com/erikwang2013/oss) (S3-compatible) · ClamAV · nginx media gateway & S3 upload proxy · FFmpeg (video export / ASR captions) · Vue 3 + TypeScript + Vite + Pinia + TanStack Query + Naive UI (frontend workbench not included in this repository yet) · OpenTelemetry + Prometheus + Sentry (not included in this repository yet).

**Modular monolith (`backend/app/modules/`)**: `auth` · `tenant` · `project` · `script` · `storyboard` · `asset` · `moderation` · `generation` · `continuity` · `review` · `render` · `billing` · `notification` · `audit`.

**Key design decisions**:

- Every generation (including LLM structuring) lands in `erik_generation_task`; every retry/fallback lands in `erik_generation_attempt`; two-phase video polling does not occupy workers.
- Task snapshots (`input_snapshot` / `erik_render_job.shot_versions`) freeze inputs; config changes never affect queued tasks.
- Model gateway: `erik_provider → erik_provider_model → erik_model_route (tenant? × kind × purpose × priority) → erik_model_price (effective_from)`; onboarding a provider = one adapter class + admin config.
- Object storage uses the S3-compatible protocol: MinIO by default, switchable to `erikwang2013/oss` via `S3_ENDPOINT`; upload signing supports `S3_PRESIGN_MODE=post|put`.
- API versioning: all business endpoints live under `/api/v1`; `v1` accepts additive changes only, breaking changes open `/api/v2`, responses carry `X-API-Version: v1`; `/healthz` and `/readyz` are exempt (`/readyz` checks the database dependency).

![Model gateway](docs/assets/en/model-gateway.svg)

More design docs: [docs/README.md](docs/README.md) (documentation guide), [docs/architecture.md](docs/architecture.md), [docs/features.md](docs/features.md) and [docs/deploy/docker.md](docs/deploy/docker.md); further design references (DDL, API, model gateway, architecture reviews, ADRs) are on the [dev branch docs/](https://github.com/erikwang2013/ai-short-drama/tree/dev/docs).

## Project Structure

```text
ai-short-drama/
├── README.md / README.en.md     # Chinese / English README
├── assets/pet/                  # Project pet "Drama Sprite" assets (7 forms, SVG)
├── backend/                     # Python 3.12 + FastAPI backend (modular monolith)
│   ├── app/
│   │   ├── main.py              # FastAPI entry (/healthz, /readyz + /api/v1 business routes)
│   │   ├── core/                # Config, DB/RLS, security/JWT, rate limit, cache, middleware, storage (MinIO/oss), events, audit, soft delete, provenance
│   │   ├── modules/v1/          # API v1 business modules: auth/tenant/project/script/storyboard/asset/moderation/generation/...
│   │   ├── providers/           # ProviderAdapter protocol/registry/SSRF-safe HTTP/mock/OpenAI-compatible/Anthropic/Gemini/presets
│   │   └── workers/             # Celery app (JSON-only, acks_late, queues) and tasks (script/storyboard/upload.scan)
│   ├── tests/                   # unit / integration / architecture
│   ├── alembic/                 # DB migrations (baseline 0001 + 0002 invite lookup function)
│   ├── scripts/                 # init_storage.py / seed_models.py / export_openapi.py / importlinter_contracts.py
│   ├── pyproject.toml           # dependency manifest (uv.lock is committed for reproducible builds)
│   └── Dockerfile               # Backend image (non-root, ffmpeg + CJK fonts + libmagic)
├── deploy/
│   ├── compose/                 # docker-compose.yml (14 services) + test override + .env.example
│   ├── nginx/                   # Media gateway secure_link + :8090 S3 upload proxy (MinIO/oss switchable)
│   └── scripts/                 # install.sh (one-click) / deploy.sh and ops scripts
├── docs/
│   ├── README.md                # Documentation guide
│   ├── features.md              # Feature documentation
│   ├── architecture.md          # Architecture and technical documentation
│   ├── deploy/docker.md         # Docker deployment guide (MinIO/oss switching)
│   ├── openapi.json             # OpenAPI snapshot (generated by scripts/export_openapi.py)
│   ├── weixinpay.png            # WeChat Pay donation QR code
│   ├── alipay.png               # Alipay donation QR code
│   ├── media/cinetic/           # Launch film source, storyboard and output
│   └── assets/{zh,en}/          # Architecture / features / request lifecycle / lifecycle / pipeline / model gateway SVGs
└── docker-compose in deploy/compose/
```

## Installation & Usage

### Requirements

- Docker Engine 24+ and Docker Compose v2 (recommended deployment)
- Local development: Python 3.12+ with uv
- Ports: only nginx publishes `HTTP_PORT=8080`; data services stay on internal networks
- Disk: ≥ 10 GB recommended; the first build needs access to Debian mirrors and PyPI (see "Object Storage & Build Acceleration")

### One-Click Install (Recommended)

With Docker Engine 24+ and Docker Compose v2 in place, one command generates a random-secret `.env`, builds and starts the full Compose stack, waits for health checks, runs database migrations, initializes the object-storage bucket and seeds the default model catalog.

```bash
git clone https://github.com/erikwang2013/ai-short-drama.git && cd ai-short-drama && ./deploy/scripts/install.sh
```

- The first run writes `deploy/compose/.env` with strong random secrets (mode `600`; never commit it) and a random `PLATFORM_ADMIN_BOOTSTRAP_TOKEN`. Afterwards `http://localhost:8080/healthz` should return `ok` (`/readyz` checks the database dependency); API routes live under `http://localhost:8080/api/v1`.
- The default platform admin email is `admin@example.com`; override it with `ADMIN_EMAIL=you@example.com ./deploy/scripts/install.sh`. Registering that email requires the one-time `X-Admin-Bootstrap-Token` header printed by the installer (stored in `.env` as `PLATFORM_ADMIN_BOOTSTRAP_TOKEN`); the account is then marked verified and can access `/api/v1/admin/*`. Unverified admin accounts are denied admin access:
  ```bash
  TOKEN=$(grep '^PLATFORM_ADMIN_BOOTSTRAP_TOKEN=' deploy/compose/.env | cut -d= -f2)
  curl -X POST http://localhost:8080/api/v1/auth/register \
    -H 'content-type: application/json' -H "X-Admin-Bootstrap-Token: $TOKEN" \
    -d '{"email":"admin@example.com","password":"<strong-password>","display_name":"Admin"}'
  ```
- Optional environment variables: `HTTP_PORT` (default `8080`), `S3_PORT` (default `8090`), `APP_ENV` (default `development`; set `production` for production), `PYPI_INDEX_URL` (PyPI mirror), `SKIP_BUILD=1` (skip image build), `WAIT_TIMEOUT` (default `600` seconds); run `./deploy/scripts/install.sh --help` for all options.
- The script is idempotent: it reuses an existing `.env` (adding `CREDENTIAL_ENC_KEY`, `TRUSTED_PROXIES` or `PLATFORM_ADMIN_BOOTSTRAP_TOKEN` if missing), rebuilds/starts services and reruns idempotent migrations and seed scripts. `deploy/scripts/deploy.sh install` is an alias.
- Upgrade recovery: after upgrading from v1.3.3 or earlier, an existing platform-admin account whose email is still unverified can log in and call `POST /api/v1/auth/verify-email/bootstrap` with the same `X-Admin-Bootstrap-Token` header to verify it without re-registering.
- For full control over every environment variable, use the manual "Docker Installation" steps below.

### Docker Installation

```bash
# 1. Get the code
git clone https://github.com/erikwang2013/ai-short-drama.git
cd ai-short-drama

# 2. Prepare env vars (replace every change-me in production)
cp deploy/compose/.env.example deploy/compose/.env
$EDITOR deploy/compose/.env

# 3. Build and start the full stack (PostgreSQL 18 + PgBouncer + RabbitMQ + Redis + MinIO + ClamAV + API + Worker(s) + Beat + nginx)
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env up -d --build

# 4. Check status and health
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env ps
curl http://localhost:8080/healthz     # expected: {"status":"ok"}
curl http://localhost:8080/readyz      # DB readiness check, expected: {"status":"ok"}

# 5. Common operations
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env logs -f api   # logs
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env down         # stop (keep volumes)
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env down -v      # stop and remove volumes (caution)
```

A wrapper script is also available: `deploy/scripts/deploy.sh install|up|ps|logs|down|build|site`.

Manual deployments must set a random `PLATFORM_ADMIN_BOOTSTRAP_TOKEN` and `PLATFORM_ADMIN_EMAILS` in `.env` (see how `deploy/scripts/install.sh` generates them); otherwise an admin email cannot be verified when no real mail transport is configured. See [docs/deploy/docker.md](docs/deploy/docker.md) for admin registration and verification recovery. Real email delivery can be configured with `SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` / `SMTP_STARTTLS` (without it, `ConsoleMailer` logs only the subject, never the body).

Initialize the database and default model catalog on first deployment:

```bash
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env run --rm api uv run alembic upgrade head
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env run --rm api uv run python scripts/seed_models.py
```

### Local Development

```bash
cd backend && uv sync --frozen && uv run alembic upgrade head && uv run pytest -q && uv run uvicorn app.main:app --reload
```

### Object Storage & Build Acceleration

- Object storage defaults to MinIO; the self-developed distributed object storage [erikwang2013/oss](https://github.com/erikwang2013/oss) (S3-compatible, path-style SigV4) is also supported. Switch with `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET` — no business code changes.
- Browser uploads use the nginx `:8090` S3 upload proxy (`S3_PUBLIC_ORIGIN=http://localhost:8090`, `S3_UPSTREAM=minio:9000` or `oss:9000`): `S3_PRESIGN_MODE=post` (MinIO default, presigned POST policy) or `put` (presigned PUT, recommended for oss if POST policy support is not verified); completion verifies actual object size ≤ declared size.
- Run `uv run python scripts/init_storage.py` on first deploy to idempotently create the bucket and set an anonymous `GetObject` bucket policy (for the internal nginx `secure_link` media gateway; the bucket stays internal-only). For oss, start it per its docs and create access keys (`POST /api/v1/login` → `POST /api/v1/access-keys`), set `S3_ENDPOINT=http://oss:9000`, `S3_UPSTREAM=oss:9000`, `S3_PRESIGN_MODE=put`, then run `init_storage.py`.
- Slow builds in some networks: set `PYPI_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` in `.env` and configure a Docker registry mirror; `backend/uv.lock` is committed and images/CI use `uv sync --frozen` to pin dependency versions.

Full deployment guide, environment variable table, backup/restore and troubleshooting: [docs/deploy/docker.md](docs/deploy/docker.md).

## Mainstream LLM Providers & Admin Configuration

- **Adapters**: `openai_compatible` (OpenAI plus DeepSeek, Qwen, Zhipu GLM, Moonshot Kimi, ByteDance Doubao, MiniMax, Baidu ERNIE and other OpenAI-compatible APIs), `anthropic` (Claude Messages API), `gemini` (Google Gemini generateContent), plus Mock/image/video/TTS defaults.
- **Provider presets**: `GET /api/v1/admin/provider-presets` returns mainstream domestic/international presets (adapter, base URL, example models, credential ref suggestions) for one-click creation in the admin client.
- **Admin configuration of base URL and key** (platform admins via `PLATFORM_ADMIN_EMAILS`):
  1. `POST /api/v1/admin/providers` or `PATCH /api/v1/admin/providers/{id}` to set `adapter`, `base_url`, `credential_ref`, `config`, `enabled`;
  2. `POST /api/v1/admin/credentials` (`{provider_id, name, secret}`) to store a platform key (AES-256-GCM encrypted, write-only, masked `last4` in lists); or reference env vars via `credential_ref=env:NAME`;
  3. `POST /api/v1/admin/providers/{id}/test` probes connectivity using the stored platform key or env reference (returns `{ok, error?}`, never echoes secrets);
  4. Configure models/routes/prices via `/admin/providers/{id}/models`, `/admin/model-routes`, `/admin/model-prices`; tenants can add BYOK via `/tenants/current/provider-credentials` when their plan allows.
- Security & abuse protection: login/password-check/invite/token endpoint limits, global API rate limiting (per-IP + tenant `api_rpm`), configurable rate-limit fail-closed, production secret-strength validation, cache TTL jitter/singleflight/negative cache, SSRF-safe HTTP and encrypted credentials; see [docs/architecture.md](docs/architecture.md) §7. Application-layer payload field encryption is not implemented yet — terminate TLS at the edge in production.

## Usage (Production Workflow)

1. **Create project / import script**: create a project and episode, import the raw script.
2. **Structure confirmation**: async LLM extracts scenes, characters, actions and dialogue → human confirms to create scenes.
3. **Storyboard**: generate shots per scene (never the whole episode in one shot), edit / reorder / duplicate / lock manually.
4. **Asset binding**: bind character / scene / prop / costume assets + reference images + consent records to shots.
5. **Generation**: confirm cost estimate → keyframes → video (two-phase) → TTS (per dialogue line); moderation gates throughout and rerunnable on failure. Video export and captions are delivered today; keyframe / video / TTS media generation follows the v1.4–v1.6 plan (see "AI Video Generation Plan" above).
6. **Continuity / Review**: rule checks → review queue (approve / reject / request changes) → version compare and restore.
7. **Compose & Export**: staged FFmpeg composition (9:16 default, subtitles, loudness normalization, explicit AI watermark + implicit metadata) → download the final cut.

The API follows `/api/v1` (`v1` accepts additive changes only, breaking changes open `/api/v2`, responses carry `X-API-Version: v1`); per-mode checkpoints, permissions and quotas are configured via `erik_plan.features` + `erik_tenant.settings`.

## Documentation Index

| Document | Contents |
|---|---|
| [docs/README.md](docs/README.md) | Documentation guide: reading order, document map, current delivery status, branch/version conventions |
| [docs/features.md](docs/features.md) | Feature documentation: feature map, three modes, RBAC, production flow, state machine, consistency, billing, moderation, acceptance metrics |
| [docs/architecture.md](docs/architecture.md) | Architecture and technical docs: system design, modules, data, async tasks, model gateway, media chain, security, deployment, tech stack, scaling thresholds |
| [docs/deploy/docker.md](docs/deploy/docker.md) | Docker deployment guide (incl. MinIO / oss switching) |
| [docs/media/cinetic/](docs/media/cinetic/) | Launch film (21.5s · 1920×1080 · 30fps): Cinetic source, storyboard, score and rebuild notes |
| [docs/feature-breakdown.md](docs/feature-breakdown.md) | Deep feature breakdown: domain capabilities, APIs, data model, state machines, gaps and quality status |
| [docs/development-plan.md](docs/development-plan.md) | v1.4–v1.6 detailed development plan (125 tasks): AI video generation G5a–G5c / G7 / G12 / L3, generation pipeline, review/render, frontend and infrastructure |
| [docs/superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md](docs/superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md) | Analytics warehouse implementation plan: Flink direct to Doris / Flink + Paimon + Doris modes, default-off design, 13 tasks and acceptance |
| [dev branch](https://github.com/erikwang2013/ai-short-drama/tree/dev) | Static website source `site/` and design references: DDL, API, model gateway, architecture reviews, ADRs and more |

## Version & Releases

- Versions follow **`vX.Y.Z`** (SemVer); release commits and tags use only the version string itself (e.g. `v1.0.5`), with no suffix or extra text.
- **v1.3.7 (2026-12-28)**: security, billing, reliability and operations hardening: closes the unsigned nginx `/upload/` bypass (upload proxy POST/PUT only, rejects anonymous reads); real adapters settle from usage / cost (`settled_amount`), text and ASR tasks use credit holds / settlement / release, direct charges enforce frozen tenants / daily caps / three-level budgets and alerts, exports reject frozen tenants, and insufficient credits roll back and fail the task; dedicated register rate limit (20 / 15 min / IP), allowlisted admins always require the bootstrap token, SMTP failures return 502; script / storyboard enqueue compensation with 503, concurrent script import marks stale with `FOR NO KEY UPDATE` without overwriting new script, abandoned upload cleanup, caption duration / audio-size caps, 2400s render lease with claim-token stale protection, Compose restart / logging / resource limits, CI on push/PR with site / Compose checks, no-JS mobile nav and focus-order fixes, and a no-frontend-workbench site disclosure; no migration, OpenAPI 91 paths / 120 operations (`info.version` 1.3.7).
- **v1.3.6 (2026-12-28)**: analytics warehouse (Flink + Doris / Flink + Paimon + Doris) planning and documentation / static-site sync: adds `docs/superpowers/plans/2026-12-28-analytics-warehouse-flink-doris-paimon.md` (13 tasks / ~14.5 person-days, P2 backlog extending T9 data warehouse / BI / cost forecasting); two modes `doris_direct` (Flink CDC → Doris) and `lakehouse` (Flink CDC → Paimon on S3/MinIO → Doris with full history, reconciliation and time-range backfill); three default-off layers (`ANALYTICS_MODE=off`, platform switch `analytics_warehouse` with `default_enabled=False`, separate `docker-compose.analytics.yml` with `profiles: ["analytics"]`); read-only `erik_ro` user, no-PII constraints, tenant isolation and export audit; enable thresholds (report p95 > 300ms, single table > 50M rows, > 10M rows/day, history / backfill / multi-consumer needs) added to `docs/architecture.md` §12; updated `docs/architecture.md` §10/§12, `docs/development-plan.md` (T9 plan link), `docs/feature-breakdown.md`, `docs/features.md`, `docs/README.md`, zh/en README and the static site; no backend runtime changes and no new migrations / workers / Compose services; API version synced with the service version to 1.3.6 (OpenAPI still 91 paths / 120 operations).
- **v1.3.5 (2026-12-27)**: adds `POST /api/v1/auth/verify-email/bootstrap` (an existing unverified platform admin who can log in verifies the email with `X-Admin-Bootstrap-Token`, audited as `auth.admin_bootstrap_verified`; OpenAPI 91 paths / 120 operations); adds an optional `SMTP_*` mail adapter (`SMTP_HOST` / `SMTP_PORT` / `SMTP_USER` / `SMTP_PASSWORD` / `SMTP_FROM` / `SMTP_STARTTLS` / `SMTP_TIMEOUT_S`; falls back to `ConsoleMailer` logging subjects only when unset, and failures log only the error type without body/token); `/readyz` logs failures and the database engine adds `connect_timeout=3`; the Dockerfile `HEALTHCHECK` uses `/healthz` (liveness, shared by workers/beat) while Compose overrides `api` to `/readyz`, and `PLATFORM_ADMIN_BOOTSTRAP_TOKEN` is injected only into `api`; `backend/uv.lock` is committed and CI / Dockerfile use `uv sync --frozen`; unit / architecture tests 448 passed and integration tests 353 passed; docs and the static site are synced to v1.3.5, with CSP / HSTS / X-Frame-Options / Permissions-Policy headers, search modal ARIA and background `inert`, mobile navigation Esc and focus return, lightbox focus return and a film transcript, `check_ui.py` expanded to 53 checks with `--require-browser`; no new database migrations, workers or breaking API changes.
- **v1.3.4 (2026-12-27)**: security, readiness and docs / static-site hardening: registering an allowlisted platform-admin email requires the one-time `X-Admin-Bootstrap-Token` (`PLATFORM_ADMIN_BOOTSTRAP_TOKEN`, generated and backfilled by `install.sh`) and admin endpoints require a verified admin email; `TRUSTED_PROXIES` defaults to Docker host networks, nginx overwrites `X-Forwarded-For`, and `client_ip` parses trusted proxy chains right-to-left with safe fallback for malformed values; new `/readyz` (database `SELECT 1`, 200/503) wired into api / nginx healthchecks, the nginx proxy and the installer; the CI integration job starts api before nginx; unit / architecture tests 445 passed and integration tests 352 passed; docs correct `/metrics`, ports (8080/8090) and environment variables; the static site adds an axe-core WCAG A/AA audit and `check_ui.py` browser checks (22 passed), fixing text contrast, inline link underlines and keyboard focus for code blocks, and replaces the donation QR placeholder with contact email; no new database migrations, workers or breaking API changes.
- **v1.3.3 (2026-12-27)**: fixes the one-click install runtime path: ClamAV joins the `app` network for freshclam virus-database updates and the healthcheck path is corrected to `/usr/local/bin/clamdcheck.sh`; PgBouncer sets `LISTEN_PORT=6432` with healthcheck and test override mapping (`6432:6432`) aligned; nginx adds `location /api/` proxying to `api:8000` so business APIs are reachable on `:8080`; GitHub Actions CI is manual `workflow_dispatch` only; compose / nginx architecture regression tests and docs / static site are updated; verified by a real isolated one-click install (14 healthy services, migration 0006, storage bucket and model seed, register / login / admin APIs).
- **v1.3.2 (2026-12-27)**: adds the one-click install script `deploy/scripts/install.sh` (first run writes a random-secret `deploy/compose/.env`, builds and starts the 14-service Compose stack, waits for `api` / `nginx` health checks, runs `alembic upgrade head`, `scripts/init_storage.py` and `scripts/seed_models.py`; supports `HTTP_PORT`, `S3_PORT`, `ADMIN_EMAIL`, `APP_ENV`, `PYPI_INDEX_URL`, `SKIP_BUILD=1`, `WAIT_TIMEOUT`; idempotent and safe to re-run); README / docs add installation tutorials; the bilingual static install page and changelog are updated; API and service version synced to 1.3.2 with no new migrations, workers or required env vars.
- **v1.2.1 (2026-12-26)**: fixed all legacy defects (refresh concurrency CAS, cross-tenant logout, reset invalidates email-change tokens, ConsoleMailer body redaction, tenant settings field-level merge, invite cleanup + send-failure compensation, project soft-delete cascade/trash pagination, script structuring idempotent replay/failure cleanup/blocked moderation isolation, storyboard locked reorder guard/dialogue rev bump/`order_no` uniqueness/`replace` concurrency/direct quota lock/`If-Match` 400, upload quota recheck + reject reclaim/enqueue compensation/corrected-extension rename, NO_PRICE skip/merged-params validation/unit-aware estimate/structured_output capability/base_url allowlist/registry-based probe/consume idempotency/attempt CAS/catalog N+1, audit UPDATE/DELETE privilege revocation, production media-sign secret and ClamAV validation); added migrations `0003_fix_hardening` and `0004_prefix_erik` (all database tables prefixed `erik_`, including 36 logical tables + 2 audit partitions, with ORM/raw SQL/tests/docs synced); delivered the billing core (`create_hold/settle_hold/release_hold`, three-level budgets, daily cap, 80%/100% alerts, unit-aware estimates, new `/billing/summary`, `/billing/ledger`, `/pricing/estimate`, `/projects/{id}/costs`, `/usage` endpoints); docs, static site and `docs/openapi.json` updated.
- **v1.3.1 (2026-12-26)**: adds platform-level business kill switches (`erik_feature_switch`, migration `0006_feature_switches`; `registration`, `tenant_creation`, `member_invite`, `file_upload`, `llm_generation`, `asr_captions`, `video_export`, `billing_hold`; `GET/PATCH /api/v1/admin/switches` and `GET /api/v1/system/switches`; disabled features return 503 `FEATURE_DISABLED`); guards registration, tenant creation, invites, upload presign/complete, script structuring/storyboard generation + LLM worker, ASR request + captions worker, export creation + render worker, billing holds; moderation, audit, login and read APIs remain non-switchable, tenant freeze and Provider/Model/Route `enabled` controls remain; docs, static site and `docs/openapi.json` updated.
- **v1.3.0 (2026-12-26)**: on top of v1.2.1 fixes, the `erik_` table prefix and the billing core, adds migration `0005_video_export_captions` (`erik_video_text_overlay`, `asr` kind; 37 tables / 29 RLS); video export with 20 domestic/international platform presets, resolutions 1080p/2k/4k/5k/8k, ratios 9:16/16:9/1:1/4:5/4:3/21:9/16:10, fps 1–120 and source-frame range trimming, `cover/contain`, burned-in text overlays, explicit AI label + implicit metadata, presigned download (`/render/platforms`, `/render/presets`, `/episodes/{id}/exports`, `/render-jobs/{id}`, `/render-jobs/{id}/download`); speech captions with `purpose="video"` uploads, `POST /episodes/{id}/captions/transcribe` async ASR (`asr_mock`/`asr_openai`), `/episodes/{id}/text-overlays` manual/auto text, `PATCH /text-overlays/{id}` editing and normalized drag position; Compose adds `worker-audio` and `worker-render` (14 services total).
- **v1.2.0 (2026-12-26)**: security & stability hardening (global API rate limit per-IP + tenant `api_rpm`, invite/password-check limits, login timing equalization, production secret validation, rate-limit fail-closed option, cache TTL jitter/singleflight/negative cache, audit meta + XFF + error request_id fixes); MinIO / erikwang2013/oss dual object storage with `S3_PRESIGN_MODE=post|put`, nginx :8090 S3 upload proxy, `scripts/init_storage.py`; Anthropic Claude / Google Gemini adapters + mainstream LLM provider presets, admin configuration of base URL and encrypted keys with connectivity probe using stored platform credentials; new zh/en SVG diagrams for architecture/features/request lifecycle/lifecycle and README feature/directory updates; docs, static site and `docs/openapi.json` updated.
- **v1.1.0 (2026-12-26)**: first backend production-core milestone: database baseline migration & RLS, auth/tenant/RBAC/entitlements, API conventions & security headers, audit & soft delete, CI guardrails, model gateway with catalog/seed, project/episode/script structuring & confirmation, scene/shot storyboard table (optimistic locking, reorder, duplicate, batch update, dialogue lines, storyboard generation, preflight), upload presigning & scanning (ClamAV, EXIF stripping, media moderation); docs, env docs and `docs/openapi.json` updated.
- **v1.0.13 (2026-12-25)**: removed `site/` static website and site deployment config from `main` (kept on the `dev` branch).
- **v1.0.12 (2026-12-25)**: added detailed installation and usage instructions to README (zh/en).
- **v1.0.5 (2026-12-25)**: added an independent English README and language switcher links.
- **v1.0.4 (2026-12-25)**: project pets arranged in a horizontal row with 64px README assets.
- **v1.0.3 (2026-12-25)**: removed development design docs from `main` (moved to `dev` branch); synced README and site copy.
- **v1.0.2 (2026-12-25)**: added Apache-2.0 license (LICENSE, README, site license info).
- **v1.0.1 (2026-12-25)**: moved the multi-form project pet section to the end of README.
- **v1.0.0 (2026-12-25)**: initial release (product plan, static website, Docker deployment, project pet, README, backend scaffold).

## Project Pet: Drama Sprite (小剧灵)

"Drama Sprite" is a little film-set sprite wearing a clapperboard with film reels and starlight — the project's brand mascot. A dedicated copy of the pet assets lives in `assets/pet/` (the website uses the same set).

![Drama Sprite · wave](assets/pet/readme/pet-wave.svg) ![Drama Sprite · idle](assets/pet/readme/pet-idle.svg) ![Drama Sprite · think](assets/pet/readme/pet-think.svg) ![Drama Sprite · code](assets/pet/readme/pet-code.svg) ![Drama Sprite · run](assets/pet/readme/pet-run.svg) ![Drama Sprite · celebrate](assets/pet/readme/pet-celebrate.svg) ![Drama Sprite · sleep](assets/pet/readme/pet-sleep.svg)

Wave (README top / site home) · Idle (page accents) · Think (about) · Code (install docs) · Run (site back-to-top, text-free) · Celebrate (releases) · Sleep (404 page)

## Donate

If this project helps you, feel free to scan the QR codes to support the author:

| WeChat Pay | Alipay |
|---|---|
| ![WeChat Pay QR code](docs/weixinpay.png) | ![Alipay QR code](docs/alipay.png) |

## License

Licensed under the [Apache License 2.0](LICENSE), Copyright 2026 erikwang2013.

For commercial licensing, enterprise licensing, white-label / private-deployment customization, or other terms, contact [erik@erik.xyz](mailto:erik@erik.xyz).

## Links

- Author: [Erik (艾瑞可)](https://erik.xyz)
- GitHub: [erikwang2013/ai-short-drama](https://github.com/erikwang2013/ai-short-drama)
- Website / Docs: [package.erik.xyz/ai-short-drama](https://package.erik.xyz/ai-short-drama/)
- Object storage: MinIO or [erikwang2013/oss](https://github.com/erikwang2013/oss)
- Commercial licensing: [erik@erik.xyz](mailto:erik@erik.xyz)

![Drama Sprite celebrating](assets/pet/pet-celebrate.svg)
