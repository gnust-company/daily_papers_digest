"""Composition root: builds the object graph once per process."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from .application.admin import AuthService, SettingsService, WorkerService
from .application.digest import DigestService
from .application.jobs import JobService
from .application.tags import TagService
from .config import Config
from .domain.ports import Clock, PaperSource, SitePublisher
from .infrastructure.db.engine import make_session_factory
from .infrastructure.db.read_model import SqlReadModel
from .infrastructure.db.repositories import SqlUnitOfWork
from .infrastructure.hf import HuggingFaceSource, SystemClock
from .infrastructure.publisher import GitHubPagesPublisher, NullPublisher


@dataclass
class Container:
    config: Config
    digest: DigestService
    jobs: JobService
    tags: TagService
    workers: WorkerService
    settings: SettingsService
    auth: AuthService
    read: SqlReadModel
    session_factory: sessionmaker[Session]
    publisher: SitePublisher
    clock: Clock


def build(
    config: Config, source: PaperSource | None = None, clock: Clock | None = None, publisher: SitePublisher | None = None
) -> Container:
    factory = make_session_factory(config.database_url)
    uow = lambda: SqlUnitOfWork(factory)  # noqa: E731
    clock = clock or SystemClock()
    publisher = publisher or (
        GitHubPagesPublisher(config.pages_dispatch_token, config.pages_repo, config.pages_workflow, config.pages_ref)
        if config.pages_dispatch_token
        else NullPublisher()
    )
    digest = DigestService(uow, source or HuggingFaceSource(), clock, publisher)
    return Container(
        config=config,
        digest=digest,
        jobs=JobService(uow, clock, digest),
        tags=TagService(uow),
        workers=WorkerService(uow, clock),
        settings=SettingsService(uow),
        auth=AuthService(uow, config.secret_key),
        read=SqlReadModel(factory),
        session_factory=factory,
        publisher=publisher,
        clock=clock,
    )
