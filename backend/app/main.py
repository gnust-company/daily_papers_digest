"""ASGI entry point: `uvicorn app.main:app`."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from . import config as cfg
from .container import Container, build
from .domain.errors import DomainError, ValidationFailed
from .infrastructure.scheduler import Scheduler
from .interfaces.http.routes import admin_api, job, public, worker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def create_app(container: Container | None = None, start_scheduler: bool | None = None) -> FastAPI:
    conf = container.config if container else cfg.load()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        c = container or build(conf)
        app.state.container = c
        c.auth.ensure_admin(conf.admin_password)
        sched = None
        if conf.run_scheduler if start_scheduler is None else start_scheduler:
            sched = Scheduler(c.digest, c.jobs)
            sched.start(c.settings.get())
        app.state.scheduler = sched
        yield
        if sched:
            sched.shutdown()

    app = FastAPI(title="Daily Papers API", version="2.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
    if conf.cors_list:
        # The public site only reads (simple GETs). Admin and worker calls never come from another
        # origin: no methods/headers beyond GET are allowed, so a page on that origin cannot send
        # an Authorization header to the admin API even if it had a token.
        app.add_middleware(CORSMiddleware, allow_origins=conf.cors_list, allow_methods=["GET"], max_age=3600)

    @app.exception_handler(DomainError)
    async def domain_error(_: Request, exc: DomainError) -> JSONResponse:
        body: dict = {"detail": str(exc)}
        if isinstance(exc, ValidationFailed):
            body["problems"] = exc.problems
        return JSONResponse(body, status_code=exc.status)

    for router in (public, worker, job):
        app.include_router(router)
    if conf.admin_enabled:
        app.include_router(admin_api)
    return app


app = create_app()
