"""Postgres implementations of the domain ports (SQLAlchemy 2.0, sync sessions)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict
from datetime import date, datetime
from typing import Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from ...domain import rules
from ...domain.models import (
    ACTIVE_JOB,
    AppSettings,
    DigestEntry,
    EntryStatus,
    ExcludedTopic,
    Job,
    JobEvent,
    JobStatus,
    Paper,
    PaperContent,
    Run,
    RunnerConfig,
    RunnerReport,
    RunStatus,
    RunTrigger,
    Tag,
    TagRequest,
    TagRequestKind,
    TagRequestStatus,
    TagStatus,
    Worker,
    WorkerConfig,
)
from .search import SqlSearchIndex
from .tables import (
    DigestEntryRow,
    JobEventRow,
    JobRow,
    PaperContentRow,
    PaperRow,
    PaperTagRow,
    RunRow,
    SettingRow,
    TagAliasRow,
    TagRequestRow,
    TagRow,
    UserRow,
    WorkerRow,
)

# ----------------------------------------------------------------- mappers


def _paper(r: PaperRow) -> Paper:
    return Paper(
        id=r.id,
        title=r.title,
        authors=list(r.authors or []),
        upvotes=r.upvotes,
        published_at=r.published_at,
        abstract=r.abstract or "",
        github=r.github,
        project_page=r.project_page,
        first_digest_date=r.first_digest_date,
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


def _entry(r: DigestEntryRow) -> DigestEntry:
    return DigestEntry(r.digest_date, r.paper_id, r.rank, r.upvotes, EntryStatus(r.status), r.reason, r.decided_by)


def _run(r: RunRow) -> Run:
    return Run(
        r.digest_date, RunTrigger(r.trigger), RunStatus(r.status), r.fetched, r.error, r.started_at, r.finished_at, r.id
    )


def _job(r: JobRow) -> Job:
    return Job(
        digest_date=r.digest_date,
        paper_id=r.paper_id,
        status=JobStatus(r.status),
        attempt=r.attempt,
        runner=r.runner,
        model=r.model,
        worker_id=r.worker_id,
        token_hash=r.token_hash,
        lease_until=r.lease_until,
        error=r.error or "",
        created_at=r.created_at,
        started_at=r.started_at,
        finished_at=r.finished_at,
        id=r.id,
    )


def worker_config_from(d: dict[str, Any] | None) -> WorkerConfig:
    d = d or {}
    return WorkerConfig(
        concurrency=int(d.get("concurrency", 1)),
        timeout_min=int(d.get("timeout_min", 20)),
        runners={k: RunnerConfig(**v) for k, v in (d.get("runners") or {}).items()},
        order=list(d.get("order") or ["kimi", "claude"]),
    )


def _worker(r: WorkerRow) -> Worker:
    return Worker(
        name=r.name,
        token_hash=r.token_hash,
        config=worker_config_from(r.config),
        runners={k: RunnerReport(**v) for k, v in (r.runners or {}).items()},
        last_seen=r.last_seen,
        revoked=r.revoked,
        created_at=r.created_at,
        id=r.id,
    )


def _request(r: TagRequestRow) -> TagRequest:
    return TagRequest(
        kind=TagRequestKind(r.kind),
        name=r.name,
        reason=r.reason,
        tag_id=r.tag_id,
        status=TagRequestStatus(r.status),
        decision_reason=r.decision_reason or "",
        requested_by=r.requested_by or "",
        paper_id=r.paper_id,
        created_at=r.created_at,
        id=r.id,
    )


# ------------------------------------------------------------ repositories


class SqlPaperRepo:
    def __init__(self, s: Session):
        self.s = s

    def get(self, paper_id: str) -> Paper | None:
        r = self.s.get(PaperRow, paper_id)
        return _paper(r) if r else None

    def find_by_title(self, title_norm: str) -> Paper | None:
        if not title_norm:
            return None
        r = self.s.scalars(select(PaperRow).where(PaperRow.title_norm == title_norm).limit(1)).first()
        return _paper(r) if r else None

    def add(self, p: Paper) -> None:
        self.s.add(
            PaperRow(
                id=p.id,
                title=p.title,
                title_norm=rules.normalize_title(p.title),
                authors=p.authors,
                published_at=p.published_at,
                abstract=p.abstract,
                github=p.github,
                project_page=p.project_page,
                upvotes=p.upvotes,
                first_digest_date=p.first_digest_date,
            )
        )
        self.s.flush()

    def save(self, p: Paper) -> None:
        r = self.s.get(PaperRow, p.id)
        assert r is not None
        r.upvotes, r.github, r.project_page, r.abstract = p.upvotes, p.github, p.project_page, p.abstract
        r.first_digest_date = p.first_digest_date
        self.s.flush()

    def has_content(self, paper_ids: Sequence[str]) -> set[str]:
        if not paper_ids:
            return set()
        return set(self.s.scalars(select(PaperContentRow.paper_id).where(PaperContentRow.paper_id.in_(paper_ids))))

    def get_content(self, paper_id: str) -> PaperContent | None:
        r = self.s.get(PaperContentRow, paper_id)
        if r is None:
            return None
        return PaperContent(
            paper_id=r.paper_id,
            main_problem=r.main_problem,
            main_idea=r.main_idea,
            animation_html=r.animation_html,
            animation_caption=r.animation_caption,
            main_results=r.main_results,
            conclusion=r.conclusion,
            analogy=r.analogy,
            runner=r.runner,
            model=r.model,
            worker_id=r.worker_id,
            legacy=r.legacy,
            thumbnail_png=r.thumbnail_png,
            created_at=r.created_at,
        )

    def add_content(self, c: PaperContent) -> None:
        self.s.add(
            PaperContentRow(
                paper_id=c.paper_id,
                main_problem=c.main_problem,
                main_idea=c.main_idea,
                analogy=c.analogy,
                animation_html=c.animation_html,
                animation_caption=c.animation_caption,
                main_results=c.main_results,
                conclusion=c.conclusion,
                thumbnail_png=c.thumbnail_png,
                runner=c.runner,
                model=c.model,
                worker_id=c.worker_id,
                legacy=c.legacy,
            )
        )
        self.s.flush()


class SqlDigestRepo:
    def __init__(self, s: Session):
        self.s = s

    def entries(self, day: date) -> list[DigestEntry]:
        rows = self.s.scalars(
            select(DigestEntryRow).where(DigestEntryRow.digest_date == day).order_by(DigestEntryRow.rank)
        )
        return [_entry(r) for r in rows]

    def get(self, day: date, paper_id: str) -> DigestEntry | None:
        r = self.s.get(DigestEntryRow, (day, paper_id))
        return _entry(r) if r else None

    def save(self, e: DigestEntry) -> None:
        r = self.s.get(DigestEntryRow, (e.digest_date, e.paper_id))
        if r is None:
            r = DigestEntryRow(digest_date=e.digest_date, paper_id=e.paper_id)
            self.s.add(r)
        r.rank, r.upvotes, r.status, r.reason, r.decided_by = e.rank, e.upvotes, e.status.value, e.reason, e.decided_by
        self.s.flush()

    def catalogued_dates(self, since: date) -> set[date]:
        q = select(DigestEntryRow.digest_date).where(
            DigestEntryRow.digest_date > since, DigestEntryRow.status == EntryStatus.ACCEPTED.value
        )
        return set(self.s.scalars(q.distinct()))


class SqlRunRepo:
    def __init__(self, s: Session):
        self.s = s

    def add(self, run: Run) -> Run:
        r = RunRow(
            digest_date=run.digest_date,
            trigger=run.trigger.value,
            status=run.status.value,
            fetched=run.fetched,
            error=run.error,
            started_at=run.started_at,
        )
        self.s.add(r)
        self.s.flush()
        run.id = r.id
        return run

    def save(self, run: Run) -> None:
        r = self.s.get(RunRow, run.id)
        assert r is not None
        r.status, r.fetched, r.error, r.finished_at = run.status.value, run.fetched, run.error, run.finished_at
        self.s.flush()

    def latest(self, day: date) -> Run | None:
        r = self.s.scalars(select(RunRow).where(RunRow.digest_date == day).order_by(RunRow.id.desc()).limit(1)).first()
        return _run(r) if r else None

    def covered_dates(self, since: date) -> set[date]:
        q = select(RunRow.digest_date).where(
            RunRow.digest_date > since, RunRow.status.in_([RunStatus.RUNNING.value, RunStatus.DONE.value])
        )
        return set(self.s.scalars(q))

    def recent(self, limit: int) -> list[Run]:
        return [_run(r) for r in self.s.scalars(select(RunRow).order_by(RunRow.id.desc()).limit(limit))]


class SqlJobRepo:
    def __init__(self, s: Session):
        self.s = s

    def add(self, job: Job) -> Job:
        r = JobRow(
            digest_date=job.digest_date,
            paper_id=job.paper_id,
            status=job.status.value,
            attempt=job.attempt,
            created_at=job.created_at,
        )
        self.s.add(r)
        self.s.flush()
        job.id = r.id
        return job

    def get(self, job_id: int) -> Job | None:
        r = self.s.get(JobRow, job_id)
        return _job(r) if r else None

    def save(self, job: Job) -> None:
        r = self.s.get(JobRow, job.id)
        assert r is not None
        for f in ("attempt", "runner", "model", "worker_id", "token_hash", "lease_until", "error", "started_at", "finished_at"):
            setattr(r, f, getattr(job, f))
        r.status = job.status.value
        self.s.flush()

    def by_token(self, token_hash: str) -> Job | None:
        r = self.s.scalars(select(JobRow).where(JobRow.token_hash == token_hash)).first()
        return _job(r) if r else None

    def claim_next(self, now: datetime) -> Job | None:
        # Newest day first so today's digest fills before backfills; SKIP LOCKED lets workers race safely.
        q = (
            select(JobRow)
            .where(JobRow.status == JobStatus.QUEUED.value)
            .order_by(JobRow.digest_date.desc(), JobRow.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        r = self.s.scalars(q).first()
        return _job(r) if r else None

    def active(self, day: date | None = None) -> list[Job]:
        q = select(JobRow).where(JobRow.status.in_([s.value for s in ACTIVE_JOB]))
        if day:
            q = q.where(JobRow.digest_date == day)
        return [_job(r) for r in self.s.scalars(q.order_by(JobRow.id))]

    def expired(self, now: datetime) -> list[Job]:
        q = (
            select(JobRow)
            .where(JobRow.status == JobStatus.RUNNING.value, JobRow.lease_until < now)
            .with_for_update(skip_locked=True)
        )
        return [_job(r) for r in self.s.scalars(q)]

    def list(self, status: JobStatus | None, day: date | None, limit: int) -> list[Job]:
        q = select(JobRow)
        if status:
            q = q.where(JobRow.status == status.value)
        if day:
            q = q.where(JobRow.digest_date == day)
        return [_job(r) for r in self.s.scalars(q.order_by(JobRow.id.desc()).limit(limit))]

    def add_events(self, events: Sequence[JobEvent]) -> None:
        self.s.add_all(JobEventRow(job_id=e.job_id, ts=e.ts, kind=e.kind, text=e.text) for e in events)
        self.s.flush()

    def events(self, job_id: int, after_id: int = 0) -> list[JobEvent]:
        q = select(JobEventRow).where(JobEventRow.job_id == job_id, JobEventRow.id > after_id).order_by(JobEventRow.id)
        return [JobEvent(r.job_id, r.kind, r.text, r.ts, r.id) for r in self.s.scalars(q.limit(2000))]


class SqlTagRepo:
    def __init__(self, s: Session):
        self.s = s

    def _counts(self) -> Any:
        return (
            select(PaperTagRow.tag_id, func.count().label("n")).group_by(PaperTagRow.tag_id).subquery()
        )

    def _tags(self, rows: Sequence[Any]) -> list[Tag]:
        ids = [r[0].id for r in rows]
        aliases: dict[int, list[str]] = {}
        if ids:
            for a in self.s.scalars(select(TagAliasRow).where(TagAliasRow.tag_id.in_(ids))):
                aliases.setdefault(a.tag_id, []).append(a.alias)
        return [Tag(t.name, TagStatus(t.status), aliases.get(t.id, []), int(n or 0), t.id) for t, n in rows]

    def search(self, query: str, limit: int) -> list[Tag]:
        c = self._counts()
        q = select(TagRow, c.c.n).outerjoin(c, c.c.tag_id == TagRow.id)
        k = rules.tag_key(query)
        if k:
            alias_hit = select(TagAliasRow.tag_id).where(TagAliasRow.key.contains(k))
            q = q.where(or_(TagRow.key.contains(k), TagRow.name.ilike(f"%{query}%"), TagRow.id.in_(alias_hit)))
        q = q.order_by(func.coalesce(c.c.n, 0).desc(), TagRow.name).limit(limit)
        return self._tags(self.s.execute(q).all())

    def by_key(self, key: str) -> Tag | None:
        r = self.s.scalars(select(TagRow).where(TagRow.key == key)).first()
        if r is None:
            alias = self.s.scalars(select(TagAliasRow).where(TagAliasRow.key == key)).first()
            r = self.s.get(TagRow, alias.tag_id) if alias else None
        return Tag(r.name, TagStatus(r.status), [], 0, r.id) if r else None

    def get(self, tag_id: int) -> Tag | None:
        r = self.s.get(TagRow, tag_id)
        return Tag(r.name, TagStatus(r.status), [], 0, r.id) if r else None

    def add(self, tag: Tag) -> Tag:
        r = TagRow(name=tag.name, key=rules.tag_key(tag.name), status=tag.status.value)
        self.s.add(r)
        self.s.flush()
        tag.id = r.id
        return tag

    def save(self, tag: Tag) -> None:
        r = self.s.get(TagRow, tag.id)
        assert r is not None
        r.name, r.key, r.status = tag.name, rules.tag_key(tag.name), tag.status.value
        self.s.flush()

    def add_alias(self, tag_id: int, alias: str) -> None:
        key = rules.tag_key(alias)
        if not key or self.s.scalars(select(TagAliasRow).where(TagAliasRow.key == key)).first():
            return
        if self.s.scalars(select(TagRow).where(TagRow.key == key, TagRow.id != tag_id)).first():
            return
        self.s.add(TagAliasRow(tag_id=tag_id, alias=alias, key=key))
        self.s.flush()

    def set_paper_tags(self, paper_id: str, tag_ids: Sequence[int]) -> None:
        self.s.execute(delete(PaperTagRow).where(PaperTagRow.paper_id == paper_id))
        self.s.add_all(PaperTagRow(paper_id=paper_id, tag_id=t, position=i) for i, t in enumerate(tag_ids))
        self.s.flush()

    def merge(self, source_id: int, target_id: int | None) -> None:
        """Move papers (and aliases) from source to target, then drop source. target=None just drops it."""
        src = self.s.get(TagRow, source_id)
        if src is None:
            return
        if target_id is not None:
            already = select(PaperTagRow.paper_id).where(PaperTagRow.tag_id == target_id)
            self.s.execute(
                delete(PaperTagRow).where(PaperTagRow.tag_id == source_id, PaperTagRow.paper_id.in_(already))
            )
            self.s.execute(update(PaperTagRow).where(PaperTagRow.tag_id == source_id).values(tag_id=target_id))
            self.s.execute(update(TagAliasRow).where(TagAliasRow.tag_id == source_id).values(tag_id=target_id))
            name, key = src.name, src.key
            self.s.delete(src)
            self.s.flush()
            self.s.add(TagAliasRow(tag_id=target_id, alias=name, key=key))
        else:
            self.s.delete(src)
        self.s.flush()

    def all(self) -> list[Tag]:
        c = self._counts()
        q = select(TagRow, c.c.n).outerjoin(c, c.c.tag_id == TagRow.id).order_by(func.coalesce(c.c.n, 0).desc())
        return self._tags(self.s.execute(q).all())


class SqlTagRequestRepo:
    def __init__(self, s: Session):
        self.s = s

    def add(self, req: TagRequest) -> TagRequest:
        r = TagRequestRow(
            kind=req.kind.value,
            name=req.name,
            reason=req.reason,
            tag_id=req.tag_id,
            status=req.status.value,
            requested_by=req.requested_by,
            paper_id=req.paper_id,
        )
        self.s.add(r)
        self.s.flush()
        req.id, req.created_at = r.id, r.created_at
        return req

    def get(self, req_id: int) -> TagRequest | None:
        r = self.s.get(TagRequestRow, req_id)
        return _request(r) if r else None

    def save(self, req: TagRequest) -> None:
        r = self.s.get(TagRequestRow, req.id)
        assert r is not None
        r.status, r.decision_reason, r.name = req.status.value, req.decision_reason, req.name
        self.s.flush()

    def list(self, status: TagRequestStatus | None) -> list[TagRequest]:
        q = select(TagRequestRow)
        if status:
            q = q.where(TagRequestRow.status == status.value)
        return [_request(r) for r in self.s.scalars(q.order_by(TagRequestRow.id.desc()).limit(500))]


class SqlWorkerRepo:
    def __init__(self, s: Session):
        self.s = s

    def add(self, w: Worker) -> Worker:
        r = WorkerRow(name=w.name, token_hash=w.token_hash, config=asdict(w.config), runners={})
        self.s.add(r)
        self.s.flush()
        w.id, w.created_at = r.id, r.created_at
        return w

    def get(self, worker_id: int) -> Worker | None:
        r = self.s.get(WorkerRow, worker_id)
        return _worker(r) if r else None

    def by_token(self, token_hash: str) -> Worker | None:
        r = self.s.scalars(select(WorkerRow).where(WorkerRow.token_hash == token_hash)).first()
        return _worker(r) if r else None

    def save(self, w: Worker) -> None:
        r = self.s.get(WorkerRow, w.id)
        assert r is not None
        r.config = asdict(w.config)
        r.runners = {k: asdict(v) for k, v in w.runners.items()}
        r.last_seen, r.revoked, r.token_hash = w.last_seen, w.revoked, w.token_hash
        self.s.flush()

    def list(self) -> list[Worker]:
        return [_worker(r) for r in self.s.scalars(select(WorkerRow).order_by(WorkerRow.id))]


class SqlSettingsRepo:
    KEY = "app"

    def __init__(self, s: Session):
        self.s = s

    def get(self) -> AppSettings:
        r = self.s.get(SettingRow, self.KEY)
        if r is None:
            return AppSettings()
        data = dict(r.value)
        defaults = asdict(AppSettings())
        data = {k: data.get(k, v) for k, v in defaults.items()}
        data["excluded_topics"] = [ExcludedTopic(**t) for t in data["excluded_topics"]]
        return AppSettings(**data)

    def save(self, settings: AppSettings) -> None:
        r = self.s.get(SettingRow, self.KEY)
        if r is None:
            self.s.add(SettingRow(key=self.KEY, value=asdict(settings)))
        else:
            r.value = asdict(settings)
        self.s.flush()


class SqlUserRepo:
    def __init__(self, s: Session):
        self.s = s

    def password_hash(self, username: str) -> str | None:
        r = self.s.get(UserRow, username)
        return r.password_hash if r else None

    def set_password(self, username: str, password_hash: str) -> None:
        r = self.s.get(UserRow, username)
        if r is None:
            self.s.add(UserRow(username=username, password_hash=password_hash))
        else:
            r.password_hash = password_hash
        self.s.flush()


class SqlUnitOfWork:
    def __init__(self, factory: sessionmaker[Session]):
        self._factory = factory

    def __enter__(self) -> SqlUnitOfWork:
        self.session = s = self._factory()
        self.papers = SqlPaperRepo(s)
        self.digest = SqlDigestRepo(s)
        self.runs = SqlRunRepo(s)
        self.jobs = SqlJobRepo(s)
        self.tags = SqlTagRepo(s)
        self.tag_requests = SqlTagRequestRepo(s)
        self.workers = SqlWorkerRepo(s)
        self.settings = SqlSettingsRepo(s)
        self.users = SqlUserRepo(s)
        self.search = SqlSearchIndex(s)
        return self

    def __exit__(self, *exc: Any) -> None:
        self.session.rollback()  # no-op after commit
        self.session.close()

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
