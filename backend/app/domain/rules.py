"""Pure business rules. Everything here is deterministic and unit-testable."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from datetime import date, timedelta

from .models import DigestEntry, EntryStatus

_ARXIV_ID = re.compile(r"^\d{4}\.\d{4,5}$")


def is_arxiv_id(value: str) -> bool:
    return bool(_ARXIV_ID.match(value))


def fold(text: str) -> str:
    """Lowercase, strip accents and collapse whitespace (also maps đ → d)."""
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", text).strip().lower()


def normalize_title(title: str) -> str:
    """Cache key fallback when an arXiv id is missing: folded alphanumerics only."""
    return re.sub(r"[^a-z0-9]+", " ", fold(title)).strip()


def tag_key(name: str) -> str:
    """Key used to detect duplicate / aliased tags ('LLMs', 'llm', 'L.L.M.' → 'llm')."""
    k = re.sub(r"[^a-z0-9]+", "", fold(name))
    return k[:-1] if len(k) > 3 and k.endswith("s") else k


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", fold(name)).strip("-")


def prefilter_hit(title: str, keywords: Iterable[str]) -> str | None:
    """First exclusion keyword found as a whole word in the title, if any."""
    t = fold(title)
    for kw in keywords:
        k = fold(kw)
        if k and re.search(rf"\b{re.escape(k)}\b", t):
            return kw
    return None


def slots_to_fill(entries: Sequence[DigestEntry], target: int) -> list[DigestEntry]:
    """
    Candidates that should get a job now so that accepted + in-flight reaches
    `target`. Entries are taken in rank order; REPEAT, REJECTED and FAILED never
    count toward the target.
    """
    taken = sum(1 for e in entries if e.status in (EntryStatus.ACCEPTED, EntryStatus.QUEUED))
    free = max(0, target - taken)
    pending = sorted((e for e in entries if e.status == EntryStatus.CANDIDATE), key=lambda e: e.rank)
    return pending[:free]


def day_is_settled(entries: Sequence[DigestEntry], target: int) -> bool:
    """A day is finished when nothing is in flight and either it is full or out of candidates."""
    if any(e.status == EntryStatus.QUEUED for e in entries):
        return False
    accepted = sum(1 for e in entries if e.status == EntryStatus.ACCEPTED)
    return accepted >= target or not any(e.status == EntryStatus.CANDIDATE for e in entries)


def digest_date_for(today: date) -> date:
    """The scheduled run on day X catalogues HF's list for X-1 (a complete day)."""
    return today - timedelta(days=1)


def missing_dates(latest: date, window: int, completed: set[date]) -> list[date]:
    """Dates in (latest - window, latest] without a completed run, oldest first."""
    days = [latest - timedelta(days=i) for i in range(max(1, window))]
    return sorted(d for d in days if d not in completed)


def expand_dates(start: date, end: date, limit: int = 62) -> list[date]:
    if end < start:
        start, end = end, start
    n = (end - start).days + 1
    if n > limit:
        raise ValueError(f"Tối đa {limit} ngày mỗi lần chạy lại")
    return [start + timedelta(days=i) for i in range(n)]


def pick_runner(order: Sequence[str], usable: set[str], attempt: int) -> str | None:
    """Primary runner first, then rotate through fallbacks on later attempts."""
    ranked = [r for r in order if r in usable]
    if not ranked:
        return None
    return ranked[(attempt - 1) % len(ranked)]
