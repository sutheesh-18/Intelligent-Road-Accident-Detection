from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api.routes import accidents, alerts, auth, dashboard, detection, reports, system, videos
from .core.config import ROOT_DIR, get_settings
from .core.logging import setup_logging
from .database.seed import seed
from .database.session import SessionLocal, init_db
from .services.jobs import get_job_manager, recover_interrupted_jobs

log = logging.getLogger("app")


class SPAStaticFiles(StaticFiles):
    """Serve the built React app; unknown non-API paths fall back to index.html (client-side routing)."""

    async def get_response(self, path, scope):
        try:
            resp = await super().get_response(path, scope)
        except StarletteHTTPException as e:
            if e.status_code != 404:
                raise
            resp = None
        if resp is None or resp.status_code == 404:
            if path.startswith("api/"):
                raise StarletteHTTPException(404, "Not found")
            return await super().get_response("index.html", scope)
        return resp


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    setup_logging()
    for name in ("uploaded_videos", "accident_clips", "screenshots", "previews", "annotated", "tracking", "logs"):
        s.sub_dir(name)
    if s.AUTO_CREATE_TABLES:
        init_db()
    if s.SEED_ON_STARTUP:
        with SessionLocal() as db:
            seed(db)
    n = recover_interrupted_jobs()
    if n:
        log.warning("Marked %d interrupted job(s) as failed", n)
    if s.SECRET_KEY.startswith("dev-insecure"):
        log.warning("Using the development SECRET_KEY - set SECRET_KEY in .env before deploying")
    get_job_manager()
    log.info("Application started (env=%s)", s.APP_ENV)
    yield
    get_job_manager().shutdown()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title=s.APP_NAME, version="1.0.0", lifespan=lifespan,
                  description="Detects potential road accidents in video, estimates VISUAL severity, stores "
                              "evidence and raises alerts that require human verification.")
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins_list, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])
    for r in (auth, videos, detection, accidents, alerts, dashboard, reports, system):
        app.include_router(r.router)

    @app.exception_handler(StarletteHTTPException)
    async def http_exc(_: Request, exc: StarletteHTTPException):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def val_exc(_: Request, exc: RequestValidationError):
        msgs = [f"{'.'.join(str(x) for x in e['loc'][1:])}: {e['msg']}" for e in exc.errors()]
        return JSONResponse({"detail": "; ".join(msgs) or "Invalid request"}, status_code=422)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    dist = ROOT_DIR / "frontend" / "dist"
    if dist.exists():  # single-process deployment: serve the built SPA
        app.mount("/", SPAStaticFiles(directory=dist, html=True), name="spa")
    return app


app = create_app()
