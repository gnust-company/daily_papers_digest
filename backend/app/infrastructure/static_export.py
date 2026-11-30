"""Static snapshot of the public site for GitHub Pages (the reader never calls the API).

Window: digest days in [end - window_days + 1, end], where `end` is the newest digest day
(today's digest day in the configured timezone). Older papers stay in Postgres and keep
serving as cache; they are just not published.

Output (shapes match the API, so the SPA renders them unchanged):
    index.json              one row per published digest entry (catalogue shape)
    tags.json               tags with counts within the window
    search.json             {paper_id: plain text of problem + idea} for client-side search
    papers/<id>.json        full paper (API /papers/{id} shape)
    animations/<id>.txt     agent animation, as text (never served as runnable HTML)
    meta.json               window, counts and a content hash (`version`) for change detection
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from ..domain import rules
from ..domain.models import EntryStatus
from .db.read_model import plain_summary
from .db.tables import DigestEntryRow, PaperContentRow, PaperRow, TagAliasRow, TagRow

if TYPE_CHECKING:
    from ..container import Container


def window_bounds(today: date, window_days: int) -> tuple[date, date]:
    end = rules.digest_date_for(today)
    return end - timedelta(days=window_days - 1), end


def _dump(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def export_site(c: Container, out: Path, window_days: int | None = None) -> dict[str, Any]:
    settings = c.settings.get()
    window = window_days or settings.public_window_days
    start, end = window_bounds(c.clock.today(settings.timezone), window)
    shown = [EntryStatus.ACCEPTED.value] + ([EntryStatus.REPEAT.value] if settings.show_repeats else [])

    if out.exists():
        shutil.rmtree(out)
    (out / "papers").mkdir(parents=True)

    with c.session_factory() as s:
        entries = s.execute(
            select(DigestEntryRow.digest_date, DigestEntryRow.paper_id, DigestEntryRow.rank)
            .join(PaperContentRow, PaperContentRow.paper_id == DigestEntryRow.paper_id)
            .where(DigestEntryRow.status.in_(shown), DigestEntryRow.digest_date.between(start, end))
            .order_by(DigestEntryRow.digest_date.desc(), DigestEntryRow.rank)
        ).all()
        ids = sorted({e.paper_id for e in entries})
        tags_by_paper = c.read._tags_by_paper(s, ids)
        papers = {p.id: p for p in s.scalars(select(PaperRow).where(PaperRow.id.in_(ids)))}
        contents = {x.paper_id: x for x in s.scalars(select(PaperContentRow).where(PaperContentRow.paper_id.in_(ids)))}
        aliases: dict[str, list[str]] = {}
        for tag_name, alias in s.execute(select(TagRow.name, TagAliasRow.alias).join(TagAliasRow, TagAliasRow.tag_id == TagRow.id)):
            aliases.setdefault(tag_name, []).append(alias)

    index, search = [], {}
    for e in entries:
        p, ct = papers[e.paper_id], contents[e.paper_id]
        index.append(
            {
                "id": p.id,
                "title": p.title,
                "date": e.digest_date.isoformat(),  # the digest day it was published on
                "upvotes": p.upvotes,
                "authors": list(p.authors or [])[:3],
                "more_authors": len(p.authors or []) > 3,
                "tags": tags_by_paper.get(p.id, []),
                "summary": plain_summary(ct.main_problem),
                "has_animation": ct.animation_html is not None,
            }
        )
    tag_counts: dict[str, int] = {}
    for pid in ids:
        p, ct = papers[pid], contents[pid]
        detail = c.read.paper(pid)
        if detail is None:  # no first_digest_date (should not happen for published entries)
            continue
        _dump(out / "papers" / f"{pid}.json", detail)
        if ct.animation_html is not None:
            (out / "animations").mkdir(exist_ok=True)
            (out / "animations" / f"{pid}.txt").write_text(ct.animation_html, encoding="utf-8")
        search[pid] = plain_summary(ct.main_problem + "\n" + ct.main_idea, 600)
        for t in tags_by_paper.get(pid, []):
            tag_counts[t] = tag_counts.get(t, 0) + 1

    tags = sorted(
        ({"name": n, "count": k, "aliases": aliases.get(n, []), "status": "approved"} for n, k in tag_counts.items()),
        key=lambda t: -t["count"],
    )
    _dump(out / "index.json", index)
    _dump(out / "tags.json", tags)
    _dump(out / "search.json", search)

    digest = hashlib.sha256()
    for f in sorted(out.rglob("*")):
        if f.is_file():
            digest.update(f.relative_to(out).as_posix().encode())
            digest.update(f.read_bytes())
    meta = {
        "version": digest.hexdigest()[:16],
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "window_days": window,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "papers": len(ids),
        "entries": len(index),
    }
    _dump(out / "meta.json", meta)
    return meta
