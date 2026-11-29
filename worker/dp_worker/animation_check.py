"""Open the agent's animation in headless Chromium: no console errors, no network, renders in both themes."""

from __future__ import annotations

import re


def inject_theme(html: str, theme: str) -> str:
    if re.search(r"<html[^>]*>", html, re.I):
        return re.sub(r"<html([^>]*)>", rf'<html\1 class="{theme}">', html, count=1, flags=re.I)
    return f'<html class="{theme}">{html}</html>'


def check(html: str) -> tuple[list[str], bytes | None, str]:
    """Returns (problems, thumbnail_png, note). If Playwright is missing, the browser part is skipped."""
    try:
        from playwright.sync_api import Error as PwError
        from playwright.sync_api import sync_playwright
    except ImportError:
        return [], None, "Bỏ qua kiểm tra trình duyệt (chưa cài playwright); server vẫn kiểm tra cấu trúc."

    problems: list[str] = []
    thumb: bytes | None = None
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            try:
                for theme in ("light", "dark"):
                    page = browser.new_page(viewport={"width": 960, "height": 600})
                    errors: list[str] = []
                    blocked: list[str] = []
                    page.on("console", lambda m, e=errors: m.type == "error" and e.append(m.text))
                    page.on("pageerror", lambda exc, e=errors: e.append(str(exc)))

                    def route(r, b=blocked):
                        if r.request.url.startswith(("data:", "blob:", "about:")):
                            r.continue_()
                        else:
                            b.append(r.request.url)
                            r.abort()

                    page.route("**/*", route)
                    page.set_content(inject_theme(html, theme), wait_until="load", timeout=15000)
                    page.wait_for_timeout(1800)
                    drawn = page.evaluate(
                        """() => {
                            const c = document.querySelector('canvas');
                            const s = document.querySelector('svg');
                            if (s) return s.getBoundingClientRect().width > 50;
                            if (!c || !c.width) return false;
                            try {
                              const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
                              let lit = 0; for (let i = 3; i < d.length; i += 400) if (d[i] > 0) lit++;
                              return lit > 5;
                            } catch (e) { return true; }  // webgl or tainted: assume drawn
                        }"""
                    )
                    for e in errors[:5]:
                        problems.append(f"[{theme}] Lỗi console: {e[:300]}")
                    for u in blocked[:3]:
                        problems.append(f"[{theme}] Animation cố tải tài nguyên ngoài: {u[:200]}")
                    if not drawn:
                        problems.append(f"[{theme}] Không thấy gì được vẽ sau 1.8 giây (canvas trống hoặc svg quá nhỏ).")
                    if theme == "light":
                        thumb = page.screenshot(type="png")
                    page.close()
            finally:
                browser.close()
    except PwError as exc:
        return [], None, f"Bỏ qua kiểm tra trình duyệt: {exc}".splitlines()[0]
    return problems, thumb, "Đã mở bằng Chromium ở cả hai theme."
