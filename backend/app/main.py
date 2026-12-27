# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
import logging

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core._signature import marker as _integrity_marker
from app.core.entitlements import tenant_api_rpm
from app.core.errors import (
    AppError,
    app_error_handler,
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.core.middleware import (
    ApiRateLimitMiddleware,
    BodySizeLimitMiddleware,
    RequestIdMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.security import decode_token
from app.modules.v1.asset.router import router as asset_router
from app.modules.v1.auth.router import router as auth_router
from app.modules.v1.billing.router import router as billing_router
from app.modules.v1.generation.admin_router import router as generation_admin_router
from app.modules.v1.generation.route_router import router as generation_route_router
from app.modules.v1.moderation.router import router as moderation_router
from app.modules.v1.project.episode_router import router as episode_router
from app.modules.v1.project.router import router as project_router
from app.modules.v1.render.export_router import router as render_export_router
from app.modules.v1.render.overlay_router import router as render_overlay_router
from app.modules.v1.script.router import router as script_router
from app.modules.v1.storyboard.router import router as storyboard_router
from app.modules.v1.system.router import router as system_router
from app.modules.v1.tenant.model_router import router as tenant_model_router
from app.modules.v1.tenant.router import router as tenant_router

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(title="AI Short Drama API", version="1.3.5")
    app.state.integrity = _integrity_marker()
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
    # add_middleware is LIFO: the last added middleware runs outermost.
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        ApiRateLimitMiddleware,
        tenant_limit_lookup=tenant_api_rpm,
        token_decoder=decode_token,
    )
    app.add_middleware(RequestIdMiddleware)
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(tenant_router, prefix="/api/v1")
    app.include_router(tenant_model_router, prefix="/api/v1")
    app.include_router(generation_route_router, prefix="/api/v1")
    app.include_router(generation_admin_router, prefix="/api/v1")
    app.include_router(project_router, prefix="/api/v1")
    app.include_router(episode_router, prefix="/api/v1")
    app.include_router(storyboard_router, prefix="/api/v1")
    app.include_router(script_router, prefix="/api/v1")
    app.include_router(moderation_router, prefix="/api/v1")
    app.include_router(asset_router, prefix="/api/v1")
    app.include_router(billing_router, prefix="/api/v1")
    app.include_router(render_overlay_router, prefix="/api/v1")
    app.include_router(render_export_router, prefix="/api/v1")
    app.include_router(system_router, prefix="/api/v1")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    def readyz() -> JSONResponse:
        try:
            # Imported lazily so unit-test collection does not require full Settings env.
            from app.core.db import SessionLocal

            with SessionLocal() as session:
                session.execute(text("SELECT 1"))
        except Exception as exc:
            logger.warning("readiness check failed: %s", exc)
            return JSONResponse(status_code=503, content={"status": "unavailable"})
        return JSONResponse(status_code=200, content={"status": "ok"})

    return app


app = create_app()
