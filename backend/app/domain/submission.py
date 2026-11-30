"""Validation of what an agent submits. Pure: tag existence is checked by the use case."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_EXTERNAL = re.compile(r"""(?:src|href)\s*=\s*["']?\s*(?:https?:)?//""", re.I)
_IMPORT = re.compile(r"""@import\s+url\(|import\s*\(\s*["']https?:""", re.I)


@dataclass
class Submission:
    main_problem: str
    main_idea: str
    animation_html: str
    main_results: str
    conclusion: str
    tags: list[str]
    analogy: str = ""
    # Deprecated: `main_idea` is now the narration under the animation. Accepted but not required.
    animation_caption: str = ""
    thumbnail_png: bytes | None = None
    notes: dict = field(default_factory=dict)


MIN_CHARS = {
    "main_problem": 120,
    "main_idea": 160,
    "main_results": 80,
    "conclusion": 60,
}


def check(sub: Submission, *, animation_max_kb: int, min_tags: int = 2, max_tags: int = 8) -> list[str]:
    """Return human-readable problems (Vietnamese, shown to the agent). Empty list means OK."""
    problems: list[str] = []
    for name, n in MIN_CHARS.items():
        value = (getattr(sub, name) or "").strip()
        if len(value) < n:
            problems.append(f"`{name}` quá ngắn ({len(value)} ký tự, cần ≥ {n}).")

    html = sub.animation_html or ""
    size_kb = len(html.encode()) / 1024
    if not html.strip():
        problems.append("Thiếu `animation_html`: mọi bài đều bắt buộc có animation.")
    else:
        if size_kb > animation_max_kb:
            problems.append(f"Animation nặng {size_kb:.0f} KB, giới hạn {animation_max_kb} KB.")
        low = html.lower()
        if "<html" not in low:
            problems.append("Animation phải là một tài liệu HTML đầy đủ (có thẻ <html>).")
        if "<canvas" not in low and "<svg" not in low:
            problems.append("Animation nên vẽ bằng <canvas> hoặc <svg>.")
        if _EXTERNAL.search(html) or _IMPORT.search(html):
            problems.append("Animation không được tải tài nguyên từ bên ngoài (script/css/font/ảnh qua http). Hãy nhúng hết vào file.")

    tags = [t.strip() for t in sub.tags if t.strip()]
    if len(tags) < min_tags or len(tags) > max_tags:
        problems.append(f"Cần {min_tags}–{max_tags} tag, đang có {len(tags)}.")
    if len({t.lower() for t in tags}) != len(tags):
        problems.append("Danh sách tag bị trùng.")
    return problems
