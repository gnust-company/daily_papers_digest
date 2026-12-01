"""Open the agent's animation in headless Chromium the way the reading page shows it, and check the "sheet" rules.

The page shows the animation at the reading column's width (about 320px on a phone, up to about 760px on a
desktop) with height = width / the aspect declared in `<meta name="dp-aspect">`. So we render it at 320 and
720px wide, in both themes, and report: console errors, network requests, overflow (scrollbars / clipping),
text too small to read on a phone, a background that ignores the theme, and an empty sheet.
"""

from __future__ import annotations

import base64
import re
from pathlib import Path

ASPECT_MIN, ASPECT_MAX, ASPECT_DEFAULT = 4 / 3, 2.0, 16 / 10
WIDTHS = (320, 720)
MIN_TEXT_PX = 10  # at 320px wide; checked with a little slack
SURFACE = {"light": "#ffffff", "dark": "#1b1a18"}  # card colour behind a transparent animation (styles.css --surface)
# Served through page.route (set_content would skip init scripts, so the canvas text hook would not run).
_URL = "http://dp-check.invalid/"

_ASPECT_META = re.compile(r"""<meta\b[^>]*\bname\s*=\s*["']?dp-aspect\b[^>]*>""", re.I)
_ASPECT_VALUE = re.compile(r"""\bcontent\s*=\s*["']\s*(\d+(?:\.\d+)?)\s*[:/]\s*(\d+(?:\.\d+)?)\s*["']""", re.I)

# Records the smallest on-screen size of text drawn on a <canvas> (DOM text is measured directly).
_CANVAS_FONT_HOOK = """(() => {
  window.__dpCanvasMin = null;
  const P = window.CanvasRenderingContext2D && CanvasRenderingContext2D.prototype;
  if (!P) return;
  for (const name of ['fillText', 'strokeText']) {
    const orig = P[name];
    P[name] = function (text, ...rest) {
      try {
        const m = /(\\d+(?:\\.\\d+)?)px/.exec(this.font || '');
        const t = this.getTransform ? this.getTransform() : { a: 1, b: 0 };
        const c = this.canvas;
        const css = c && c.width ? c.getBoundingClientRect().width / c.width : 1;
        const px = m ? +m[1] * Math.hypot(t.a, t.b) * css : 0;
        const s = String(text).trim();
        if (px >= 2 && this.globalAlpha > 0.1 && s && (!window.__dpCanvasMin || px < window.__dpCanvasMin[0])) window.__dpCanvasMin = [px, s.slice(0, 40)];
      } catch (e) {}
      return orig.call(this, text, ...rest);
    };
  }
})();"""

# Smallest visible text right now (canvas: text drawn during the next two frames), plus overflow.
# Text under 2px or nearly transparent is ignored: that is a label fading or zooming in, not a label.
_MEASURE = """async () => {
  window.__dpCanvasMin = null;
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  let min = null;
  const consider = (px, text) => { if (px >= 2 && (!min || px < min[0])) min = [px, text.slice(0, 40)]; };
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1 || r.right < 0 || r.bottom < 0 || r.left > innerWidth || r.top > innerHeight) return false;
    const cs = getComputedStyle(el);
    return cs.visibility !== 'hidden' && cs.display !== 'none' && +cs.opacity > 0.1;
  };
  for (const el of document.querySelectorAll('svg text')) {
    const t = el.textContent.trim();
    if (!t || !visible(el)) continue;
    const m = el.getScreenCTM();
    consider(parseFloat(getComputedStyle(el).fontSize) * (m ? Math.hypot(m.a, m.b) : 1), t);
  }
  const w = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) {
    const n = w.currentNode, t = n.textContent.trim(), el = n.parentElement;
    if (!t || !el || el.closest('svg, script, style, noscript') || !visible(el)) continue;
    consider(parseFloat(getComputedStyle(el).fontSize), t);
  }
  if (window.__dpCanvasMin) consider(window.__dpCanvasMin[0], window.__dpCanvasMin[1]);
  const d = document.documentElement, b = document.body || d;
  return {
    min,
    overX: Math.max(d.scrollWidth, b.scrollWidth) - innerWidth,
    overY: Math.max(d.scrollHeight, b.scrollHeight) - innerHeight,
  };
}"""

