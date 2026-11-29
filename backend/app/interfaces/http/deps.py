"""FastAPI dependencies: container access and the three kinds of auth."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import Depends, Header, HTTPException, Request

from ...container import Container
from ...domain.models import Job, Worker


def container(request: Request) -> Container:
    return request.app.state.container


def _bearer(authorization: str | None, prefix: str) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Thiếu token")
    token = authorization.removeprefix("Bearer ").strip()
    if not token.startswith(prefix + "_"):
        raise HTTPException(401, "Sai loại token")
    return token


def current_worker(authorization: str | None = Header(None), c: Container = Depends(container)) -> Worker:
    return c.workers.authenticate(_bearer(authorization, "dpw"))


def current_job(authorization: str | None = Header(None), c: Container = Depends(container)) -> Job:
    return c.jobs.job_for_token(_bearer(authorization, "dpj"))


def admin(authorization: str | None = Header(None), c: Container = Depends(container)) -> str:
    if not authorization or not authorization.startswith("Bearer dpa_"):
        raise HTTPException(401, "Cần đăng nhập quản trị")
    user = c.auth.verify(authorization.removeprefix("Bearer ").strip())
    if user is None:
        raise HTTPException(401, "Phiên đăng nhập hết hạn")
    return user


def admin_write(user: str = Depends(admin), x_dp_admin: str | None = Header(None)) -> str:
    """Mutations also need a custom header (defence in depth; bearer tokens are not sent by the browser on their own)."""
    if x_dp_admin != "1":
        raise HTTPException(403, "Thiếu header X-DP-Admin")
    return user


class LoginLimiter:
    """At most `limit` attempts per IP per `window` seconds (in-process; single api replica)."""

    def __init__(self, limit: int = 8, window: float = 600):
        self.limit, self.window = limit, window
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, ip: str) -> None:
        now = time.monotonic()
        q = self.hits[ip]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            raise HTTPException(429, "Thử đăng nhập quá nhiều lần, đợi 10 phút")
        q.append(now)
