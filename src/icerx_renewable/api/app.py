"""App factory, only initializes integrations when requested."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles

from renewable_api import create_app as legacy_app

from .v2_routes import router


def create_app(*, mcp_enabled: bool = False) -> FastAPI:
    app: FastAPI = legacy_app()  # type: ignore[no-untyped-call]
    app.title = "icerx Renewable Value Chain"
    app.version = "3.0.0"
    app.include_router(router)
    web = Path(__file__).resolve().parents[1] / "assets" / "web_dist"
    if web.is_dir():
        # New entrypoint routes to the modern UI; the legacy module/command
        # and its original root route are still available as V1.
        legacy_root = next((r for r in app.router.routes if isinstance(r, APIRoute) and r.path == "/"), None)
        if legacy_root is not None:
            app.router.routes.remove(legacy_root)
            app.add_api_route("/legacy", legacy_root.endpoint, methods=["GET"], include_in_schema=False)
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
