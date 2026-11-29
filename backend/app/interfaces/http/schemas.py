"""Request/response models of the HTTP API."""

from __future__ import annotations

import base64
import binascii
from datetime import date

from pydantic import BaseModel, Field, field_validator

from ...domain.models import RunnerConfig, RunnerReport, Worker, WorkerConfig
from ...domain.submission import Submission

# ------------------------------------------------------------------ worker


class RunnerReportIn(BaseModel):
    installed: bool
    version: str = ""
    auth_ok: bool | None = None
    detail: str = ""

    def to_domain(self) -> RunnerReport:
        return RunnerReport(**self.model_dump())


class HeartbeatIn(BaseModel):
    runners: dict[str, RunnerReportIn] = {}
    version: str = ""


class LogLine(BaseModel):
    kind: str = "log"
    text: str


class EventsIn(BaseModel):
    lines: list[LogLine] = Field(default_factory=list, max_length=500)


class FailIn(BaseModel):
    error: str = Field(max_length=8000)


# --------------------------------------------------------------------- dp


class SubmissionIn(BaseModel):
    main_problem: str = ""
    main_idea: str = ""
    analogy: str = ""
    animation_html: str = ""
    animation_caption: str = ""
    main_results: str = ""
    conclusion: str = ""
    tags: list[str] = []
    thumbnail_png_b64: str | None = None

    def to_domain(self) -> Submission:
        thumb = None
        if self.thumbnail_png_b64:
            try:
                thumb = base64.b64decode(self.thumbnail_png_b64, validate=True)
            except binascii.Error:
                thumb = None
            if thumb and (len(thumb) > 600_000 or not thumb.startswith(b"\x89PNG")):
                thumb = None
        data = self.model_dump(exclude={"thumbnail_png_b64"})
        return Submission(**data, thumbnail_png=thumb)


class RejectIn(BaseModel):
    reason: str


class TagProposeIn(BaseModel):
    name: str
    reason: str


class TagRenameIn(BaseModel):
    current: str
    new_name: str
    reason: str


# ------------------------------------------------------------------ admin


class LoginIn(BaseModel):
    password: str


class BackfillIn(BaseModel):
    dates: list[date] | None = None
    start: date | None = None
    end: date | None = None


class WorkerCreateIn(BaseModel):
    name: str


class RunnerConfigIn(BaseModel):
    enabled: bool = False
    model: str = ""
    extra_args: list[str] = []


class WorkerConfigIn(BaseModel):
    concurrency: int = 1
    timeout_min: int = 20
    runners: dict[str, RunnerConfigIn] = {}
    order: list[str] = ["kimi", "claude"]

    @field_validator("order")
    @classmethod
    def _dedupe(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))

    def to_domain(self) -> WorkerConfig:
        return WorkerConfig(
            concurrency=self.concurrency,
            timeout_min=self.timeout_min,
            runners={k: RunnerConfig(**r.model_dump()) for k, r in self.runners.items()},
            order=self.order,
        )


class TagDecisionIn(BaseModel):
    action: str
    reason: str = ""
    target: str | None = None


def worker_out(w: Worker) -> dict:
    """Never expose token_hash."""
    from dataclasses import asdict

    return {
        "id": w.id,
        "name": w.name,
        "config": asdict(w.config),
        "runners": {k: asdict(v) for k, v in w.runners.items()},
        "last_seen": w.last_seen.isoformat() if w.last_seen else None,
        "revoked": w.revoked,
        "created_at": w.created_at.isoformat() if w.created_at else None,
    }
