"""Hugging Face daily papers client (implements PaperSource) and the system clock."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import httpx

from ..domain import rules
from ..domain.models import Paper

HF_DAILY = "https://huggingface.co/api/daily_papers"


class HuggingFaceSource:
    def __init__(self, client: httpx.Client | None = None, timeout: float = 30.0):
        self._client = client or httpx.Client(timeout=timeout, headers={"User-Agent": "daily-papers/2"})

    def daily(self, day: date) -> list[Paper]:
        resp = self._client.get(HF_DAILY, params={"date": day.isoformat(), "limit": 100})
        resp.raise_for_status()
        out: list[Paper] = []
        seen: set[str] = set()
        for item in resp.json():
            p = item.get("paper") or {}
            pid = str(p.get("id") or "").strip()
            if not pid or pid in seen or not rules.is_arxiv_id(pid):
                continue
            seen.add(pid)
            published = p.get("publishedAt")
            github = p.get("githubRepo") or None
            out.append(
                Paper(
                    id=pid,
                    title=" ".join(str(p.get("title") or item.get("title") or "").split()),
                    authors=[a.get("name", "") for a in p.get("authors", []) if a.get("name")],
                    upvotes=int(p.get("upvotes") or 0),
                    published_at=date.fromisoformat(published[:10]) if published else None,
                    abstract=(p.get("summary") or "").strip(),
                    github=github if github and github != "N/A" else None,
                    project_page=p.get("projectPage") or None,
                )
            )
        return out


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)

    def today(self, tz: str) -> date:
        return datetime.now(ZoneInfo(tz)).date()