# Pixel statistics of a screenshot: dominant colour (background) share and luminance.
_PIXELS = """async (b64) => {
  const img = new Image();
  img.src = 'data:image/png;base64,' + b64;
  await img.decode();
  const c = document.createElement('canvas');
  c.width = img.width; c.height = img.height;
  const x = c.getContext('2d');
  x.drawImage(img, 0, 0);
  const d = x.getImageData(0, 0, c.width, c.height).data;
  const counts = new Map();
  let n = 0;
  for (let i = 0; i < d.length; i += 16) {
    const k = ((d[i] >> 4) << 8) | ((d[i + 1] >> 4) << 4) | (d[i + 2] >> 4);
    counts.set(k, (counts.get(k) || 0) + 1);
    n++;
  }
  let key = 0, top = 0;
  for (const [k, v] of counts) if (v > top) { top = v; key = k; }
  const r = (key >> 8) * 17, g = ((key >> 4) & 15) * 17, b = (key & 15) * 17;
  return { bgShare: top / n, bgLum: (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 };
}"""


def aspect_of(html: str) -> float | None:
    """Width/height from `<meta name="dp-aspect" content="16:10">`, None if missing or malformed."""
    tag = _ASPECT_META.search(html or "")
    m = _ASPECT_VALUE.search(tag.group(0)) if tag else None
    if not m or float(m.group(2)) == 0:
        return None
    return float(m.group(1)) / float(m.group(2))


def inject_theme(html: str, theme: str) -> str:
    if re.search(r"<html[^>]*>", html, re.I):
        return re.sub(r"<html([^>]*)>", rf'<html\1 class="{theme}">', html, count=1, flags=re.I)
    return f'<html class="{theme}">{html}</html>'


def _as_framed(html: str, theme: str) -> str:
    """Theme class on <html>, plus the card colour behind it (what a transparent animation sits on)."""
    doc = inject_theme(html, theme)
    style = f"<style>html{{background:{SURFACE[theme]}}}</style>"
    if re.search(r"<head[^>]*>", doc, re.I):
        return re.sub(r"(<head[^>]*>)", rf"\1{style}", doc, count=1, flags=re.I)
    return re.sub(r"(<html[^>]*>)", rf"\1<head>{style}</head>", doc, count=1, flags=re.I)


