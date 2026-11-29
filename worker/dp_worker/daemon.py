"""
The worker daemon: heartbeat → claim → run the CLI in a fresh workspace → stream logs.
Results never come from parsing CLI output: the agent calls `dp submit` / `dp reject` itself.
"""

from __future__ import annotations

import logging
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

import httpx

from .api import WorkerApi
from .config import WorkerEnv
from .runners import RUNNERS
from . import workspace

log = logging.getLogger("dp-worker")

HEARTBEAT_S = 15
CLAIM_IDLE_S = 20
AUTH_RECHECK_S = 6 * 3600
GRACE_AFTER_DONE_S = 45


class Daemon:
    def __init__(self, env: WorkerEnv):
        self.env = env
        self.api = WorkerApi(env.server, env.token)
        self.config: dict[str, Any] = {"concurrency": 1}
        self.reports: dict[str, dict] = {}
        self._auth_checked = 0.0
        self._running: dict[int, threading.Thread] = {}
        self._stop = threading.Event()

    # ---------------------------------------------------------------- loop

    def run_forever(self) -> None:
        self.env.work_dir.mkdir(parents=True, exist_ok=True)
        signal.signal(signal.SIGTERM, lambda *_: self._stop.set())
        self.refresh_reports(force=True)
        self.beat()
        threading.Thread(target=self._heartbeat_loop, daemon=True).start()
        log.info("worker sẵn sàng · server %s", self.env.server)
        while not self._stop.is_set():
            self._running = {k: t for k, t in self._running.items() if t.is_alive()}
            if len(self._running) >= int(self.config.get("concurrency", 1)):
                self._stop.wait(2)
                continue
            try:
                claim = self.api.claim()
            except httpx.HTTPError as exc:
                log.warning("claim lỗi: %s", exc)
                self._stop.wait(CLAIM_IDLE_S)
                continue
            if claim is None:
                self._stop.wait(CLAIM_IDLE_S)
                continue
            t = threading.Thread(target=self.run_job, args=(claim,), daemon=True)
            self._running[claim["job_id"]] = t
            t.start()

    def _heartbeat_loop(self) -> None:
        while not self._stop.wait(HEARTBEAT_S):
            if time.monotonic() - self._auth_checked > AUTH_RECHECK_S:
                self.refresh_reports(force=True)
            self.beat()

    def beat(self) -> None:
        try:
            self.config = self.api.heartbeat(self.reports)["config"]
        except httpx.HTTPError as exc:
            log.warning("heartbeat lỗi: %s", exc)

    def refresh_reports(self, force: bool = False) -> None:
        self.reports = {name: r.report(check_auth=force).as_dict() for name, r in RUNNERS.items()}
        self._auth_checked = time.monotonic()
        for name, rep in self.reports.items():
            log.info("runner %s: %s", name, rep)

    # ----------------------------------------------------------------- job

    def run_job(self, claim: dict[str, Any]) -> None:
        job_id = claim["job_id"]
        runner = RUNNERS[claim["runner"]]
        events: deque[tuple[str, str]] = deque()
        tail: deque[str] = deque(maxlen=25)
        events.append(("info", f"Chuẩn bị workspace cho {claim['paper']['id']}"))
        ws: Path | None = None
        try:
            ws, source = workspace.prepare(self.env.work_dir, claim)
            runner.prepare(ws)
            events.append(("info", f"Đã tải toàn văn ({source}); chạy {runner.name}"))
        except Exception as exc:  # network / arXiv problem: let the server retry later
            self.api.events(job_id, list(events))
            self.api.fail(job_id, f"Không chuẩn bị được workspace: {exc}")
            return

        env = {
            **os.environ,
            **runner.env(),
            "DP_SERVER": self.env.server,
            "DP_JOB_TOKEN": claim["token"],
            "DP_WORKSPACE": str(ws),
            "TMPDIR": str(ws / "tmp"),
            "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ.get('PATH', '')}",
        }
        env.pop("DP_WORKER_TOKEN", None)  # the agent only ever sees its job token
        cmd = runner.command(claim["prompt"], claim.get("model") or "", claim.get("extra_args") or [])
        proc = subprocess.Popen(
            cmd, cwd=ws, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, start_new_session=True
        )

        def read() -> None:
            assert proc.stdout is not None
            for line in proc.stdout:
                tail.append(line.rstrip()[:500])
                events.extend(runner.parse(line))

        reader = threading.Thread(target=read, daemon=True)
        reader.start()

        deadline = time.monotonic() + int(claim.get("timeout_min", 20)) * 60
        done_at: float | None = None
        status = "running"
        while proc.poll() is None:
            time.sleep(2)
            self._flush(job_id, events)
            try:
                status = self.api.job_heartbeat(job_id)
            except httpx.HTTPError:
                pass
            if status != "running" and done_at is None:
                done_at = time.monotonic()  # submitted/rejected/cancelled: give the CLI a moment to exit
            if done_at and time.monotonic() - done_at > GRACE_AFTER_DONE_S:
                self._kill(proc)
            if time.monotonic() > deadline:
                events.append(("error", f"Quá thời gian {claim.get('timeout_min')} phút, dừng CLI"))
                self._kill(proc)
        reader.join(timeout=5)
        self._flush(job_id, events)

        try:
            status = self.api.job_heartbeat(job_id)
        except httpx.HTTPError:
            status = "unknown"
        if status == "running":
            msg = f"{runner.name} thoát (mã {proc.returncode}) mà chưa `dp submit` hay `dp reject`.\n" + "\n".join(tail)
            self.api.fail(job_id, msg)
            log.warning("job %s thất bại", job_id)
            if self.env.keep_failed:
                return
        else:
            log.info("job %s: %s", job_id, status)
        if ws:
            shutil.rmtree(ws, ignore_errors=True)

    def _flush(self, job_id: int, events: deque[tuple[str, str]]) -> None:
        batch = []
        while events and len(batch) < 200:
            batch.append(events.popleft())
        if batch:
            try:
                self.api.events(job_id, batch)
            except httpx.HTTPError:
                events.extendleft(reversed(batch))

    @staticmethod
    def _kill(proc: subprocess.Popen) -> None:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=10)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
