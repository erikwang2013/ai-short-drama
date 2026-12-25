from fastapi import FastAPI

from app.core.errors import AppError, app_error_handler
from app.modules.v1.auth.router import router as auth_router
from app.modules.v1.tenant.router import router as tenant_router


def create_app() -> FastAPI:
    app = FastAPI(title="AI Short Drama API")
    app.add_exception_handler(AppError, app_error_handler)
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(tenant_router, prefix="/api/v1")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
