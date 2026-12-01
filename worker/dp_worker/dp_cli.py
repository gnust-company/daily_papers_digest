"""
`dp`: the only tool the agent needs. Talks to the server with the per-job token.

    dp tags search "<query>"
    dp tags propose "<Name>" --reason "..."
    dp tags rename "<Old>" "<New>" --reason "..."
    dp check   [--result result.json] [--animation animation.html]
    dp submit  [--result result.json] [--animation animation.html]
    dp reject  --reason "..."
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
from pathlib import Path

import httpx

from . import animation_check


def _client() -> httpx.Client:
    server, token = os.environ.get("DP_SERVER"), os.environ.get("DP_JOB_TOKEN")
    if not server or not token:
        sys.exit("dp: thiếu DP_SERVER / DP_JOB_TOKEN (lệnh này chỉ chạy bên trong một job).")
    return httpx.Client(base_url=server, headers={"Authorization": f"Bearer {token}"}, timeout=60)


def _die(resp: httpx.Response) -> None:
    try:
        body = resp.json()
    except ValueError:
        body = {"detail": resp.text[:500]}
    print(f"✗ {body.get('detail', resp.status_code)}")
    for p in body.get("problems", []):
        print(f"  - {p}")
    sys.exit(1)


def _load(result: str, animation: str) -> dict:
    ws = Path(os.environ.get("DP_WORKSPACE", "."))
    rpath, apath = ws / result, ws / animation
    if not rpath.exists():
        sys.exit(f"✗ Chưa có {result}")
    try:
        data = json.loads(rpath.read_text())
    except json.JSONDecodeError as exc:
        sys.exit(f"✗ {result} không phải JSON hợp lệ: {exc}")
    if apath.exists():
        data["animation_html"] = apath.read_text()
    elif not data.get("animation_html"):
        sys.exit(f"✗ Chưa có {animation} (animation là bắt buộc)")
    allowed = {"main_problem", "main_idea", "analogy", "animation_html", "animation_caption", "main_results", "conclusion", "tags"}
    unknown = set(data) - allowed
    if unknown:
        print(f"! Bỏ qua trường không dùng: {', '.join(sorted(unknown))}")
    return {k: v for k, v in data.items() if k in allowed}


def _check(c: httpx.Client, body: dict) -> tuple[bool, bytes | None]:
    local, thumb, note = animation_check.check(body.get("animation_html", ""), Path("check"))
    print(f"· {note}")
    r = c.post("/api/job/check", json=body)
    if r.status_code >= 400:
        _die(r)
    problems = local + r.json()["problems"]
    if problems:
        print("✗ Cần sửa:")
        for p in problems:
            print(f"  - {p}")
        return False, None
    print("✓ Hợp lệ.")
    return True, thumb


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dp", description="Công cụ của job Daily Papers")
    sub = ap.add_subparsers(dest="cmd", required=True)
    tags = sub.add_parser("tags").add_subparsers(dest="tcmd", required=True)
    s = tags.add_parser("search")
    s.add_argument("query", nargs="?", default="")
    p = tags.add_parser("propose")
    p.add_argument("name")
    p.add_argument("--reason", required=True)
    rn = tags.add_parser("rename")
    rn.add_argument("current")
    rn.add_argument("new_name")
    rn.add_argument("--reason", required=True)
    for name in ("check", "submit"):
        x = sub.add_parser(name)
        x.add_argument("--result", default="result.json")
        x.add_argument("--animation", default="animation.html")
    rj = sub.add_parser("reject")
    rj.add_argument("--reason", required=True)
    a = ap.parse_args(argv)

    c = _client()
    if a.cmd == "tags" and a.tcmd == "search":
        r = c.get("/api/job/tags/search", params={"q": a.query})
        if r.status_code >= 400:
            _die(r)
        rows = r.json()
        if not rows:
            print("(không có tag nào khớp; nếu thật sự cần, dùng `dp tags propose`)")
        for t in rows:
            alias = f"  (cũng gọi: {', '.join(t['aliases'][:4])})" if t["aliases"] else ""
            pending = " [chờ duyệt]" if t["status"] == "pending" else ""
            print(f"{t['name']}{pending} · {t['count']} bài{alias}")
    elif a.cmd == "tags" and a.tcmd == "propose":
        r = c.post("/api/job/tags/propose", json={"name": a.name, "reason": a.reason})
        if r.status_code >= 400:
            _die(r)
        print(f"✓ Đã tạo tag “{r.json()['name']}” (chờ admin duyệt, dùng được ngay).")
    elif a.cmd == "tags" and a.tcmd == "rename":
        r = c.post("/api/job/tags/rename", json={"current": a.current, "new_name": a.new_name, "reason": a.reason})
        if r.status_code >= 400:
            _die(r)
        print("✓ Đã gửi đề nghị đổi tên cho admin.")
    elif a.cmd == "check":
        ok, _ = _check(c, _load(a.result, a.animation))
        return 0 if ok else 1
    elif a.cmd == "submit":
        body = _load(a.result, a.animation)
        ok, thumb = _check(c, body)
        if not ok:
            return 1
        if thumb:
            body["thumbnail_png_b64"] = base64.b64encode(thumb).decode()
        r = c.post("/api/job/submit", json=body)
        if r.status_code >= 400:
            _die(r)
        print("✓ Đã nộp. Việc của bạn đã xong, có thể dừng.")
    elif a.cmd == "reject":
        r = c.post("/api/job/reject", json={"reason": a.reason})
        if r.status_code >= 400:
            _die(r)
        print("✓ Đã từ chối bài này. Việc của bạn đã xong.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
