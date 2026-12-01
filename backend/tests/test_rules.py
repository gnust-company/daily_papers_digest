from datetime import date

import pytest

from app.domain import rules
from app.domain.models import DigestEntry, EntryStatus as S


def e(pid: str, rank: int, status: S) -> DigestEntry:
    return DigestEntry(date(2026, 11, 28), pid, rank, 100 - rank, status)


def test_slots_fill_up_to_target_in_rank_order():
    entries = [e("a", 1, S.ACCEPTED), e("b", 2, S.REJECTED), e("c", 3, S.CANDIDATE), e("d", 4, S.QUEUED), e("x", 5, S.CANDIDATE), e("y", 6, S.CANDIDATE)]
    assert [x.paper_id for x in rules.slots_to_fill(entries, 4)] == ["c", "x"]


def test_repeats_and_failures_do_not_take_slots():
    entries = [e("a", 1, S.REPEAT), e("b", 2, S.FAILED), e("c", 3, S.CANDIDATE)]
    assert [x.paper_id for x in rules.slots_to_fill(entries, 1)] == ["c"]


def test_day_settled_when_full_or_out_of_candidates():
    assert not rules.day_is_settled([e("a", 1, S.QUEUED)], 1)
    assert rules.day_is_settled([e("a", 1, S.ACCEPTED), e("b", 2, S.CANDIDATE)], 1)
    assert rules.day_is_settled([e("a", 1, S.REJECTED)], 10)


def test_missing_dates_and_expand():
    latest = date(2026, 11, 28)
    assert rules.missing_dates(latest, 3, {date(2026, 11, 27)}) == [date(2026, 11, 26), date(2026, 11, 28)]
    assert len(rules.expand_dates(date(2026, 11, 1), date(2026, 11, 30))) == 30
    with pytest.raises(ValueError):
        rules.expand_dates(date(2026, 1, 1), date(2026, 12, 31))


def test_prefilter_whole_words_and_accents():
    assert rules.prefilter_hit("A Survey of Agentic Memory", ["survey"]) == "survey"
    assert rules.prefilter_hit("Surveyor robots", ["survey"]) is None


def test_tag_key_merges_plurals_and_punctuation():
    assert rules.tag_key("LLMs") == rules.tag_key("llm") == rules.tag_key("L.L.M.")
    assert rules.tag_key("Tool-Use Agents") == rules.tag_key("tool use agent")


def test_pick_runner_rotates_on_retry():
    assert rules.pick_runner(["kimi", "claude"], {"kimi", "claude"}, 1) == "kimi"
    assert rules.pick_runner(["kimi", "claude"], {"kimi", "claude"}, 2) == "claude"
    assert rules.pick_runner(["kimi", "claude"], {"claude"}, 1) == "claude"
    assert rules.pick_runner(["kimi"], set(), 1) is None


def test_main_idea_is_the_animation_narration():
    """No separate caption: main_idea is written as the walkthrough under the animation."""
    from app.application.instructions import render
    from app.domain.models import AppSettings
    from app.domain.submission import Submission, check

    html = '<html><head><meta name="dp-aspect" content="16:10"></head><body><canvas></canvas></body></html>'
    sub = Submission("P" * 130, "I" * 170, html, "R" * 90, "K" * 70, ["A", "B"])
    assert check(sub, animation_max_kb=200) == []

    class P:  # only `id` is used by the template
        id = "2611.00001"

    text = render(AppSettings(), P())
    assert "animation_caption" not in text
    assert "Vẽ gì là do bạn quyết định" in text
    assert "dp-aspect" in text
    assert "2–5" not in text  # no imposed step structure


def test_animation_aspect_is_required_and_bounded():
    from app.domain.submission import Submission, animation_aspect, check

    def problems(head: str) -> list[str]:
        html = f"<html><head>{head}</head><body><svg></svg></body></html>"
        return check(Submission("P" * 130, "I" * 170, html, "R" * 90, "K" * 70, ["A", "B"]), animation_max_kb=200)

    assert animation_aspect('<meta content="3:2" name="dp-aspect">') == 1.5
    assert animation_aspect("<meta name='dp-aspect' content='16 / 9'>") == 16 / 9
    assert problems('<meta name="dp-aspect" content="16:10">') == []
    assert any("Thiếu tỉ lệ" in p for p in problems(""))
    assert any("ngoài khoảng" in p for p in problems('<meta name="dp-aspect" content="1:1">'))
    assert any("ngoài khoảng" in p for p in problems('<meta name="dp-aspect" content="3:1">'))