def check(html: str, shots_dir: Path | None = None) -> tuple[list[str], bytes | None, str]:
    """Returns (problems, thumbnail_png, note). If Playwright is missing, the browser part is skipped.

    With `shots_dir`, screenshots are saved there (anim-<width>-<theme>.png) so the agent can look at its work.
    """
    try:
        from playwright.sync_api import Error as PwError
        from playwright.sync_api import sync_playwright
    except ImportError:
        return [], None, "Bỏ qua kiểm tra trình duyệt (chưa cài playwright); server vẫn kiểm tra cấu trúc."

    aspect = aspect_of(html)
    aspect = min(ASPECT_MAX, max(ASPECT_MIN, aspect)) if aspect else ASPECT_DEFAULT
    problems: list[str] = []
    thumb: bytes | None = None
    shots: dict[tuple[int, str], bytes] = {}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                stats = browser.new_page()  # helper page for pixel statistics (no agent code runs here)
                bg: dict[str, float] = {}
                for width in WIDTHS:
                    height = round(width / aspect)
                    for theme in ("light", "dark"):
                        page = browser.new_page(viewport={"width": width, "height": height})
                        errors: list[str] = []
                        blocked: list[str] = []
                        page.on("console", lambda m, e=errors: m.type == "error" and e.append(m.text))
                        page.on("pageerror", lambda exc, e=errors: e.append(str(exc)))

                        doc = _as_framed(html, theme)

                        def route(r, b=blocked, doc=doc):
                            if r.request.url == _URL:
                                r.fulfill(status=200, content_type="text/html; charset=utf-8", body=doc)
                            elif r.request.url.startswith(("data:", "blob:", "about:")):
                                r.continue_()
                            else:
                                b.append(r.request.url)
                                r.abort()

                        page.route("**/*", route)
                        page.add_init_script(_CANVAS_FONT_HOOK)
                        page.goto(_URL, wait_until="load", timeout=15000)
                        page.wait_for_timeout(1700)
                        m = page.evaluate(_MEASURE)
                        page.wait_for_timeout(700)
                        m2 = page.evaluate(_MEASURE)
                        # Tiny text counts only if it is tiny at both moments (not a label mid-animation).
                        if not (m["min"] and m2["min"]):
                            m["min"] = None
                        elif m2["min"][0] > m["min"][0]:
                            m["min"] = m2["min"]
                        m["overX"], m["overY"] = max(m["overX"], m2["overX"]), max(m["overY"], m2["overY"])
                        png = page.screenshot(type="png")
                        page.close()
                        shots[(width, theme)] = png
                        px = stats.evaluate(_PIXELS, base64.b64encode(png).decode())
                        tag = f"[{width}px, {theme}]"

                        if width == WIDTHS[0]:  # errors and network are the same at every width
                            for e in errors[:5]:
                                problems.append(f"[{theme}] Lỗi console: {e[:300]}")
                            for u in blocked[:3]:
                                problems.append(f"[{theme}] Animation cố tải tài nguyên ngoài: {u[:200]}")
                        if m["overX"] > 2 or m["overY"] > 2:
                            problems.append(
                                f"{tag} Hình tràn khung {width}×{height} (thừa {max(0, m['overX'])}px ngang, "
                                f"{max(0, m['overY'])}px dọc): người đọc phải cuộn hoặc bị cắt. Mọi thứ phải co giãn theo khung."
                            )
                        if width == WIDTHS[0] and m["min"] and m["min"][0] < MIN_TEXT_PX - 0.5:
                            problems.append(
                                f"{tag} Chữ quá nhỏ trên điện thoại: “{m['min'][1]}” chỉ {m['min'][0]:.1f}px "
                                f"(cần ≥ {MIN_TEXT_PX}px ở chiều rộng {width}px). Tăng cỡ chữ hoặc bớt chữ trong hình."
                            )
                        if px["bgShare"] > 0.995:
                            problems.append(f"{tag} Khung gần như trống sau 2 giây: không thấy gì được vẽ.")
                        if width == WIDTHS[-1]:
                            bg[theme] = px["bgLum"]
                if bg.get("light", 1) - bg.get("dark", 0) < 0.3:
                    problems.append(
                        "Nền không đổi theo theme: ở theme tối nền vẫn sáng (hoặc ngược lại). "
                        "Định nghĩa màu cho :root.light và :root.dark, hoặc để nền trong suốt."
                    )
                thumb = shots.get((WIDTHS[-1], "light"))
            finally:
                browser.close()
    except PwError as exc:
        return [], None, f"Bỏ qua kiểm tra trình duyệt: {exc}".splitlines()[0]

    saved = ""
    if shots_dir is not None:
        try:
            shots_dir.mkdir(parents=True, exist_ok=True)
            for (w, theme), png in shots.items():
                (shots_dir / f"anim-{w}-{theme}.png").write_bytes(png)
            saved = f" Ảnh chụp: {shots_dir}/anim-<rộng>-<theme>.png."
        except OSError:
            pass
    sizes = ", ".join(f"{w}×{round(w / aspect)}" for w in WIDTHS)
    return problems, thumb, f"Đã mở bằng Chromium ở {sizes} (tỉ lệ {aspect:.2f}), cả hai theme.{saved}"
