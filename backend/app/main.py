from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import auth_routes, graph, insights, prs, repos
from .config import settings


def create_app() -> FastAPI:
    app = FastAPI(title="Code Atlas", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(auth_routes.router, prefix="/api/auth", tags=["auth"])
    app.include_router(repos.router, prefix="/api/repos", tags=["repos"])
    app.include_router(graph.router, prefix="/api/repos", tags=["graph"])
    app.include_router(prs.router, prefix="/api/repos", tags=["prs"])
    app.include_router(insights.router, prefix="/api/repos", tags=["insights"])

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True}

    return app


app = create_app()
