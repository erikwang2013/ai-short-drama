[简体中文](README.md) | English

# AI Short Drama Production System

![Project pet: Drama Sprite](assets/pet/pet-wave.svg)

**One production core + three workbench skins**: turn stories/scripts into structured shots, bind characters, scenes, props, costumes and other assets, then generate keyframes, videos, voice-over and subtitles through an async pipeline and compose/export the final cut — with human review, versioning, batch reruns, cost governance and multi-tenant collaboration.

[Erik (艾瑞可)](https://erik.xyz) · [Website / Docs](https://package.erik.xyz/ai-short-drama/) · [GitHub](https://github.com/erikwang2013/ai-short-drama) · [Docker Deployment](docs/deploy/docker.md) · [License Apache-2.0](LICENSE) · [Development branch dev](https://github.com/erikwang2013/ai-short-drama/tree/dev)

## Project Overview

The core of this system is not "AI video generation" — it is a **short-drama production state management system**:

- **The structured Shot is the aggregate root**: shot size, camera angle, camera movement, action, dialogue, emotion, duration, asset bindings and continuity anchors are all persisted and driven by a state machine.
- **Asset library guarantees consistency**: characters / scenes / props / costumes / styles share `asset + asset_version`; four layers of protection — reference-image injection, axis/blocking constraints, post-generation rule checks and human review.
- **State machine + task queue make everything rerunnable**: any shot and any stage can be rerun individually or in batch; every provider call is recorded in `generation_attempt`, so failures are traceable.
- **Review & versions make output deliverable**: review queue, version snapshots and restore, staged FFmpeg composition/export, explicit + implicit AI labeling.
- **Multi-tenancy & billing serve three customer types**: one core configured into three modes and billing models via `plan + tenant.settings`.
- **Model gateway isolates providers**: `provider → provider_model → model_route → model_price`, fully DB-driven — multi-model onboarding, purpose-based routing, transient fallback, tenant BYOK.
- **Security by default**: PostgreSQL RLS + object-level authorization, upload scanning, moderation gates, consent records, credit holds, immutable audit trail, SSRF/sandbox protections.

Current version **v1.1.0**: on top of the docs, Docker deployment and launch-film baseline, the first backend production-core milestone is delivered — PostgreSQL 18 baseline migration & RLS, auth/tenant/RBAC/entitlements, API conventions & security headers, audit & soft delete, CI architecture guardrails, model gateway (adapters, encrypted credentials, routing, calls with direct billing, model catalog & seed), projects/episodes/script structuring & confirmation, storyboard table (optimistic locking, reorder, duplicate, batch update, dialogue lines, storyboard generation with episode fan-out, preflight), and upload presigning & scanning (ClamAV, EXIF stripping, media moderation). Development docs, tasks, planning, ADRs and static website source live on the [dev branch](https://github.com/erikwang2013/ai-short-drama/tree/dev).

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

More design docs: [docs/README.md](docs/README.md) (documentation guide), [docs/architecture.md](docs/architecture.md), [docs/features.md](docs/features.md) and [docs/deploy/docker.md](docs/deploy/docker.md); development planning and design docs (master plan, DDL, API, model gateway, architecture reviews, ADRs, task plans) are on the [dev branch docs/](https://github.com/erikwang2013/ai-short-drama/tree/dev/docs).

## Project Structure

```text
ai-short-drama/
├── README.md / README.en.md     # Chinese / English README
├── assets/pet/                  # Project pet "Drama Sprite" assets (7 forms, SVG)
├── backend/                     # Python 3.12 + FastAPI backend (modular monolith)
│   ├── app/
│   │   ├── main.py              # FastAPI entry (/healthz + /api/v1 business routes)
│   │   ├── core/                # Config, DB/RLS context, security, rate limiting, middleware, storage, events, audit, soft delete
│   │   ├── modules/v1/          # API v1 business modules: auth/tenant/project/script/storyboard/asset/moderation/generation/...
│   │   ├── providers/           # ProviderAdapter protocol/registry/SSRF-safe HTTP client/mock & real adapter stubs
│   │   └── workers/             # Celery app (JSON-only, acks_late, queue routing) and tasks
│   ├── tests/                   # unit / integration / architecture
│   ├── alembic/                 # DB migrations (baseline 0001 + 0002 invite lookup function)
│   ├── scripts/                 # seed_models.py / export_openapi.py / importlinter_contracts.py
│   ├── pyproject.toml           # dependency manifest (uv.lock is local-only)
│   └── Dockerfile               # Backend image (non-root, ffmpeg + CJK fonts + libmagic)
├── deploy/
│   ├── compose/                 # docker-compose.yml + test override + .env.example
│   ├── nginx/                   # Media gateway secure_link config
│   └── scripts/                 # deploy.sh and ops scripts
├── docs/
│   ├── README.md                # Documentation guide
│   ├── features.md              # Feature documentation
│   ├── architecture.md          # Architecture and technical documentation
│   ├── deploy/docker.md         # Docker deployment guide
│   ├── openapi.json             # OpenAPI snapshot (generated by scripts/export_openapi.py)
│   ├── media/cinetic/           # Launch film source, storyboard and output
│   └── assets/                  # Architecture / pipeline diagrams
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

# 3. Build and start the full stack (PostgreSQL 18 + PgBouncer + RabbitMQ + Redis + MinIO + ClamAV + API + Worker(s) + Beat + nginx)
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

Initialize the database and default model catalog on first deployment (delivered in W1–W2):

```bash
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env run --rm api uv run alembic upgrade head
docker compose -f deploy/compose/docker-compose.yml --env-file deploy/compose/.env run --rm api uv run python scripts/seed_models.py
```

### Local Development

```bash
cd backend && uv sync && uv run alembic upgrade head && uv run pytest -q && uv run uvicorn app.main:app --reload
cd frontend && pnpm install && pnpm dev   # planned (from W1 task FE1)
```

### Object Storage & Build Acceleration

- Object storage defaults to MinIO; to use the self-developed distributed object storage [erikwang2013/oss](https://github.com/erikwang2013/oss) (S3-compatible), set `S3_ENDPOINT / S3_ACCESS_KEY / S3_SECRET_KEY / S3_BUCKET` — no business code changes needed.
- Slow builds in some networks: set `PYPI_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` in `.env` and configure a Docker registry mirror; `uv.lock` is not committed (kept local) and dependencies are resolved from `pyproject.toml` at build time.

Full deployment guide, environment variable table, backup/restore and troubleshooting: [docs/deploy/docker.md](docs/deploy/docker.md).

## Usage (Production Workflow)

1. **Create project / import script**: create a project and episode, import the raw script.
2. **Structure confirmation**: async LLM extracts scenes, characters, actions and dialogue → human confirms to create scenes.
3. **Storyboard**: generate shots per scene (never the whole episode in one shot), edit / reorder / duplicate / lock manually.
4. **Asset binding**: bind character / scene / prop / costume assets + reference images + consent records to shots.
5. **Generation**: confirm cost estimate → keyframes → video (two-phase) → TTS (per dialogue line); moderation gates throughout and rerunnable on failure.
6. **Continuity / Review**: rule checks → review queue (approve / reject / request changes) → version compare and restore.
7. **Compose & Export**: staged FFmpeg composition (9:16 default, subtitles, loudness normalization, explicit AI watermark + implicit metadata) → download the final cut.

The API follows `/api/v1` (`v1` accepts additive changes only, breaking changes open `/api/v2`, responses carry `X-API-Version: v1`); per-mode checkpoints, permissions and quotas are configured via `plan.features` + `tenant.settings`.

## Documentation Index

| Document | Contents |
|---|---|
| [docs/README.md](docs/README.md) | Documentation guide: reading order, document map, current delivery status, branch/version conventions |
| [docs/features.md](docs/features.md) | Feature documentation: feature map, three modes, RBAC, production flow, state machine, consistency, billing, moderation, acceptance metrics |
| [docs/architecture.md](docs/architecture.md) | Architecture and technical docs: system design, modules, data, async tasks, model gateway, media chain, security, deployment, tech stack, scaling thresholds |
| [docs/deploy/docker.md](docs/deploy/docker.md) | Docker deployment guide (incl. MinIO / oss switching) |
| [docs/media/cinetic/](docs/media/cinetic/) | Launch film (21.5s · 1920×1080 · 30fps): Cinetic source, storyboard, score and rebuild notes |
| [dev branch](https://github.com/erikwang2013/ai-short-drama/tree/dev) | Development docs and tasks plus the static website source `site/`: master plan, DDL, API, model gateway, architecture reviews, PM additions, ADRs and task plans |

## Version & Releases

- Versions follow **`vX.Y.Z`** (SemVer); release commits and tags use only the version string itself (e.g. `v1.0.5`), with no suffix or extra text.
- **v1.1.0 (2026-12-26)**: first backend production-core milestone (F1–F12 / M1–M6 / P1–P7 / A1–A2): database baseline migration & RLS, auth/tenant/RBAC/entitlements, API conventions & security headers, audit & soft delete, CI guardrails, model gateway with catalog/seed, project/episode/script structuring & confirmation, scene/shot storyboard table (optimistic locking, reorder, duplicate, batch update, dialogue lines, storyboard generation, preflight), upload presigning & scanning (ClamAV, EXIF stripping, media moderation); docs, env docs and `docs/openapi.json` updated.
- **v1.0.13 (2026-12-25)**: removed `site/` static website and site deployment config from `main` (kept on the `dev` branch).
- **v1.0.12 (2026-12-25)**: added detailed installation and usage instructions to README (zh/en).
- **v1.0.5 (2026-12-25)**: added an independent English README and language switcher links.
- **v1.0.4 (2026-12-25)**: project pets arranged in a horizontal row with 64px README assets.
- **v1.0.3 (2026-12-25)**: removed development tasks and planning docs from `main` (moved to `dev` branch); synced README and site copy.
- **v1.0.2 (2026-12-25)**: added Apache-2.0 license (LICENSE, README, site license info).
- **v1.0.1 (2026-12-25)**: moved the multi-form project pet section to the end of README.
- **v1.0.0 (2026-12-25)**: initial release (product plan, static website, Docker deployment, project pet, README, backend scaffold).

## Project Pet: Drama Sprite (小剧灵)

"Drama Sprite" is a little film-set sprite wearing a clapperboard with film reels and starlight — the project's brand mascot. A dedicated copy of the pet assets lives in `assets/pet/` (the website uses the same set).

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
