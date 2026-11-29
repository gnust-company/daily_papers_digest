"""Kimi Code (`kimi`). Prompt mode already auto-approves; `--auto/--yolo` are rejected with `-p`."""

from __future__ import annotations

import json
import subprocess

from .base import LogLine, Runner


class KimiRunner(Runner):
    name = "kimi"
    binary = "kimi"
    login_hint = "kimi login   (device code: mở URL in ra trên bất kỳ thiết bị nào)"

    def command(self, prompt: str, model: str, extra_args: list[str]) -> list[str]:
        cmd = [self.binary, "-p", prompt, "--output-format", "stream-json", "--skills-dir", "skills"]
        if model:
            cmd += ["-m", model]
        return cmd + list(extra_args)

    def auth_status(self) -> tuple[bool | None, str]:
        # No status subcommand: a one-word prompt is the cheapest reliable probe (exit 1 = auth not ready).
        try:
            out = subprocess.run(
                [self.binary, "-p", "Reply with exactly: OK", "--output-format", "text"],
                capture_output=True, text=True, timeout=120, cwd=self._home(),
            )
        except subprocess.TimeoutExpired:
            return None, "Kiểm tra đăng nhập quá 120 giây"
        except OSError as exc:
            return False, str(exc)
        if out.returncode == 0:
            return True, "Đã đăng nhập"
        tail = (out.stderr or out.stdout).strip().splitlines()[-1:] or [""]
        return False, f"Chưa đăng nhập hoặc lỗi: {tail[0][:200]} → chạy `{self.login_hint}`"

    def parse(self, line: str) -> list[LogLine]:
        obj = self._json(line)
        if obj is None:
            return [("log", self._short(line))] if line.strip() else []
        role = obj.get("role")
        out: list[LogLine] = []
        if role == "assistant":
            content = obj.get("content")
            if isinstance(content, list):
                content = " ".join(c.get("text", "") for c in content if isinstance(c, dict))
            if content:
                out.append(("log", self._short(content, 1500)))
            for call in obj.get("tool_calls") or []:
                fn = call.get("function") or {}
                args = fn.get("arguments", "")
                try:
                    parsed = json.loads(args) if isinstance(args, str) else args
                    args = parsed.get("command") or parsed.get("path") or parsed.get("file_path") or json.dumps(parsed, ensure_ascii=False)
                except (ValueError, AttributeError):
                    pass
                out.append(("tool", f"{fn.get('name', '?')}: {self._short(args, 300)}"))
        elif role == "tool":
            text = obj.get("content", "")
            if isinstance(text, str) and ("error" in text.lower()[:200] or "lỗi" in text.lower()[:200]):
                out.append(("error", self._short(text, 400)))
        elif role == "meta" and obj.get("type") == "session.resume_hint":
            out.append(("info", f"Phiên Kimi: {obj.get('session_id', '')}"))
        return out
