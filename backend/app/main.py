from fastapi import FastAPI


def create_app() -> FastAPI:
    app = FastAPI(title="AI Short Drama API")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
