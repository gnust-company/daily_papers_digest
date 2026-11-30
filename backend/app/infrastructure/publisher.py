"""Rebuild trigger for the public GitHub Pages site (workflow_dispatch), debounced."""

from __future__ import annotations

import logging
import threading

import httpx

log = logging.getLogger(__name__)


class NullPublisher:
    def request(self, reason: str) -> None:
        log.info("site rebuild not configured (PAGES_DISPATCH_TOKEN unset): %s", reason)


class GitHubPagesPublisher:
    """POST /repos/{repo}/actions/workflows/{workflow}/dispatches after `delay` seconds of quiet.

    A catch-up or backfill closes several days within seconds; they collapse into one build.
    workflow_dispatch (not repository_dispatch) because of actions/deploy-pages#383.
    """

    def __init__(self, token: str, repo: str, workflow: str, ref: str = "main", delay: float = 90.0):
        self._token, self._repo, self._workflow, self._ref, self._delay = token, repo, workflow, ref, delay
        self._timer: threading.Timer | None = None
        self._reasons: list[str] = []
        self._lock = threading.Lock()

    def request(self, reason: str) -> None:
        with self._lock:
            self._reasons.append(reason)
            if self._timer:
                self._timer.cancel()
            self._timer = threading.Timer(self._delay, self._fire)
            self._timer.daemon = True
            self._timer.start()

    def _fire(self) -> None:
        with self._lock:
            reasons, self._reasons, self._timer = self._reasons, [], None
        self.dispatch("; ".join(reasons)[:200])

    def dispatch(self, reason: str) -> bool:
        url = f"https://api.github.com/repos/{self._repo}/actions/workflows/{self._workflow}/dispatches"
        try:
            r = httpx.post(
                url,
                json={"ref": self._ref, "inputs": {"reason": reason}},
                headers={
                    "Authorization": f"Bearer {self._token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
                timeout=20,
            )
            if r.status_code == 204:
                log.info("requested Pages rebuild: %s", reason)
                return True
            log.warning("Pages rebuild request failed: %s %s", r.status_code, r.text[:200])
        except httpx.HTTPError as e:
            log.warning("Pages rebuild request failed: %s", e)
        return False
