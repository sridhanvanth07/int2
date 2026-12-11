"""Application entry point for the Interactive Bank Kiosk backend."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import install_error_handlers
from app.api.routes.documents import router as documents_router
from app.api.routes.reviews import router as reviews_router
from app.api.routes.sessions import router as sessions_router
from app.core.config import settings
from app.lifespan import application_lifespan


def create_app(*, lifespan=application_lifespan) -> FastAPI:
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    app.include_router(documents_router)
    app.include_router(reviews_router)
    app.include_router(sessions_router)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """Report that the API process is responding."""
        return {"status": "ok"}

    return app


app = create_app()
