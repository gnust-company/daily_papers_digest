"""Runner adapter: everything CLI-specific lives behind this interface."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class Report:
    installed: bool
    version: str = ""
    auth_ok: bool | None = None
    detail: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


LogLine = tuple[str, str]  # (kind, text): kind ∈ log | tool | info | error | ok


class Runner(ABC):
    name: str
    binary: str
    login_hint: str

    def path(self) -> str | None:
        return shutil.which(self.binary)

    def version(self) -> str:
        try:
            out = subprocess.run([self.binary, "--version"], capture_output=True, text=True, timeout=20)
            return (out.stdout or out.stderr).strip().splitlines()[0][:80]
        except (OSError, subprocess.SubprocessError, IndexError):
            return ""

    def report(self, check_auth: bool = True) -> Report:
        if not self.path():
            return Report(installed=False, detail=f"Không thấy `{self.binary}` trên PATH")
        rep = Report(installed=True, version=self.version())
        if check_auth:
            rep.auth_ok, rep.detail = self.auth_status()
        return rep

    @abstractmethod
    def auth_status(self) -> tuple[bool | None, str]: ...

    @abstractmethod
    def command(self, prompt: str, model: str, extra_args: list[str]) -> list[str]: ...

    def prepare(self, workspace: Path) -> None:
        """Hook for CLI-specific files in the job workspace (e.g. CLAUDE.md)."""

    def env(self) -> dict[str, str]:
        return {}

    @abstractmethod
    def parse(self, line: str) -> list[LogLine]: ...

    # helpers ----------------------------------------------------------------

    @staticmethod
    def _json(line: str) -> dict | None:
        try:
            obj = json.loads(line)
        except ValueError:
            return None
        return obj if isinstance(obj, dict) else None

    @staticmethod
    def _short(text: str, n: int = 600) -> str:
        text = " ".join(str(text).split())
        return text if len(text) <= n else text[: n - 1] + "…"

    @staticmethod
    def _home() -> Path:
        return Path(os.environ.get("HOME", str(Path.home())))
