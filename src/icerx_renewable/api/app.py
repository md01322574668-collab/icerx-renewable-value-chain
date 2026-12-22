"""App factory, only initializes integrations when requested."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from icerx_renewable import __version__
from icerx_renewable.compat.api import create_app as legacy_app

from .v2_routes import router


def create_app(*, mcp_enabled: bool = False) -> FastAPI:
    web = Path(__file__).resolve().parents[1] / "assets" / "web_dist"
    app = FastAPI(title="icerx Renewable Value Chain", version=__version__)
    legacy_app(app=app, dashboard_path="/legacy" if web.is_dir() else "/")
    app.include_router(router)
    if web.is_dir():
        app.mount("/workbench", StaticFiles(directory=web, html=True), name="workbench")

        @app.get("/", include_in_schema=False)
        @app.get("/research", include_in_schema=False)
        def research_entry() -> RedirectResponse:
            return RedirectResponse("/workbench/")

    if mcp_enabled:
        from icerx_renewable.mcp_server.server import mount_http

        mount_http(app)
    return app


# Uvicorn --factory recommended; no eager import-time application setup.
