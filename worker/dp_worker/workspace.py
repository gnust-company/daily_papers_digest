"""Per-job workspace: instructions, paper metadata and the full text fetched up front."""

from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import httpx

log = logging.getLogger(__name__)

MAX_MD_CHARS = 350_000

SKILL = """---
name: dp
description: Daily Papers job tool. Use `dp` to search/propose tags, check and submit the result, or reject the paper.
---

# dp

- `dp tags search "<query>"`: find existing tags (always do this before proposing).
- `dp tags propose "<Name>" --reason "<why>"`: create a pending tag when nothing fits.
- `dp tags rename "<Old>" "<New>" --reason "<why>"`: suggest a better name for an existing tag.
- `dp check`: validate result.json + animation.html (schema, headless browser, console errors).
- `dp submit`: check then submit. Success means the job is done.
- `dp reject --reason "<why>"`: refuse surveys or excluded topics.
"""


def html_to_markdown(html: str) -> str:
    """arXiv's LaTeXML HTML → compact markdown (math kept as alt text)."""
    from bs4 import BeautifulSoup
    from markdownify import markdownify

    soup = BeautifulSoup(html, "html.parser")
    for sel in ["nav", "header", "footer", "script", "style", ".ltx_page_footer", ".ltx_bibliography", "#header", ".package-alerts"]:
        for el in soup.select(sel):
            el.decompose()
    for m in soup.find_all("math"):
        m.replace_with(f" ${m.get('alttext', '')}$ ")
    root = soup.select_one("article") or soup.select_one(".ltx_page_content") or soup.body or soup
    md = markdownify(str(root), heading_style="ATX", strip=["img", "a"])
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md[:MAX_MD_CHARS]


def pdf_to_text(pdf: Path) -> str:
    import pymupdf

    with pymupdf.open(pdf) as doc:
        return "\n\n".join(page.get_text() for page in doc)[:MAX_MD_CHARS]


def fetch_fulltext(paper_id: str, dest: Path, client: httpx.Client) -> str:
    """Try arXiv HTML first, fall back to the PDF. Returns which source was used."""
    try:
        r = client.get(f"https://arxiv.org/html/{paper_id}", follow_redirects=True)
        if r.status_code == 200 and "ltx_" in r.text:
            (dest / "paper.md").write_text(html_to_markdown(r.text))
            return "arxiv-html"
    except httpx.HTTPError as exc:
        log.info("arXiv HTML unavailable for %s: %s", paper_id, exc)
    r = client.get(f"https://arxiv.org/pdf/{paper_id}", follow_redirects=True)
    r.raise_for_status()
    pdf = dest / "paper.pdf"
    pdf.write_bytes(r.content)
    (dest / "paper.md").write_text(pdf_to_text(pdf))
    return "pdf"


def prepare(base: Path, claim: dict[str, Any], client: httpx.Client | None = None) -> tuple[Path, str]:
    job_id = claim["job_id"]
    ws = base / f"job-{job_id}"
    if ws.exists():
        shutil.rmtree(ws)
    (ws / "tmp").mkdir(parents=True)
    (ws / "skills" / "dp").mkdir(parents=True)
    (ws / "AGENTS.md").write_text(claim["instructions"])
    (ws / "skills" / "dp" / "SKILL.md").write_text(SKILL)
    paper = claim["paper"]
    (ws / "paper.json").write_text(json.dumps(paper, ensure_ascii=False, indent=2))
    own = client is None
    client = client or httpx.Client(timeout=60, headers={"User-Agent": "daily-papers-worker/2"})
    try:
        source = fetch_fulltext(paper["id"], ws, client)
    finally:
        if own:
            client.close()
    # Kimi Code treats the nearest directory with .git as the project root (where AGENTS.md is read).
    subprocess.run(["git", "init", "-q"], cwd=ws, check=False, capture_output=True)
    return ws, source
