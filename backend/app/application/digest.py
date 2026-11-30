"""
Daily digest use cases: fetch a day, cache by paper, keep N slots filled, catch up
missed days and re-run chosen days.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterable
from datetime import date, timedelta

from ..domain import rules
from ..domain.models import (
    AppSettings,
    DigestEntry,
    EntryStatus,
    Job,
    Paper,
    Run,
    RunStatus,
    RunTrigger,
)
from ..domain.ports import Clock, PaperSource, SitePublisher, UnitOfWork

log = logging.getLogger(__name__)

UowFactory = Callable[[], UnitOfWork]


class DigestService:
    def __init__(self, uow: UowFactory, source: PaperSource, clock: Clock, publisher: SitePublisher | None = None):
        self._uow = uow
        self._source = source
        self._clock = clock
        self._publisher = publisher
        self._locks: dict[date, threading.Lock] = {}
        self._guard = threading.Lock()

    # ------------------------------------------------------------------ runs

    def run_day(self, day: date, trigger: RunTrigger) -> Run:
        """
        Fetch HF's list for `day` and reconcile it with what we already have.
        Idempotent: re-running a day refreshes upvotes, keeps catalogued papers
        and only queues jobs for the slots that are still free.
        """
        with self._lock(day):
            with self._uow() as uow:
                run = uow.runs.add(Run(day, trigger, started_at=self._clock.now()))
                uow.commit()
            try:
                fetched = self._source.daily(day)
            except Exception as exc:  # network / HF outage: record and let catch-up retry later
                log.warning("HF fetch failed for %s: %s", day, exc)
                with self._uow() as uow:
                    run.status, run.error, run.finished_at = RunStatus.ERROR, str(exc)[:500], self._clock.now()
                    uow.runs.save(run)
                    uow.commit()
                return run

            with self._uow() as uow:
                settings = uow.settings.get()
                run.fetched = self._reconcile(uow, day, fetched, settings)
                uow.runs.save(run)
                self.fill(uow, day, settings)
                run = uow.runs.latest(day) or run  # fill() may have closed it
                uow.commit()
            return run

    def scheduled(self) -> list[Run]:
        """Daily tick: yesterday's list plus any missed day inside the catch-up window."""
        with self._uow() as uow:
            settings = uow.settings.get()
            latest = rules.digest_date_for(self._clock.today(settings.timezone))
            window = max(1, settings.catch_up_days)
            since = latest - timedelta(days=window)
            covered = uow.runs.covered_dates(since) | uow.digest.catalogued_dates(since)
        days = rules.missing_dates(latest, window, covered)
        if latest not in days:
            days.append(latest)  # always refresh the newest day (upvotes keep moving)
        return [self.run_day(d, RunTrigger.SCHEDULE if d == latest else RunTrigger.CATCH_UP) for d in sorted(days)]

    def backfill(self, days: Iterable[date]) -> list[Run]:
        """Admin-chosen days to (re-)run, e.g. after the server was down."""
        return [self.run_day(d, RunTrigger.BACKFILL) for d in sorted(set(days))]

    def missing(self, window: int) -> list[date]:
        """Days in the last `window` days that never had a successful run (for the admin UI)."""
        with self._uow() as uow:
            settings = uow.settings.get()
            latest = rules.digest_date_for(self._clock.today(settings.timezone))
            since = latest - timedelta(days=window)
            covered = uow.runs.covered_dates(since) | uow.digest.catalogued_dates(since)
        return rules.missing_dates(latest, window, covered)

    # ------------------------------------------------------------- internals

    def _reconcile(self, uow: UnitOfWork, day: date, fetched: list[Paper], s: AppSettings) -> int:
        candidates = sorted((p for p in fetched if p.upvotes >= s.min_upvotes), key=lambda p: -p.upvotes)
        for rank, incoming in enumerate(candidates, start=1):
            paper = self._upsert_paper(uow, incoming)
            entry = uow.digest.get(day, paper.id)
            if entry:  # re-run of the same day: refresh numbers, keep the decision
                entry.rank, entry.upvotes = rank, incoming.upvotes
                uow.digest.save(entry)
                continue
            entry = DigestEntry(day, paper.id, rank, incoming.upvotes)
            if uow.papers.has_content([paper.id]):
                first = paper.first_digest_date
                if first is None or first == day or s.show_repeats:
                    entry.status, entry.decided_by = EntryStatus.ACCEPTED, "cache"
                else:
                    entry.status, entry.decided_by = EntryStatus.REPEAT, "cache"
                    entry.reason = f"Đã biên mục ngày {first:%d/%m/%Y}; chỉ cập nhật upvote."
            elif hit := rules.prefilter_hit(paper.title, s.prefilter_keywords):
                entry.status, entry.decided_by = EntryStatus.REJECTED, "prefilter"
                entry.reason = f"Tiêu đề chứa từ khoá loại trừ “{hit}”."
            uow.digest.save(entry)
        return len(candidates)

    @staticmethod
    def _upsert_paper(uow: UnitOfWork, incoming: Paper) -> Paper:
        """Cache by arXiv id (title as fallback). Only metadata that moves is refreshed."""
        paper = uow.papers.get(incoming.id) or uow.papers.find_by_title(rules.normalize_title(incoming.title))
        if paper is None:
            uow.papers.add(incoming)
            return incoming
        paper.upvotes = incoming.upvotes  # the only thing a repeat changes
        paper.github = paper.github or incoming.github
        paper.project_page = paper.project_page or incoming.project_page
        paper.abstract = paper.abstract or incoming.abstract
        uow.papers.save(paper)
        return paper

    def fill(self, uow: UnitOfWork, day: date, s: AppSettings) -> None:
        """Queue jobs for free slots, then close the run if the day is settled."""
        entries = uow.digest.entries(day)
        for entry in rules.slots_to_fill(entries, s.papers_per_day):
            uow.jobs.add(Job(day, entry.paper_id, created_at=self._clock.now()))
            entry.status = EntryStatus.QUEUED
            uow.digest.save(entry)
        entries = uow.digest.entries(day)
        if rules.day_is_settled(entries, s.papers_per_day):
            run = uow.runs.latest(day)
            if run and run.status == RunStatus.RUNNING:
                run.status, run.finished_at = RunStatus.DONE, self._clock.now()
                uow.runs.save(run)
                if self._publisher:  # debounced by the publisher; fires after this transaction commits
                    self._publisher.request(f"digest {day.isoformat()} done")

    def _lock(self, day: date) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(day, threading.Lock())
