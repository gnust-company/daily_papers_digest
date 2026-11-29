"""APScheduler wiring: the daily digest tick and the lease sweeper."""

from __future__ import annotations

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from ..application.digest import DigestService
from ..application.jobs import JobService
from ..domain.models import AppSettings

log = logging.getLogger(__name__)


class Scheduler:
    def __init__(self, digest: DigestService, jobs: JobService):
        self._digest = digest
        self._jobs = jobs
        self._sched = BackgroundScheduler()

    def start(self, settings: AppSettings) -> None:
        self._sched.add_job(self._safe_sweep, "interval", seconds=30, id="sweep", max_instances=1)
        self.apply(settings)
        self._sched.start()

    def apply(self, settings: AppSettings) -> None:
        """(Re)schedule the daily tick after the admin changes the time or timezone."""
        hour, minute = (int(x) for x in settings.daily_time.split(":"))
        trigger = CronTrigger(hour=hour, minute=minute, timezone=settings.timezone)
        if self._sched.get_job("daily"):
            self._sched.reschedule_job("daily", trigger=trigger)
        else:
            self._sched.add_job(self._safe_daily, trigger, id="daily", max_instances=1, misfire_grace_time=3600)

    def next_run(self) -> str | None:
        job = self._sched.get_job("daily")
        return job.next_run_time.isoformat() if job and job.next_run_time else None

    def shutdown(self) -> None:
        if self._sched.running:
            self._sched.shutdown(wait=False)

    def _safe_daily(self) -> None:
        try:
            runs = self._digest.scheduled()
            log.info("daily tick: %s", [(r.digest_date.isoformat(), r.status.value) for r in runs])
        except Exception:
            log.exception("daily tick failed")

    def _safe_sweep(self) -> None:
        try:
            if n := self._jobs.sweep():
                log.info("requeued %d expired jobs", n)
        except Exception:
            log.exception("sweep failed")
