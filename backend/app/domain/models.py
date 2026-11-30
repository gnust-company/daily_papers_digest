"""Domain entities. Plain dataclasses: no framework, no I/O."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum


class EntryStatus(StrEnum):
    """Where a paper stands in one day's digest."""

    CANDIDATE = "candidate"  # fetched, waiting for a slot
    QUEUED = "queued"  # a job exists (queued or running)
    ACCEPTED = "accepted"  # catalogued for this day (new or re-run of the same day)
    REPEAT = "repeat"  # already catalogued on an earlier day: upvotes refreshed, no slot used
    REJECTED = "rejected"  # survey / excluded topic / prefilter
    FAILED = "failed"  # gave up after max attempts


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    REJECTED = "rejected"
    FAILED = "failed"
    CANCELLED = "cancelled"


ACTIVE_JOB = (JobStatus.QUEUED, JobStatus.RUNNING)


class RunStatus(StrEnum):
    RUNNING = "running"
    DONE = "done"
    ERROR = "error"


class RunTrigger(StrEnum):
    SCHEDULE = "schedule"
    CATCH_UP = "catch_up"
    BACKFILL = "backfill"
    MANUAL = "manual"


class TagStatus(StrEnum):
    APPROVED = "approved"
    PENDING = "pending"


class TagRequestKind(StrEnum):
    NEW = "new"
    RENAME = "rename"


class TagRequestStatus(StrEnum):
    OPEN = "open"
    APPROVED = "approved"
    MERGED = "merged"
    REJECTED = "rejected"


@dataclass
class Paper:
    id: str  # arXiv id
    title: str
    authors: list[str]
    upvotes: int
    published_at: date | None = None
    abstract: str = ""
    github: str | None = None
    project_page: str | None = None
    first_digest_date: date | None = None  # the day it was catalogued
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def links(self) -> dict[str, str | None]:
        return {
            "arxiv": f"https://arxiv.org/abs/{self.id}",
            "pdf": f"https://arxiv.org/pdf/{self.id}",
            "html": f"https://arxiv.org/html/{self.id}",
            "hf": f"https://huggingface.co/papers/{self.id}",
            "github": self.github,
            "project": self.project_page,
        }


@dataclass
class PaperContent:
    """What the agent writes. Immutable once stored (re-runs only refresh upvotes)."""

    paper_id: str
    main_problem: str
    main_idea: str
    animation_html: str | None
    animation_caption: str
    main_results: str
    conclusion: str
    analogy: str = ""
    runner: str | None = None
    model: str | None = None
    worker_id: int | None = None
    legacy: bool = False
    thumbnail_png: bytes | None = None
    created_at: datetime | None = None


@dataclass
class DigestEntry:
    digest_date: date
    paper_id: str
    rank: int
    upvotes: int
    status: EntryStatus = EntryStatus.CANDIDATE
    reason: str = ""
    decided_by: str = ""  # prefilter | agent | admin | system


@dataclass
class Run:
    digest_date: date
    trigger: RunTrigger
    status: RunStatus = RunStatus.RUNNING
    fetched: int = 0
    error: str = ""
    started_at: datetime | None = None
    finished_at: datetime | None = None
    id: int | None = None


@dataclass
class Job:
    digest_date: date
    paper_id: str
    status: JobStatus = JobStatus.QUEUED
    attempt: int = 1
    runner: str | None = None
    model: str | None = None
    worker_id: int | None = None
    token_hash: str | None = None
    lease_until: datetime | None = None
    error: str = ""
    created_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    id: int | None = None


@dataclass
class JobEvent:
    job_id: int
    kind: str  # log | tool | info | error
    text: str
    ts: datetime | None = None
    id: int | None = None


@dataclass
class Tag:
    name: str
    status: TagStatus = TagStatus.APPROVED
    aliases: list[str] = field(default_factory=list)
    count: int = 0
    id: int | None = None


@dataclass
class TagRequest:
    kind: TagRequestKind
    name: str  # proposed name (new) or target name (rename)
    reason: str
    tag_id: int | None = None  # the pending tag (new) or the tag to rename
    status: TagRequestStatus = TagRequestStatus.OPEN
    decision_reason: str = ""
    requested_by: str = ""  # "agent:<job id>" or "admin"
    paper_id: str | None = None
    created_at: datetime | None = None
    id: int | None = None


@dataclass
class RunnerConfig:
    enabled: bool = False
    model: str = ""
    extra_args: list[str] = field(default_factory=list)


@dataclass
class WorkerConfig:
    concurrency: int = 1
    timeout_min: int = 20
    runners: dict[str, RunnerConfig] = field(default_factory=dict)
    order: list[str] = field(default_factory=lambda: ["kimi", "claude"])


@dataclass
class RunnerReport:
    """What the worker detected locally for one CLI."""

    installed: bool
    version: str = ""
    auth_ok: bool | None = None
    detail: str = ""


@dataclass
class Worker:
    name: str
    token_hash: str
    config: WorkerConfig = field(default_factory=WorkerConfig)
    runners: dict[str, RunnerReport] = field(default_factory=dict)
    last_seen: datetime | None = None
    revoked: bool = False
    created_at: datetime | None = None
    id: int | None = None


@dataclass
class ExcludedTopic:
    name: str
    description: str


@dataclass
class AppSettings:
    daily_time: str = "10:00"
    timezone: str = "Asia/Ho_Chi_Minh"
    papers_per_day: int = 10
    min_upvotes: int = 10
    max_attempts: int = 3
    job_timeout_min: int = 20
    catch_up_days: int = 3  # on each scheduled run, also run missed days within this window
    show_repeats: bool = False  # a repeated paper also takes a slot on the new day
    prefilter_keywords: list[str] = field(
        default_factory=lambda: ["survey", "review", "landscape", "overview", "a comprehensive study"]
    )
    excluded_topics: list[ExcludedTopic] = field(default_factory=list)
    animation_max_kb: int = 300
    # The public (GitHub Pages) site only carries papers from digest days within this many days.
    # Older papers stay in the database and keep working as cache; only the static site drops them.
    public_window_days: int = 365
