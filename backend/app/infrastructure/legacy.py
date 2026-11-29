"""One-off import of the v1 archive (≈3k papers) as `legacy` content without animation."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

from sqlalchemy import select

from ..domain import rules
from .db.search import SqlSearchIndex
from .db.tables import DigestEntryRow, PaperContentRow, PaperRow, PaperTagRow, TagAliasRow, TagRow

if TYPE_CHECKING:
    from ..container import Container


def import_mock_dir(c: Container, root: Path) -> dict[str, int]:
    tags_json = json.loads((root / "tags.json").read_text())
    papers_dir = root / "papers"
    stats = {"papers": 0, "skipped": 0, "tags": 0}
    with c.session_factory() as s:
        # Canonical tags + aliases (keys are unique across both tables).
        key_to_tag: dict[str, int] = {}
        for t in s.scalars(select(TagRow)):
            key_to_tag[t.key] = t.id
        for a in s.scalars(select(TagAliasRow)):
            key_to_tag[a.key] = a.tag_id
        for t in tags_json:
            k = rules.tag_key(t["name"])
            if not k or k in key_to_tag:
                continue
            row = TagRow(name=t["name"][:80], key=k, status="approved")
            s.add(row)
            s.flush()
            key_to_tag[k] = row.id
            stats["tags"] += 1
            for alias in t.get("aliases", []):
                ak = rules.tag_key(alias)
                if ak and ak not in key_to_tag:
                    s.add(TagAliasRow(tag_id=row.id, alias=alias[:80], key=ak))
                    key_to_tag[ak] = row.id
        s.flush()

        existing = set(s.scalars(select(PaperRow.id)))
        records = []
        for f in sorted(papers_dir.glob("*.json")):
            p = json.loads(f.read_text())
            if p["id"] in existing or not rules.is_arxiv_id(p["id"]):
                stats["skipped"] += 1
                continue
            existing.add(p["id"])
            records.append(p)

        # Pass 1: papers (no ORM relationships are declared, so parents must be flushed first).
        for p in records:
            published = p.get("published")
            github = (p.get("links") or {}).get("github")
            s.add(
                PaperRow(
                    id=p["id"],
                    title=p["title"],
                    title_norm=rules.normalize_title(p["title"]),
                    authors=p.get("authors", []),
                    published_at=date.fromisoformat(published) if published else None,
                    abstract="",
                    github=github if github and github != "N/A" else None,
                    upvotes=int(p.get("upvotes") or 0),
                    first_digest_date=date.fromisoformat(p["date"]),
                )
            )
        s.flush()

        # Pass 2: content, tags, digest entries.
        per_day: dict[date, list[tuple[int, str]]] = {}
        for p in records:
            pid = p["id"]
            s.add(
                PaperContentRow(
                    paper_id=pid,
                    main_problem=p.get("main_problem", ""),
                    main_idea=p.get("main_idea", ""),
                    analogy=p.get("analogy", ""),
                    animation_html=None,
                    animation_caption="",
                    main_results=p.get("main_results", ""),
                    conclusion=p.get("conclusion", ""),
                    legacy=True,
                    runner="legacy",
                )
            )
            seen: set[int] = set()
            for name in p.get("tags", []):
                k = rules.tag_key(name)
                if not k:
                    continue
                tid = key_to_tag.get(k)
                if tid is None:
                    row = TagRow(name=name[:80], key=k, status="approved")
                    s.add(row)
                    s.flush()
                    tid = key_to_tag[k] = row.id
                    stats["tags"] += 1
                if tid in seen:
                    continue
                s.add(PaperTagRow(paper_id=pid, tag_id=tid, position=len(seen)))
                seen.add(tid)
            per_day.setdefault(date.fromisoformat(p["date"]), []).append((int(p.get("upvotes") or 0), pid))
            stats["papers"] += 1
        s.flush()
        for day, items in per_day.items():
            for rank, (up, pid) in enumerate(sorted(items, reverse=True), start=1):
                s.add(DigestEntryRow(digest_date=day, paper_id=pid, rank=rank, upvotes=up, status="accepted", decided_by="legacy"))
        s.flush()
        SqlSearchIndex(s).refresh(None)
        s.commit()
    c.read.invalidate()
    return stats
