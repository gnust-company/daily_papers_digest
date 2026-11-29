"""Claude Code (`claude`). Tools are allow-listed: only `dp` in the shell, plus file read/write."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from .base import LogLine, Runner

ALLOWED_TOOLS = "Bash(dp:*) Bash(dp *) Read Write Edit Glob Grep"


class ClaudeRunner(Runner):
    name = "claude"
    binary = "claude"
    login_hint = "claude   rồi gõ /login   (hoặc đặt CLAUDE_CODE_OAUTH_TOKEN tạo bằng `claude setup-token`)"

    def command(self, prompt: str, model: str, extra_args: list[str]) -> list[str]:
        cmd = [self.binary, "-p", prompt, "--output-format", "stream-json", "--verbose"]
        if model:
            cmd += ["--model", model]
        # Single string argument: --allowedTools is variadic, keep it last before extra args.
        return cmd + list(extra_args) + ["--allowedTools", ALLOWED_TOOLS]

    def prepare(self, workspace: Path) -> None:
        link = workspace / "CLAUDE.md"
        if not link.exists():
            link.symlink_to("AGENTS.md")

    def auth_status(self) -> tuple[bool | None, str]:
        if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") or os.environ.get("ANTHROPIC_API_KEY"):
            return True, "Dùng token/API key từ biến môi trường"
        try:
            out = subprocess.run([self.binary, "auth", "status", "--json"], capture_output=True, text=True, timeout=30)
            data = json.loads(out.stdout or "{}")
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            return None, f"Không đọc được trạng thái: {exc}"
        ok = bool(data.get("loggedIn"))
        return ok, "Đã đăng nhập" if ok else f"Chưa đăng nhập → chạy `{self.login_hint}`"

    def parse(self, line: str) -> list[LogLine]:
        obj = self._json(line)
        if obj is None:
            return [("log", self._short(line))] if line.strip() else []
        t = obj.get("type")
        out: list[LogLine] = []
        if t == "system" and obj.get("subtype") == "init":
            out.append(("info", f"Claude Code · model {obj.get('model', '?')}"))
        elif t == "assistant":
            for block in (obj.get("message") or {}).get("content") or []:
                if block.get("type") == "text" and block.get("text"):
                    out.append(("log", self._short(block["text"], 1500)))
                elif block.get("type") == "tool_use":
                    inp = block.get("input") or {}
                    arg = inp.get("command") or inp.get("file_path") or inp.get("pattern") or json.dumps(inp, ensure_ascii=False)
                    out.append(("tool", f"{block.get('name', '?')}: {self._short(arg, 300)}"))
        elif t == "user":
            for block in (obj.get("message") or {}).get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("is_error"):
                    out.append(("error", self._short(str(block.get("content")), 400)))
        elif t == "result":
            cost = obj.get("total_cost_usd")
            out.append(("info", f"Kết thúc: {obj.get('subtype')} · {obj.get('num_turns', '?')} lượt · {obj.get('duration_ms', 0) / 1000:.0f}s" + (f" · ${cost:.3f}" if cost else "")))
        return out
