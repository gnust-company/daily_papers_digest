"""Job lifecycle: claim → heartbeat/logs → submit | reject | fail (→ retry or next candidate)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from ..domain import rules, submission
from ..domain.errors import Conflict, Forbidden, NotFound, ValidationFailed
from ..domain.models import (
    EntryStatus,
    Job,
    JobEvent,
    JobStatus,
    Paper,
    PaperContent,
    Worker,
)
from ..domain.ports import Clock, UnitOfWork
from . import instructions
from .digest import DigestService, UowFactory
from .tokens import hash_token, new_token

LEASE = timedelta(minutes=2)  # renewed by worker heartbeats every ~15 s
SUPPORTED_RUNNERS = ("kimi", "claude")


@dataclass
class Claim:
    job: Job
    token: str
    paper: Paper
    runner: str
    model: str
    extra_args: list[str]
    timeout_min: int
    instructions: str
    prompt: str


class JobService:
    def __init__(self, uow: UowFactory, clock: Clock, digest: DigestService):
        self._uow = uow
        self._clock = clock
        self._digest = digest

    # ------------------------------------------------------------- worker side

    def claim(self, worker: Worker) -> Claim | None:
        usable = {
            name
            for name, cfg in worker.config.runners.items()
            if name in SUPPORTED_RUNNERS
            and cfg.enabled
            and (rep := worker.runners.get(name)) is not None
            and rep.installed
            and rep.auth_ok is not False
        }
        if not usable:
            return None
        now = self._clock.now()
        with self._uow() as uow:
            job = uow.jobs.claim_next(now)
            if job is None:
                return None
            runner = rules.pick_runner(worker.config.order, usable, job.attempt) or sorted(usable)[0]
            rcfg = worker.config.runners[runner]
            settings = uow.settings.get()
            paper = uow.papers.get(job.paper_id)
            if paper is None:  # should not happen; drop the job
                job.status, job.error, job.finished_at = JobStatus.CANCELLED, "paper missing", now
                uow.jobs.save(job)
                uow.commit()
                return None
            token = new_token("dpj")
            job.status, job.worker_id, job.runner, job.model = JobStatus.RUNNING, worker.id, runner, rcfg.model
            job.token_hash, job.started_at, job.lease_until = hash_token(token), now, now + LEASE
            uow.jobs.save(job)
            uow.jobs.add_events([JobEvent(job.id, "info", f"{worker.name} nhận job · runner {runner} · model {rcfg.model or 'mặc định'}", now)])
            uow.commit()
            timeout = min(worker.config.timeout_min, settings.job_timeout_min) or settings.job_timeout_min
            return Claim(
                job=job,
                token=token,
                paper=paper,
                runner=runner,
                model=rcfg.model,
                extra_args=list(rcfg.extra_args),
                timeout_min=timeout,
                instructions=instructions.render(settings, paper),
                prompt=instructions.KICKOFF_PROMPT,
            )

    def heartbeat(self, worker: Worker, job_id: int) -> JobStatus:
        with self._uow() as uow:
            job = self._owned(uow, worker, job_id)
            if job.status == JobStatus.RUNNING:
                job.lease_until = self._clock.now() + LEASE
                uow.jobs.save(job)
                uow.commit()
            return job.status

    def log(self, worker: Worker, job_id: int, lines: list[tuple[str, str]]) -> None:
        now = self._clock.now()
        with self._uow() as uow:
            job = self._owned(uow, worker, job_id)
            uow.jobs.add_events([JobEvent(job.id, kind, text[:4000], now) for kind, text in lines[:500]])
            uow.commit()

    def fail(self, worker: Worker, job_id: int, error: str) -> None:
        with self._uow() as uow:
            job = self._owned(uow, worker, job_id)
            if job.status == JobStatus.RUNNING:
                self._fail(uow, job, error)
                uow.commit()

    def sweep(self) -> int:
        """Requeue/fail jobs whose worker vanished (lease expired)."""
        now = self._clock.now()
        with self._uow() as uow:
            expired = uow.jobs.expired(now)
            for job in expired:
                self._fail(uow, job, "Mất kết nối với worker (hết lease)")
            uow.commit()
            return len(expired)

    # ---------------------------------------------------------------- dp side

    def job_for_token(self, token: str) -> Job:
        with self._uow() as uow:
            job = uow.jobs.by_token(hash_token(token))
            if job is None or job.status != JobStatus.RUNNING:
                raise Forbidden("Token job không hợp lệ hoặc job đã kết thúc")
            return job

    def validate(self, job: Job, sub: submission.Submission) -> list[str]:
        with self._uow() as uow:
            settings = uow.settings.get()
            problems = submission.check(sub, animation_max_kb=settings.animation_max_kb)
            _, missing = self._resolve_tags(uow, sub.tags)
            problems += [
                f"Tag “{t}” chưa có. Dùng `dp tags search` để tìm tag sẵn có, hoặc `dp tags propose` kèm lý do."
                for t in missing
            ]
            return problems

    def submit(self, job: Job, sub: submission.Submission) -> None:
        problems = self.validate(job, sub)
        if problems:
            raise ValidationFailed(problems)
        now = self._clock.now()
        with self._uow() as uow:
            job = uow.jobs.get(job.id)
            if job is None or job.status != JobStatus.RUNNING:
                raise Conflict("Job đã kết thúc")
            if uow.papers.get_content(job.paper_id) is None:
                uow.papers.add_content(
                    PaperContent(
                        paper_id=job.paper_id,
                        main_problem=sub.main_problem.strip(),
                        main_idea=sub.main_idea.strip(),
                        animation_html=sub.animation_html,
                        animation_caption=sub.animation_caption.strip(),
                        main_results=sub.main_results.strip(),
                        conclusion=sub.conclusion.strip(),
                        analogy=sub.analogy.strip(),
                        runner=job.runner,
                        model=job.model,
                        worker_id=job.worker_id,
                        thumbnail_png=sub.thumbnail_png,
                        created_at=now,
                    )
                )
                tag_ids, _ = self._resolve_tags(uow, sub.tags)
                uow.tags.set_paper_tags(job.paper_id, tag_ids)
                uow.search.refresh([job.paper_id])
            paper = uow.papers.get(job.paper_id)
            if paper and paper.first_digest_date is None:
                paper.first_digest_date = job.digest_date
                uow.papers.save(paper)
            self._close(uow, job, JobStatus.DONE, EntryStatus.ACCEPTED, "", "agent")
            uow.jobs.add_events([JobEvent(job.id, "ok", "Đã nộp và lưu bài", now)])
            uow.commit()

    def reject(self, job: Job, reason: str) -> None:
        reason = reason.strip()
        if len(reason) < 10:
            raise ValidationFailed(["Lý do từ chối cần cụ thể (≥ 10 ký tự)."])
        with self._uow() as uow:
            job = uow.jobs.get(job.id)
            if job is None or job.status != JobStatus.RUNNING:
                raise Conflict("Job đã kết thúc")
            self._close(uow, job, JobStatus.REJECTED, EntryStatus.REJECTED, reason, "agent")
            uow.jobs.add_events([JobEvent(job.id, "info", f"Agent từ chối: {reason}", self._clock.now())])
            uow.commit()

    # ------------------------------------------------------------- admin side

    def retry(self, job_id: int) -> Job:
        """Re-queue a finished job (failed/rejected) for the same paper and day."""
        with self._uow() as uow:
            job = uow.jobs.get(job_id)
            if job is None:
                raise NotFound("Không có job này")
            if job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
                raise Conflict("Job đang chạy")
            entry = uow.digest.get(job.digest_date, job.paper_id)
            new = uow.jobs.add(Job(job.digest_date, job.paper_id, attempt=1, created_at=self._clock.now()))
            if entry:
                entry.status, entry.reason, entry.decided_by = EntryStatus.QUEUED, "", "admin"
                uow.digest.save(entry)
            uow.commit()
            return new

    def cancel(self, job_id: int) -> None:
        with self._uow() as uow:
            job = uow.jobs.get(job_id)
            if job is None:
                raise NotFound("Không có job này")
            if job.status not in (JobStatus.QUEUED, JobStatus.RUNNING):
                raise Conflict("Job đã kết thúc")
            self._close(uow, job, JobStatus.CANCELLED, EntryStatus.FAILED, "Admin huỷ", "admin")
            uow.commit()

    def events(self, job_id: int, after_id: int = 0) -> list[JobEvent]:
        with self._uow() as uow:
            return uow.jobs.events(job_id, after_id)

    # -------------------------------------------------------------- internals

    def _fail(self, uow: UnitOfWork, job: Job, error: str) -> None:
        settings = uow.settings.get()
        now = self._clock.now()
        uow.jobs.add_events([JobEvent(job.id, "error", error[:4000], now)])
        if job.attempt < settings.max_attempts:
            job.status, job.error, job.finished_at, job.token_hash = JobStatus.FAILED, error[:2000], now, None
            uow.jobs.save(job)
            uow.jobs.add(Job(job.digest_date, job.paper_id, attempt=job.attempt + 1, created_at=now))
            return
        self._close(uow, job, JobStatus.FAILED, EntryStatus.FAILED, f"Lỗi sau {job.attempt} lần thử: {error[:300]}", "system")
        job.error = error[:2000]
        uow.jobs.save(job)

    def _close(self, uow: UnitOfWork, job: Job, js: JobStatus, es: EntryStatus, reason: str, by: str) -> None:
        job.status, job.finished_at, job.token_hash = js, self._clock.now(), None
        uow.jobs.save(job)
        entry = uow.digest.get(job.digest_date, job.paper_id)
        if entry:
            entry.status, entry.reason, entry.decided_by = es, reason, by
            uow.digest.save(entry)
        self._digest.fill(uow, job.digest_date, uow.settings.get())

    @staticmethod
    def _owned(uow: UnitOfWork, worker: Worker, job_id: int) -> Job:
        job = uow.jobs.get(job_id)
        if job is None or job.worker_id != worker.id:
            raise NotFound("Không có job này cho worker")
        return job

    @staticmethod
    def _resolve_tags(uow: UnitOfWork, names: list[str]) -> tuple[list[int], list[str]]:
        ids: list[int] = []
        missing: list[str] = []
        for name in names:
            tag = uow.tags.by_key(rules.tag_key(name))
            if tag is None or tag.id is None:
                missing.append(name)
            elif tag.id not in ids:
                ids.append(tag.id)
        return ids, missing

