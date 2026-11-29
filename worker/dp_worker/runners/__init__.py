from .base import Report, Runner
from .claude import ClaudeRunner
from .kimi import KimiRunner

RUNNERS: dict[str, Runner] = {r.name: r for r in (KimiRunner(), ClaudeRunner())}

__all__ = ["RUNNERS", "Report", "Runner"]
