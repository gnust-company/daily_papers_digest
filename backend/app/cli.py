"""Admin CLI: `docker compose exec api dp-admin <command>`."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path

from . import config as cfg
from .container import build
from .domain import rules


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dp-admin")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("set-password", help="Đặt mật khẩu admin")
    w = sub.add_parser("create-worker", help="Tạo worker và in token (chỉ hiện một lần)")
    w.add_argument("name")
    e = sub.add_parser("ensure-worker", help="Đăng ký worker với token lấy từ biến môi trường DP_WORKER_TOKEN (idempotent)")
    e.add_argument("name")
    b = sub.add_parser("backfill", help="Chạy lại các ngày, vd: 2026-11-20 hoặc 2026-11-20..2026-11-25")
    b.add_argument("days", nargs="+")
    sub.add_parser("run-daily", help="Chạy lượt hằng ngày ngay (kèm chạy bù)")
    ex = sub.add_parser("export-static", help="Xuất dữ liệu tĩnh cho GitHub Pages (cửa sổ public_window_days)")
    ex.add_argument("out", type=Path)
    ex.add_argument("--window", type=int, default=None, help="số ngày, mặc định theo cài đặt public_window_days")
    st = sub.add_parser("set", help="Đổi một cài đặt, vd: dp-admin set public_window_days 365")
    st.add_argument("key")
    st.add_argument("value", help="giá trị JSON (số, true/false, chuỗi trong nháy kép) hoặc chuỗi thường")
    sub.add_parser("publish", help="Yêu cầu build lại trang GitHub Pages ngay")
    wm = sub.add_parser("worker-model", help="Đặt model cho một runner của worker, vd: dp-admin worker-model server kimi kimi-code/kimi-k2.7-code")
    wm.add_argument("worker")
    wm.add_argument("runner", choices=["kimi", "claude"])
    wm.add_argument("model", help='alias model; "" = model mặc định của CLI')
    wm.add_argument("--primary", action="store_true", help="bật runner này và đặt làm runner chính")
    imp = sub.add_parser("import-legacy", help="Nhập dữ liệu hệ thống cũ (JSON do frontend/scripts/build_mock_data.py sinh ra)")
    imp.add_argument("mock_dir", type=Path)
    args = ap.parse_args(argv)

    c = build(cfg.load())
    if args.cmd == "set-password":
        pw = getpass.getpass("Mật khẩu mới: ")
        c.auth.set_password(pw)
        print("Đã đặt mật khẩu admin.")
    elif args.cmd == "create-worker":
        worker, token = c.workers.create(args.name)
        print(f"Worker #{worker.id} {worker.name}\nDP_WORKER_TOKEN={token}\n(Lưu lại ngay: token chỉ hiện một lần.)")
    elif args.cmd == "ensure-worker":
        token = os.environ.get("DP_WORKER_TOKEN", "")
        worker, status = c.workers.ensure(args.name, token)
        print(f"Worker #{worker.id} {worker.name}: {status}")
    elif args.cmd == "backfill":
        days: list[date] = []
        for spec in args.days:
            if ".." in spec:
                a, z = spec.split("..", 1)
                days += rules.expand_dates(date.fromisoformat(a), date.fromisoformat(z))
            else:
                days.append(date.fromisoformat(spec))
        for run in c.digest.backfill(days):
            print(f"{run.digest_date}  {run.status.value}  lấy {run.fetched} bài  {run.error}")
    elif args.cmd == "run-daily":
        for run in c.digest.scheduled():
            print(f"{run.digest_date}  {run.trigger.value}  {run.status.value}  lấy {run.fetched} bài")
    elif args.cmd == "export-static":
        from .infrastructure.static_export import export_site

        print(json.dumps(export_site(c, args.out, args.window), ensure_ascii=False))
    elif args.cmd == "set":
        try:
            value = json.loads(args.value)
        except json.JSONDecodeError:
            value = args.value
        if args.key not in asdict(c.settings.get()):
            print(f"Không có cài đặt '{args.key}'", file=sys.stderr)
            return 2
        s = c.settings.update({args.key: value})
        print(f"{args.key} = {json.dumps(getattr(s, args.key), ensure_ascii=False, default=str)}")
    elif args.cmd == "publish":
        dispatch = getattr(c.publisher, "dispatch", None)
        if dispatch is None:
            print("Chưa cấu hình PAGES_DISPATCH_TOKEN", file=sys.stderr)
            return 1
        return 0 if dispatch("manual: dp-admin publish") else 1
    elif args.cmd == "worker-model":
        from .domain.models import RunnerConfig

        worker = next((x for x in c.workers.list() if x.name == args.worker), None)
        if worker is None:
            print(f"Không có worker '{args.worker}'", file=sys.stderr)
            return 2
        conf = worker.config
        rc = conf.runners.get(args.runner) or RunnerConfig()
        rc.model = args.model.strip()
        if args.primary:
            rc.enabled = True
            conf.order = [args.runner, *[r for r in conf.order if r != args.runner]]
        conf.runners[args.runner] = rc
        c.workers.update_config(worker.id, conf)
        print(f"{worker.name}: {args.runner} model={rc.model or '(mặc định)'} enabled={rc.enabled} order={' → '.join(conf.order)}")
    elif args.cmd == "import-legacy":
        from .infrastructure.legacy import import_mock_dir

        n = import_mock_dir(c, args.mock_dir)
        print(json.dumps(n, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
