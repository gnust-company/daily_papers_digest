"""`dp-worker start | doctor | login <runner>`."""

from __future__ import annotations

import argparse
import logging
import os
import sys

from .runners import RUNNERS


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dp-worker")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("start", help="Chạy daemon (cần DP_SERVER, DP_WORKER_TOKEN)")
    sub.add_parser("doctor", help="Kiểm tra CLI nào đã cài và đã đăng nhập")
    lg = sub.add_parser("login", help="Đăng nhập một CLI (chạy bên trong container)")
    lg.add_argument("runner", choices=sorted(RUNNERS))
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if a.cmd == "start":
        import time

        from .config import MissingToken, WorkerEnv
        from .daemon import Daemon

        while True:  # idle instead of crash-looping under `restart: unless-stopped`
            try:
                env = WorkerEnv.load()
                break
            except MissingToken as exc:
                logging.warning("%s Đang chờ…", exc)
                time.sleep(60)
        Daemon(env).run_forever()
    elif a.cmd == "doctor":
        bad = 0
        for name, r in RUNNERS.items():
            rep = r.report(check_auth=True)
            mark = "✓" if rep.installed and rep.auth_ok else ("·" if not rep.installed else "✗")
            print(f"{mark} {name:7} {rep.version or '-':28} {rep.detail}")
            bad += rep.installed and rep.auth_ok is False
        return 1 if bad else 0
    elif a.cmd == "login":
        r = RUNNERS[a.runner]
        print(f"Đăng nhập {a.runner}: {r.login_hint}")
        cmd = ["kimi", "login"] if a.runner == "kimi" else ["claude"]
        os.execvp(cmd[0], cmd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
