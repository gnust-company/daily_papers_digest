"""Admin CLI: `docker compose exec api dp-admin <command>`."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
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
    elif args.cmd == "import-legacy":
        from .infrastructure.legacy import import_mock_dir

        n = import_mock_dir(c, args.mock_dir)
        print(json.dumps(n, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
