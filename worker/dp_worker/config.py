"""Worker settings from the environment. Everything else is configured in the Admin UI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


class MissingToken(RuntimeError):
    pass


@dataclass(frozen=True)
class WorkerEnv:
    server: str
    token: str
    work_dir: Path
    keep_failed: bool

    @classmethod
    def load(cls) -> WorkerEnv:
        server = os.environ.get("DP_SERVER", "").rstrip("/")
        token = os.environ.get("DP_WORKER_TOKEN", "")
        if not server or not token.startswith("dpw_"):
            raise MissingToken("Cần đặt DP_SERVER và DP_WORKER_TOKEN (tạo trong Admin → Workers → Thêm worker).")
        work = Path(os.environ.get("DP_WORK_DIR", Path.home() / ".cache" / "dp-worker" / "jobs"))
        return cls(server, token, work, os.environ.get("DP_KEEP_FAILED", "") == "1")
