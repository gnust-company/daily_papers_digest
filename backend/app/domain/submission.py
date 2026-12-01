"""Validation of what an agent submits. Pure: tag existence is checked by the use case."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_EXTERNAL = re.compile(r"""(?:src|href)\s*=\s*["']?\s*(?:https?:)?//""", re.I)
_IMPORT = re.compile(r"""@import\s+url\(|import\s*\(\s*["']https?:""", re.I)
_ASPECT_META = re.compile(r"""<meta\b[^>]*\bname\s*=\s*["']?dp-aspect\b[^>]*>""", re.I)
_ASPECT_VALUE = re.compile(r"""\bcontent\s*=\s*["']\s*(\d+(?:\.\d+)?)\s*[:/]\s*(\d+(?:\.\d+)?)\s*["']""", re.I)

# The animation is shown at the reading column's width with height = width / aspect (frontend: Bits.tsx).
ASPECT_MIN, ASPECT_MAX, ASPECT_DEFAULT = 4 / 3, 2.0, 16 / 10


def animation_aspect(html: str) -> float | None:
    """Width/height from `<meta name="dp-aspect" content="16:10">`; None if missing or malformed."""
    tag = _ASPECT_META.search(html or "")
    m = _ASPECT_VALUE.search(tag.group(0)) if tag else None
    if not m or float(m.group(2)) == 0:
        return None
    return float(m.group(1)) / float(m.group(2))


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
        aspect = animation_aspect(html)
        if aspect is None:
            problems.append('Thiếu tỉ lệ khung: thêm `<meta name="dp-aspect" content="16:10">` vào <head> (từ 4:3 đến 2:1).')
        elif not ASPECT_MIN - 1e-3 <= aspect <= ASPECT_MAX + 1e-3:
            problems.append(f"Tỉ lệ khung {aspect:.2f} nằm ngoài khoảng cho phép 4:3 (1.33) đến 2:1 (2.0).")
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
