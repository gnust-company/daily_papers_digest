"""Query side for the public site and admin dashboards: SQL straight to frontend-shaped dicts."""

from __future__ import annotations

import re
import threading
import time
from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from . import search as fts
from .tables import (
    DigestEntryRow,
    JobRow,
    PaperContentRow,
    PaperRow,
    PaperTagRow,
    RunRow,
    TagAliasRow,
    TagRow,
    WorkerRow,
)

_MD = re.compile(r"[*_`#>\[\]]|\(https?://[^)]*\)")


def plain_summary(markdown: str, limit: int = 240) -> str:
    text = " ".join(_MD.sub("", line).strip(" -•") for line in markdown.splitlines() if line.strip())
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


class SqlReadModel:
    def __init__(self, factory: sessionmaker[Session], ttl: float = 30.0):
        self._factory = factory
        self._ttl = ttl
        self._cache: tuple[float, list[dict[str, Any]]] | None = None
        self._lock = threading.Lock()

    def invalidate(self) -> None:
        self._cache = None

    def _tags_by_paper(self, s: Session, ids: list[str] | None = None) -> dict[str, list[str]]:
        q = select(PaperTagRow.paper_id, TagRow.name).join(TagRow, TagRow.id == PaperTagRow.tag_id)
        if ids is not None:
            q = q.where(PaperTagRow.paper_id.in_(ids))
        out: dict[str, list[str]] = {}
        for pid, name in s.execute(q.order_by(PaperTagRow.paper_id, PaperTagRow.position)):
            out.setdefault(pid, []).append(name)
        return out

    def catalogue(self) -> list[dict[str, Any]]:
        with self._lock:
            if self._cache and time.monotonic() - self._cache[0] < self._ttl:
                return self._cache[1]
            with self._factory() as s:
                rows = s.execute(
                    select(
                        PaperRow.id,
                        PaperRow.title,
                        PaperRow.first_digest_date,
                        PaperRow.upvotes,
                        PaperRow.authors,
                        PaperContentRow.main_problem,
                        PaperContentRow.animation_html.isnot(None).label("has_anim"),
                    )
                    .join(PaperContentRow, PaperContentRow.paper_id == PaperRow.id)
                    .where(PaperRow.first_digest_date.isnot(None))
                    .order_by(PaperRow.first_digest_date.desc(), PaperRow.upvotes.desc())
                ).all()
                tags = self._tags_by_paper(s)
            data = [
                {
                    "id": r.id,
                    "title": r.title,
                    "date": r.first_digest_date.isoformat(),
                    "upvotes": r.upvotes,
                    "authors": list(r.authors or [])[:3],
                    "more_authors": len(r.authors or []) > 3,
                    "tags": tags.get(r.id, []),
                    "summary": plain_summary(r.main_problem),
                    "has_animation": bool(r.has_anim),
                }
                for r in rows
            ]
            self._cache = (time.monotonic(), data)
            return data

    def search(
        self,
        q: str,
        *,
        tags: list[str] | tuple[str, ...] = (),
        start: date | None = None,
        end: date | None = None,
        sort: str = "relevance",
        limit: int = 30,
        offset: int = 0,
    ) -> dict[str, Any]:
        """FTS + filters in Postgres; rows are shaped like catalogue() entries."""
        t0 = time.monotonic()
        with self._factory() as s:
            total, hits, facets = fts.search(
                s, q, tags=tags, start=start, end=end, sort=sort, limit=limit, offset=offset
            )
        by_id = {p["id"]: p for p in self.catalogue()}
        if any(pid not in by_id for pid, _ in hits):  # catalogue cache older than a fresh submit
            self.invalidate()
            by_id = {p["id"]: p for p in self.catalogue()}
        return {
            "total": total,
            "items": [by_id[pid] for pid, _ in hits if pid in by_id],
            "tags": [{"name": n, "count": k} for n, k in facets],
            "took_ms": round((time.monotonic() - t0) * 1000),
        }

    def paper(self, paper_id: str) -> dict[str, Any] | None:
        with self._factory() as s:
            p = s.get(PaperRow, paper_id)
            c = s.get(PaperContentRow, paper_id)
            if p is None or c is None or p.first_digest_date is None:
                return None
            return {
                "id": p.id,
                "title": p.title,
                "date": p.first_digest_date.isoformat(),
                "published": (p.published_at or p.first_digest_date).isoformat(),
                "upvotes": p.upvotes,
                "authors": list(p.authors or []),
                "tags": self._tags_by_paper(s, [p.id]).get(p.id, []),
                "links": {
                    "hf": f"https://huggingface.co/papers/{p.id}",
                    "arxiv": f"https://arxiv.org/abs/{p.id}",
                    "pdf": f"https://arxiv.org/pdf/{p.id}",
                    "github": p.github,
                    "project": p.project_page,
                },
                "main_problem": c.main_problem,
                "main_idea": c.main_idea,
                "analogy": c.analogy,
                "main_results": c.main_results,
                "conclusion": c.conclusion,
                "animation_caption": c.animation_caption,
                "has_animation": c.animation_html is not None,
                "legacy": c.legacy,
            }

    def animation(self, paper_id: str) -> str | None:
        with self._factory() as s:
            return s.scalar(select(PaperContentRow.animation_html).where(PaperContentRow.paper_id == paper_id))

    def thumbnail(self, paper_id: str) -> bytes | None:
        with self._factory() as s:
            return s.scalar(select(PaperContentRow.thumbnail_png).where(PaperContentRow.paper_id == paper_id))

    def tags(self) -> list[dict[str, Any]]:
        with self._factory() as s:
            counts = dict(s.execute(select(PaperTagRow.tag_id, func.count()).group_by(PaperTagRow.tag_id)).all())
            aliases: dict[int, list[str]] = {}
            for a in s.scalars(select(TagAliasRow)):
                aliases.setdefault(a.tag_id, []).append(a.alias)
            rows = s.scalars(select(TagRow)).all()
            out = [
                {"name": t.name, "count": counts.get(t.id, 0), "aliases": aliases.get(t.id, []), "status": t.status}
                for t in rows
            ]
            return sorted(out, key=lambda t: -t["count"])

    # ------------------------------------------------------------- admin views

    def day_board(self, day: date) -> dict[str, Any]:
        """Every candidate of one day with its status, for the admin overview."""
        with self._factory() as s:
            rows = s.execute(
                select(DigestEntryRow, PaperRow.title)
                .join(PaperRow, PaperRow.id == DigestEntryRow.paper_id)
                .where(DigestEntryRow.digest_date == day)
                .order_by(DigestEntryRow.rank)
            ).all()
            jobs = {
                j.paper_id: j
                for j in s.scalars(select(JobRow).where(JobRow.digest_date == day).order_by(JobRow.id))
            }
            workers = dict(s.execute(select(WorkerRow.id, WorkerRow.name)).all())
            entries = []
            for e, title in rows:
                j = jobs.get(e.paper_id)
                entries.append(
                    {
                        "paper_id": e.paper_id,
                        "title": title,
                        "rank": e.rank,
                        "upvotes": e.upvotes,
                        "status": e.status,
                        "reason": e.reason,
                        "decided_by": e.decided_by,
                        "job": None
                        if j is None
                        else {
                            "id": j.id,
                            "status": j.status,
                            "attempt": j.attempt,
                            "runner": j.runner,
                            "worker": workers.get(j.worker_id),
                            "started_at": j.started_at.isoformat() if j.started_at else None,
                            "finished_at": j.finished_at.isoformat() if j.finished_at else None,
                        },
                    }
                )
            run = s.scalars(select(RunRow).where(RunRow.digest_date == day).order_by(RunRow.id.desc()).limit(1)).first()
            return {
                "date": day.isoformat(),
                "run": None
                if run is None
                else {
                    "id": run.id,
                    "trigger": run.trigger,
                    "status": run.status,
                    "fetched": run.fetched,
                    "error": run.error,
                    "started_at": run.started_at.isoformat() if run.started_at else None,
                    "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                },
                "entries": entries,
            }

    def runs(self, limit: int = 60) -> list[dict[str, Any]]:
        with self._factory() as s:
            accepted = dict(
                s.execute(
                    select(DigestEntryRow.digest_date, func.count())
                    .where(DigestEntryRow.status == "accepted")
                    .group_by(DigestEntryRow.digest_date)
                ).all()
            )
            rejected = dict(
                s.execute(
                    select(DigestEntryRow.digest_date, func.count())
                    .where(DigestEntryRow.status == "rejected")
                    .group_by(DigestEntryRow.digest_date)
                ).all()
            )
            rows = s.scalars(select(RunRow).order_by(RunRow.id.desc()).limit(limit)).all()
            return [
                {
                    "id": r.id,
                    "date": r.digest_date.isoformat(),
                    "trigger": r.trigger,
                    "status": r.status,
                    "fetched": r.fetched,
                    "error": r.error,
                    "accepted": accepted.get(r.digest_date, 0),
                    "rejected": rejected.get(r.digest_date, 0),
                    "started_at": r.started_at.isoformat() if r.started_at else None,
                    "finished_at": r.finished_at.isoformat() if r.finished_at else None,
                }
                for r in rows
            ]

    def jobs(self, status: str | None, day: date | None, limit: int = 300) -> list[dict[str, Any]]:
        with self._factory() as s:
            q = (
                select(JobRow, PaperRow.title, WorkerRow.name)
                .join(PaperRow, PaperRow.id == JobRow.paper_id)
                .outerjoin(WorkerRow, WorkerRow.id == JobRow.worker_id)
            )
            if status:
                q = q.where(JobRow.status == status)
            if day:
                q = q.where(JobRow.digest_date == day)
            rows = s.execute(q.order_by(JobRow.id.desc()).limit(limit)).all()
            return [
                {
                    "id": j.id,
                    "date": j.digest_date.isoformat(),
                    "paper_id": j.paper_id,
                    "title": title,
                    "status": j.status,
                    "attempt": j.attempt,
                    "runner": j.runner,
                    "model": j.model,
                    "worker": wname,
                    "error": j.error,
                    "created_at": j.created_at.isoformat() if j.created_at else None,
                    "started_at": j.started_at.isoformat() if j.started_at else None,
                    "finished_at": j.finished_at.isoformat() if j.finished_at else None,
                }
                for j, title, wname in rows
            ]
