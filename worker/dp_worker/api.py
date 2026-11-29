"""HTTP client for the worker endpoints (worker token)."""

from __future__ import annotations

from typing import Any

import httpx

from . import __version__


class WorkerApi:
    def __init__(self, server: str, token: str):
        self._c = httpx.Client(
            base_url=server,
            headers={"Authorization": f"Bearer {token}", "User-Agent": f"dp-worker/{__version__}"},
            timeout=30,
        )

    def heartbeat(self, runners: dict[str, dict[str, Any]]) -> dict[str, Any]:
        r = self._c.post("/api/worker/heartbeat", json={"runners": runners, "version": __version__})
        r.raise_for_status()
        return r.json()

    def claim(self) -> dict[str, Any] | None:
        r = self._c.post("/api/worker/claim")
        if r.status_code == 204:
            return None
        r.raise_for_status()
        return r.json()

    def job_heartbeat(self, job_id: int) -> str:
        r = self._c.post(f"/api/worker/jobs/{job_id}/heartbeat")
        r.raise_for_status()
        return r.json()["status"]

    def events(self, job_id: int, lines: list[tuple[str, str]]) -> None:
        if lines:
            self._c.post(f"/api/worker/jobs/{job_id}/events", json={"lines": [{"kind": k, "text": t} for k, t in lines]})

    def fail(self, job_id: int, error: str) -> None:
        self._c.post(f"/api/worker/jobs/{job_id}/fail", json={"error": error[:8000]})
