from dp_worker.animation_check import inject_theme
from dp_worker.runners import RUNNERS
from dp_worker.workspace import html_to_markdown

KIMI_STREAM = [
    '{"role":"meta","type":"system.version","version":"2.5.3"}',
    '{"role":"assistant","tool_calls":[{"type":"function","id":"t1","function":{"name":"Bash","arguments":"{\\"command\\":\\"dp tags search agent\\"}"}}]}',
    '{"role":"tool","tool_call_id":"t1","content":"Agents · 12 bài\\n"}',
    '{"role":"assistant","content":"xong"}',
    '{"role":"meta","type":"session.resume_hint","session_id":"session_x"}',
]


def test_kimi_command_never_combines_prompt_with_auto():
    cmd = RUNNERS["kimi"].command("do it", "kimi-k2.5", [])
    assert cmd[:3] == ["kimi", "-p", "do it"] and "--auto" not in cmd and "--yolo" not in cmd
    assert cmd[cmd.index("-m") + 1] == "kimi-k2.5"


def test_kimi_stream_parsing():
    out = [x for line in KIMI_STREAM for x in RUNNERS["kimi"].parse(line)]
    assert ("tool", "Bash: dp tags search agent") in out
    assert ("log", "xong") in out
    assert out[-1][0] == "info"


def test_claude_allowlist_is_last_and_single_argument():
    cmd = RUNNERS["claude"].command("do it", "sonnet", ["--max-budget", "1"])
    assert cmd[-2] == "--allowedTools" and "Bash(dp:*)" in cmd[-1] and "WebFetch" not in cmd[-1]
    assert cmd[:3] == ["claude", "-p", "do it"]


def test_claude_stream_parsing():
    line = '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Bash","input":{"command":"dp submit"}}]}}'
    assert RUNNERS["claude"].parse(line) == [("tool", "Bash: dp submit")]


def test_theme_injection_and_markdown():
    assert '<html lang="vi" class="dark">' in inject_theme('<html lang="vi"><body></body></html>', "dark")
    md = html_to_markdown('<html><body><nav>x</nav><article><h2>Intro</h2><p>A <math alttext="x^2"></math> b</p></article></body></html>')
    assert "## Intro" in md and "$x^2$" in md and "x\n" not in md.split("Intro")[0]


def test_animation_aspect_and_framing():
    from dp_worker.animation_check import _as_framed, aspect_of

    assert aspect_of('<meta name="dp-aspect" content="16:10">') == 1.6
    assert aspect_of('<meta content="4/3" name=dp-aspect>') == 4 / 3
    assert aspect_of("<meta name='viewport' content='16:10'>") is None
    framed = _as_framed("<html><head><title>x</title></head><body></body></html>", "dark")
    assert '<html class="dark">' in framed and framed.index("background:#1b1a18") < framed.index("<title>")
