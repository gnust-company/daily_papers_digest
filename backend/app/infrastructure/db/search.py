"""Postgres full-text search over catalogued papers.

One `paper_search` row per paper holds a weighted tsvector:
  A  arXiv id, title, tag names
  B  main problem, main idea
  C  results, conclusion, analogy, authors

Text is folded with `unaccent` and the `simple` config (no stemming): the corpus mixes
Vietnamese prose with English terms, and Postgres has no Vietnamese dictionary. Folding
means "van de" finds "vấn đề" and "LoRA" finds "lora".

The index is maintained by the application (refresh after submit / tag change / import)
inside the same transaction as the change, so search never shows half-written papers.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

# Shared with the Alembic migration and the test fixtures.
DDL = [
    "CREATE EXTENSION IF NOT EXISTS unaccent",
    # unaccent() is STABLE (depends on search_path); the explicit dictionary makes this IMMUTABLE-safe.
    """
    CREATE OR REPLACE FUNCTION dp_fold(t text) RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
    AS $$ SELECT lower(public.unaccent('public.unaccent'::regdictionary, t)) $$
    """,
]

_REFRESH = """
INSERT INTO paper_search (paper_id, doc)
SELECT p.id,
       setweight(to_tsvector('simple', dp_fold(p.id || ' ' || p.title || ' ' || coalesce(tg.names, ''))), 'A')
    || setweight(to_tsvector('simple', dp_fold(c.main_problem || ' ' || c.main_idea)), 'B')
    || setweight(to_tsvector('simple', dp_fold(
           c.main_results || ' ' || c.conclusion || ' ' || coalesce(c.analogy, '') || ' ' || coalesce(au.names, '')
       )), 'C')
FROM papers p
JOIN paper_contents c ON c.paper_id = p.id
LEFT JOIN LATERAL (
    SELECT string_agg(t.name, ' ') AS names
    FROM paper_tags pt JOIN tags t ON t.id = pt.tag_id
    WHERE pt.paper_id = p.id
) tg ON true
LEFT JOIN LATERAL (
    SELECT string_agg(a, ' ') AS names FROM jsonb_array_elements_text(p.authors::jsonb) a
) au ON true
WHERE {where}
ON CONFLICT (paper_id) DO UPDATE SET doc = EXCLUDED.doc
"""

REFRESH_ALL = _REFRESH.format(where="true")

_TERM = re.compile(r"[^\W_]+", re.UNICODE)


class SqlSearchIndex:
    """Write side (lives in the unit of work)."""

    def __init__(self, s: Session):
        self.s = s

    def refresh(self, paper_ids: Sequence[str] | None = None) -> None:
        """Re-index the given papers, or every paper with content when None."""
        if paper_ids is None:
            self.s.execute(text(REFRESH_ALL))
        elif paper_ids:
            self.s.execute(text(_REFRESH.format(where="p.id = ANY(:ids)")), {"ids": list(paper_ids)})
        self.s.flush()

    def papers_with_tag(self, tag_id: int) -> list[str]:
        return list(self.s.scalars(text("SELECT paper_id FROM paper_tags WHERE tag_id = :t"), {"t": tag_id}))


def prefix_query(q: str) -> str:
    """User input → tsquery source: every word must match, last-typed words as prefixes.

    Only word characters reach to_tsquery, so operators in the input cannot break the query.
    Folding (accents, case) happens in SQL via dp_fold.
    """
    terms = _TERM.findall(q)[:12]
    return " & ".join(f"{t}:*" for t in terms)


SORTS = {"relevance", "newest", "upvotes"}


def search(
    s: Session,
    q: str,
    *,
    tags: Sequence[str] = (),
    start: date | None = None,
    end: date | None = None,
    sort: str = "relevance",
    limit: int = 30,
    offset: int = 0,
    facets: int = 12,
) -> tuple[int, list[tuple[str, float]], list[tuple[str, int]]]:
    """Catalogued papers matching every filter.

    Returns (total, [(paper_id, rank)] for the requested page, [(tag, count)] over all matches).
    All user input is bound as parameters; only fixed SQL fragments are interpolated.
    """
    tsq = prefix_query(q)
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    where = ["p.first_digest_date IS NOT NULL"]
    base = "papers p JOIN paper_contents c ON c.paper_id = p.id"
    rank = "0::real"
    if tsq:
        base += " JOIN paper_search ps ON ps.paper_id = p.id"
        params["tsq"] = tsq
        where.append("ps.doc @@ to_tsquery('simple', dp_fold(:tsq))")
        # Weights {D,C,B,A}: title/tag hits outrank body hits; flag 1 normalises by log(length).
        rank = "ts_rank('{0.1,0.3,0.6,1.0}', ps.doc, to_tsquery('simple', dp_fold(:tsq)), 1)"
    if start:
        where.append("p.first_digest_date >= :start")
        params["start"] = start
    if end:
        where.append("p.first_digest_date <= :end")
        params["end"] = end
    for i, name in enumerate(list(tags)[:6]):
        params[f"tag{i}"] = name
        where.append(
            "EXISTS (SELECT 1 FROM paper_tags pt JOIN tags t ON t.id = pt.tag_id "
            f"WHERE pt.paper_id = p.id AND t.name = :tag{i})"
        )
    if sort not in SORTS or (sort == "relevance" and not tsq):
        sort = "newest"
    order = {
        "relevance": "rank DESC, p.first_digest_date DESC, p.upvotes DESC",
        "newest": "p.first_digest_date DESC, p.upvotes DESC",
        "upvotes": "p.upvotes DESC, p.first_digest_date DESC",
    }[sort]
    cond = " AND ".join(where)
    rows = s.execute(
        text(f"SELECT p.id, {rank} AS rank FROM {base} WHERE {cond} ORDER BY {order}, p.id LIMIT :limit OFFSET :offset"),
        params,
    ).all()
    total = s.scalar(text(f"SELECT count(*) FROM {base} WHERE {cond}"), params) or 0
    tag_counts: list[tuple[str, int]] = []
    if facets:
        tag_counts = [
            (r.name, r.n)
            for r in s.execute(
                text(
                    f"SELECT t.name, count(*) AS n FROM {base} "
                    "JOIN paper_tags fpt ON fpt.paper_id = p.id JOIN tags t ON t.id = fpt.tag_id "
                    f"WHERE {cond} GROUP BY t.name ORDER BY n DESC, t.name LIMIT :facets"
                ),
                {**params, "facets": facets},
            )
        ]
    return total, [(r.id, float(r.rank)) for r in rows], tag_counts
