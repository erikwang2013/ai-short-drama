[简体中文](README.md) | English

# AI Short Drama Production System

![Project pet: Drama Sprite](assets/pet/pet-wave.svg)

**One production core + three workbench skins**: turn stories/scripts into structured shots, bind characters, scenes, props, costumes and other assets, then generate keyframes, videos, voice-over and subtitles through an async pipeline and compose/export the final cut — with human review, versioning, batch reruns, cost governance and multi-tenant collaboration.

[Erik (艾瑞可)](https://erik.xyz) · [Website / Docs](https://package.erik.xyz/ai-short-drama/) · [GitHub](https://github.com/erikwang2013/ai-short-drama) · [Docker Deployment](docs/deploy/docker.md) · [Static Site Source](site/index.html) · [License Apache-2.0](LICENSE)

## Project Overview

The core of this system is not "AI video generation" — it is a **short-drama production state management system**:

- **The structured Shot is the aggregate root**: shot size, camera angle, camera movement, action, dialogue, emotion, duration, asset bindings and continuity anchors are all persisted and driven by a state machine.
- **Asset library guarantees consistency**: characters / scenes / props / costumes / styles share `asset + asset_version`; four layers of protection — reference-image injection, axis/blocking constraints, post-generation rule checks and human review.
- **State machine + task queue make everything rerunnable**: any shot and any stage can be rerun individually or in batch; every provider call is recorded in `generation_attempt`, so failures are traceable.
- **Review & versions make output deliverable**: review queue, version snapshots and restore, staged FFmpeg composition/export, explicit + implicit AI labeling.
- **Multi-tenancy & billing serve three customer types**: one core configured into three modes and billing models via `plan + tenant.settings`.
- **Model gateway isolates providers**: `provider → provider_model → model_route → model_price`, fully DB-driven — multi-model onboarding, purpose-based routing, transient fallback, tenant BYOK.
- **Security by default**: PostgreSQL RLS + object-level authorization, upload scanning, moderation gates, consent records, credit holds, immutable audit trail, SSRF/sandbox protections.

Current version **v1.0.14**: planning baseline (4 PM review rounds, 2 architecture review rounds, model gateway, scope freeze, 67-task breakdown), documentation (guide, architecture, features), static website, launch film, Docker deployment support and backend scaffold (W1 tasks F1–F3 delivered).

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
| Billing & Cost | Credits ledger, `credit_hold` reserve/settle/release, three-level budgets (project/episode/shot), daily cap, 80%/100% alerts, cost-to-revenue margin |
| Moderation & Compliance | Bidirectional input/output moderation gates + manual review queue, explicit + implicit AI labels, implicit metadata on standalone outputs, consent checks |
| Security Baseline | RLS + object-level authz, cross-tenant 404, Argon2id + JWT rotation/reuse detection, upload scanning / EXIF stripping / bomb protection, SSRF/DNS-rebinding protection, append-only audit, secret encryption & rotation |
| Collaboration | Review queue, timestamped comments, notification center (in-app + email), trash/restore, audit log, admin console |
| Three Modes | Quick creation (personal) / Studio production (team) / Enterprise projects (enterprise) share one core with configurable checkpoints and permissions |

### Three Working Modes

| Mode | Users | Core needs | Form |
|---|---|---|---|
| Quick Creation | Individual creators (C-end) | Low barrier, fast output, cheap | Wizard, templates, one-click generation, minor swaps |
| Studio Production | MCNs / small studios (P0 / MVP) | Batch, collaboration, asset reuse, cost control | Storyboard table, asset library, batch tasks, review queue, cost dashboard |
| Enterprise Projects | B-side production teams | Permissions, approvals, audit, private deployment, SLA | Multi-level approvals, audit export, API, private deployment, org isolation |

## Architecture

![System architecture](docs/assets/en/architecture.svg)

![Production pipeline](docs/assets/en/pipeline.svg)

**Tech stack**: Python 3.12 · FastAPI · Pydantic v2 · SQLAlchemy 2 (sync + psycopg3) · Alembic · Celery + RabbitMQ · Redis · PostgreSQL 18 (`uuidv7()`, RLS, monthly audit partitions) · MinIO or [erikwang2013/oss](https://github.com/erikwang2013/oss) (S3-compatible) · nginx media gateway · FFmpeg (staged render, AI labeling) · Vue 3 + TypeScript + Vite + Pinia + TanStack Query + Naive UI · OpenTelemetry + Prometheus + Sentry.

**Modular monolith (`backend/app/modules/`)**: `auth` · `tenant` · `project` · `script` · `storyboard` · `asset` · `moderation` · `generation` · `continuity` · `review` · `render` · `billing` · `notification` · `audit`.

**Key design decisions**:

- Every generation (including LLM structuring) lands in `generation_task`; every retry/fallback lands in `generation_attempt`; two-phase video polling does not occupy workers.
- Task snapshots (`input_snapshot` / `render_job.shot_versions`) freeze inputs; config changes never affect queued tasks.
- Model gateway: `provider → provider_model → model_route (tenant? × kind × purpose × priority) → model_price (effective_from)`; onboarding a provider = one adapter class + admin config.
- Object storage uses the S3-compatible protocol: MinIO by default, switchable to `erikwang2013/oss` via `S3_ENDPOINT`; upload signing supports `S3_PRESIGN_MODE=post|put`.
- API versioning: all business endpoints live under `/api/v1`; `v1` accepts additive changes only, breaking changes open `/api/v2`, responses carry `X-API-Version: v1`; `/healthz`, `/readyz`, `/metrics` are exempt.

![Model gateway](docs/assets/en/model-gateway.svg)

More design docs: [docs/README.md](docs/README.md) (documentation guide), [docs/architecture.md](docs/architecture.md), [docs/features.md](docs/features.md), [docs/plan.md](docs/plan.md), [docs/model-gateway.md](docs/model-gateway.md), [docs/adr/](docs/adr/).

## Project Structure

```text
ai-short-drama/
├── README.md / README.en.md     # Chinese / English README
├── assets/pet/                  # Project pet "Drama Sprite" assets (7 forms, SVG)
├── backend/                     # Python 3.12 + FastAPI backend (modular monolith)
│   ├── app/
│   │   ├── main.py              # FastAPI entry (/healthz)
│   │   ├── core/                # Config, DB/RLS context, security, middleware (rolling out per plan)
│   │   ├── modules/             # auth/tenant/project/script/storyboard/asset/... (planned)
│   │   ├── providers/           # ProviderAdapter registry and adapters (planned)
│   │   └── workers/             # Celery app and tasks (planned)
│   ├── tests/                   # unit / architecture / integration / security / e2e
│   ├── alembic/                 # DB migrations (planned)
│   ├── pyproject.toml           # dependency manifest (uv.lock is local-only)
│   └── Dockerfile               # Backend image (non-root, ffmpeg + CJK fonts)
├── deploy/
│   ├── compose/                 # docker-compose.yml + test override + .env.example
│   ├── nginx/                   # Media gateway secure_link config (planned)
│   ├── site/                    # Static site image (nginx sub-path hosting)
│   └── scripts/                 # deploy.sh and ops scripts
├── docs/
│   ├── plan.md                  # Master plan and 10-week schedule
│   ├── schema.sql               # 36 core tables DDL + RLS + partitions + seed
│   ├── api.md                   # /api/v1 endpoint list and versioning policy
│   ├── celery-tasks.md          # Queues / tasks / state machine / idempotent retries
│   ├── model-gateway.md         # Multi-model integration and configuration
│   ├── mode-config.md           # Three-mode configuration matrix
│   ├── architecture-*.md        # Architecture review records
│   ├── pm-additions*.md         # PM review additions (P0 merged)
│   ├── scope-freeze.md          # Scope freeze
│   ├── deploy/docker.md         # Docker deployment guide
│   ├── adr/                     # Architecture Decision Records ADR-0001..0005
│   ├── assets/                  # Architecture / pipeline diagrams
│   └── superpowers/plans/       # 67 executable dev tasks (master + 8 sub-plans)
├── site/                        # Static website (zh/en pages & images, three.js, search, 404)
└── docker-compose in deploy/compose/
```

## Installation & Usage

### Requirements

- Docker Engine 24+ and Docker Compose v2 (recommended deployment)
- Local development: Python 3.12+ with uv; frontend (planned) Node 20+ with pnpm
- Ports: only nginx publishes `HTTP_PORT=8080`; data services stay on internal networks
- Disk: ≥ 10 GB recommended; the first build needs access to Debian mirrors and PyPI (see "Object Storage & Build Acceleration")

### Docker Installation

```bash
# 1. Get the code
git clone https://github.com/erikwang2013/ai-short-drama.git
cd ai-short-drama

# 2. Prepare env vars (replace every change-me in production)
cp deploy/compose/.env.example deploy/compose/.env
$EDITOR deploy/compose/.env

# 3. Build and start the full stack (PostgreSQL 18 + PgBouncer + RabbitMQ + Redis + MinIO + API + Worker + Beat + nginx)
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env up -d --build

# 4. Check status and health
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env ps
curl http://localhost:8080/healthz     # expected: {"status":"ok"}

# 5. Common operations
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env logs -f api   # logs
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env down         # stop (keep volumes)
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env down -v      # stop and remove volumes (caution)
```

A wrapper script is also available: `deploy/scripts/deploy.sh up|ps|logs|down|build|site`.

Once the business modules land (tasks W1–W10), initialization commands (planned):

```bash
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env run --rm api uv run alembic upgrade head
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env run --rm api uv run python scripts/seed_models.py
```

### Local Development

```bash
cd backend && uv sync && uv run pytest -q && uv run uvicorn app.main:app --reload
cd frontend && pnpm install && pnpm dev   # planned (from W1 task FE1)
```

### Object Storage & Build Acceleration

- Object storage defaults to MinIO; to use the self-developed distributed object storage [erikwang2013/oss](https://github.com/erikwang2013/oss) (S3-compatible), set `S3_ENDPOINT / S3_ACCESS_KEY / S3_SECRET_KEY / S3_BUCKET` — no business code changes needed.
- Slow builds in some networks: set `PYPI_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` in `.env` and configure a Docker registry mirror; `uv.lock` is not committed (kept local) and dependencies are resolved from `pyproject.toml` at build time.

### Static Site Deployment

The static website can be deployed as its own container (sub-path `/ai-short-drama/`):

```bash
docker build -f deploy/site/Dockerfile -t ai-short-drama-site .
docker run -d -p 8080:80 ai-short-drama-site
```

Full deployment guide, environment variable table, backup/restore and troubleshooting: [docs/deploy/docker.md](docs/deploy/docker.md).

## Usage (Production Workflow)

1. **Create project / import script**: create a project and episode, import the raw script.
2. **Structure confirmation**: async LLM extracts scenes, characters, actions and dialogue → human confirms to create scenes.
3. **Storyboard**: generate shots per scene (never the whole episode in one shot), edit / reorder / duplicate / lock manually.
4. **Asset binding**: bind character / scene / prop / costume assets + reference images + consent records to shots.
5. **Generation**: confirm cost estimate → keyframes → video (two-phase) → TTS (per dialogue line); moderation gates throughout and rerunnable on failure.
6. **Continuity / Review**: rule checks → review queue (approve / reject / request changes) → version compare and restore.
7. **Compose & Export**: staged FFmpeg composition (9:16 default, subtitles, loudness normalization, explicit AI watermark + implicit metadata) → download the final cut.

The API follows `/api/v1` (versioning policy in [docs/api.md](docs/api.md)); per-mode checkpoints, permissions and quotas are configured via `plan.features` + `tenant.settings`.

## Documentation Index

| Document | Contents |
|---|---|
| [docs/README.md](docs/README.md) | Documentation guide: reading order, document map, current delivery status, branch/version conventions |
| [docs/features.md](docs/features.md) | Feature documentation: feature map, three modes, RBAC, production flow, state machine, consistency, billing, moderation, acceptance metrics |
| [docs/architecture.md](docs/architecture.md) | Architecture and technical docs: system design, modules, data, async tasks, model gateway, media chain, security, deployment, tech stack, scaling thresholds |
| [docs/plan.md](docs/plan.md) | Master plan, module boundaries, key trade-offs, 10-week schedule, acceptance metrics, roadmap |
| [docs/schema.sql](docs/schema.sql) | PostgreSQL 18 core-table DDL (36 tables + monthly audit partition + 28 RLS policies) + seed |
| [docs/api.md](docs/api.md) | `/api/v1` endpoint list, versioning policy, status codes and SSE events |
| [docs/celery-tasks.md](docs/celery-tasks.md) | Queue layout, task list, shot state machine, model-routing fallback, test gates |
| [docs/model-gateway.md](docs/model-gateway.md) | Multi-model integration, route resolution, BYOK, pricing |
| [docs/mode-config.md](docs/mode-config.md) | Three-mode capability matrix and config examples |
| [docs/architecture-review.md](docs/architecture-review.md) / [docs/architecture-review-r2.md](docs/architecture-review-r2.md) | Two architecture review records |
| [docs/architecture-readiness.md](docs/architecture-readiness.md) | Architecture readiness checklist (PoCs, scaling thresholds, CI guardrails) |
| [docs/pm-additions.md](docs/pm-additions.md) and r2–r4 | PM review additions (security, compliance, hardening) |
| [docs/scope-freeze.md](docs/scope-freeze.md) | Scope freeze and change control |
| [docs/deploy/docker.md](docs/deploy/docker.md) | Docker deployment guide (incl. MinIO / oss switching) |
| [docs/media/cinetic/](docs/media/cinetic/) | Launch film (21.5s · 1920×1080 · 30fps): Cinetic source, timeline, score and rebuild notes |
| [docs/adr/](docs/adr/) | Architecture Decision Records (queue, media gateway, data layer, frontend, observability, Cinetic motion design) |
| [docs/superpowers/plans/](docs/superpowers/plans/) | 67 executable dev tasks (master + 8 sub-plans, W1–W10) |
| [site/](site/) | Static site source (zh/en, responsive, three.js, search, 404; deployed at https://package.erik.xyz/ai-short-drama) |

## Development Tasks & Roadmap

- **Phase 1 (MVP, W1–W10)**: minimal production loop + moderation gates + AI labeling + consent records + credit ledger/holds + three-level budgets + security baseline; P0 studio workbench. Task breakdown in [docs/superpowers/plans/2026-12-25-ai-short-drama-mvp.md](docs/superpowers/plans/2026-12-25-ai-short-drama-mvp.md).
- **Phase 2**: multi-candidate generation, external review links, Lip-sync, music/SFX library, frame-level annotations, tenant BYOK / custom routing UI, payments/subscriptions, etc.
- **Phase 3**: SSO/SCIM, multi-level approvals, Open API/Webhooks, private deployment package, SLA and other enterprise capabilities.

## Version & Releases

- Versions follow **`vX.Y.Z`** (SemVer); release commits and tags use only the version string itself (e.g. `v1.0.0`, `v1.0.1`), with no suffix or extra text.
- **v1.0.0 (2026-12-25)**: planning baseline (4 PM rounds + 2 architecture rounds, model gateway, scope freeze, 67-task plan), static website (zh/en, responsive, three.js, search, 404), Docker deployment (backend image + compose + static site image + docs), project pet "Drama Sprite" and this README.
- Subsequent changes are tracked in [docs/superpowers/plans/](docs/superpowers/plans/) and release history.

## Project Pet: Drama Sprite (小剧灵)

"Drama Sprite" is a little film-set sprite wearing a clapperboard with film reels and starlight — the project's brand mascot. A dedicated copy of the pet assets lives in `assets/pet/` (the website `site/` uses the same set).

![Drama Sprite · wave](assets/pet/readme/pet-wave.svg) ![Drama Sprite · idle](assets/pet/readme/pet-idle.svg) ![Drama Sprite · think](assets/pet/readme/pet-think.svg) ![Drama Sprite · code](assets/pet/readme/pet-code.svg) ![Drama Sprite · run](assets/pet/readme/pet-run.svg) ![Drama Sprite · celebrate](assets/pet/readme/pet-celebrate.svg) ![Drama Sprite · sleep](assets/pet/readme/pet-sleep.svg)

Wave (README top / site home) · Idle (page accents) · Think (roadmap) · Code (install docs) · Run (site back-to-top, text-free) · Celebrate (milestones / releases) · Sleep (404 page)

## License

Licensed under the [Apache License 2.0](LICENSE), Copyright 2026 erikwang2013.

## Links

- Author: [Erik (艾瑞可)](https://erik.xyz)
- GitHub: [erikwang2013/ai-short-drama](https://github.com/erikwang2013/ai-short-drama)
- Website / Docs: [package.erik.xyz/ai-short-drama](https://package.erik.xyz/ai-short-drama/)
- Object storage: MinIO or [erikwang2013/oss](https://github.com/erikwang2013/oss)

![Drama Sprite celebrating](assets/pet/pet-celebrate.svg)
