from datetime import date

import pytest

from app.domain.errors import ValidationFailed
from app.domain.models import EntryStatus, JobStatus, RunStatus, RunTrigger, Tag

from .conftest import good_submission, paper

D1 = date(2026, 11, 27)
D2 = date(2026, 11, 28)


def statuses(c, day):
    with c.jobs._uow() as uow:  # read through the same port the services use
        return {e.paper_id: e.status for e in uow.digest.entries(day)}


def set_n(c, n):
    c.settings.update({"papers_per_day": n})


def seed_tags(c, *names):
    with c.jobs._uow() as uow:
        for n in names:
            uow.tags.add(Tag(n))
        uow.commit()


def finish(c, w, tags=("Agents", "Benchmark")):
    claim = c.jobs.claim(w)
    assert claim is not None
    job = c.jobs.job_for_token(claim.token)
    c.jobs.submit(job, good_submission(list(tags)))
    return claim


def test_run_day_queues_top_n_and_prefilters(env):
    c, src, _ = env
    set_n(c, 2)
    src.days[D1] = [paper("2611.00001", 50), paper("2611.00002", 40, "A Survey of Things"), paper("2611.00003", 30), paper("2611.00004", 5)]
    run = c.digest.run_day(D1, RunTrigger.MANUAL)
    assert run.fetched == 3  # below min_upvotes dropped
    st = statuses(c, D1)
    assert st == {"2611.00001": EntryStatus.QUEUED, "2611.00002": EntryStatus.REJECTED, "2611.00003": EntryStatus.QUEUED}


def test_reject_pulls_next_candidate_and_day_settles(env, worker):
    c, src, _ = env
    w, _ = worker
    set_n(c, 1)
    seed_tags(c, "Agents", "Benchmark")
    src.days[D1] = [paper("2611.00001", 50), paper("2611.00002", 40), paper("2611.00003", 30)]
    c.digest.run_day(D1, RunTrigger.MANUAL)

    claim = c.jobs.claim(w)
    c.jobs.reject(c.jobs.job_for_token(claim.token), "Bài tổng quan, không có phương pháp mới.")
    assert statuses(c, D1)["2611.00002"] == EntryStatus.QUEUED

    finish(c, w)
    st = statuses(c, D1)
    assert st["2611.00002"] == EntryStatus.ACCEPTED and st["2611.00003"] == EntryStatus.CANDIDATE
    with c.jobs._uow() as uow:
        assert uow.runs.latest(D1).status == RunStatus.DONE


def test_rerun_same_day_refreshes_upvotes_without_new_jobs(env, worker):
    c, src, _ = env
    w, _ = worker
    set_n(c, 1)
    seed_tags(c, "Agents", "Benchmark")
    src.days[D1] = [paper("2611.00001", 50)]
    c.digest.run_day(D1, RunTrigger.MANUAL)
    finish(c, w)

    src.days[D1] = [paper("2611.00001", 77)]
    c.digest.run_day(D1, RunTrigger.BACKFILL)
    with c.jobs._uow() as uow:
        assert uow.papers.get("2611.00001").upvotes == 77
        assert len(uow.jobs.list(None, D1, 50)) == 1
    assert statuses(c, D1)["2611.00001"] == EntryStatus.ACCEPTED
    assert c.read.paper("2611.00001")["main_problem"] == "P" * 130  # content unchanged


def test_repeat_on_new_day_updates_upvotes_and_frees_the_slot(env, worker):
    c, src, _ = env
    w, _ = worker
    set_n(c, 1)
    seed_tags(c, "Agents", "Benchmark")
    src.days[D1] = [paper("2611.00001", 50)]
    c.digest.run_day(D1, RunTrigger.MANUAL)
    finish(c, w)

    src.days[D2] = [paper("2611.00001", 120), paper("2611.00009", 60)]
    c.digest.run_day(D2, RunTrigger.MANUAL)
    st = statuses(c, D2)
    assert st == {"2611.00001": EntryStatus.REPEAT, "2611.00009": EntryStatus.QUEUED}
    with c.jobs._uow() as uow:
        p = uow.papers.get("2611.00001")
        assert p.upvotes == 120 and p.first_digest_date == D1


def test_fail_retries_then_gives_up_and_moves_on(env, worker):
    c, src, _ = env
    w, _ = worker
    set_n(c, 1)
    c.settings.update({"max_attempts": 2})
    src.days[D1] = [paper("2611.00001", 50), paper("2611.00002", 40)]
    c.digest.run_day(D1, RunTrigger.MANUAL)
    for _ in range(2):
        claim = c.jobs.claim(w)
        assert claim.paper.id == "2611.00001"
        c.jobs.fail(w, claim.job.id, "CLI exited 1")
    st = statuses(c, D1)
    assert st == {"2611.00001": EntryStatus.FAILED, "2611.00002": EntryStatus.QUEUED}


def test_submit_validation_and_unknown_tags(env, worker):
    c, src, _ = env
    w, _ = worker
    seed_tags(c, "Agents")
    src.days[D1] = [paper("2611.00001", 50)]
    c.digest.run_day(D1, RunTrigger.MANUAL)
    job = c.jobs.job_for_token(c.jobs.claim(w).token)
    bad = good_submission(["Agents", "Totally New Tag"])
    bad.animation_html = '<html><script src="https://cdn.x/y.js"></script><canvas></canvas></html>'
    with pytest.raises(ValidationFailed) as ei:
        c.jobs.submit(job, bad)
    text = " ".join(ei.value.problems)
    assert "bên ngoài" in text and "Totally New Tag" in text

    c.tags.propose("Totally New Tag", "Chưa có tag cho hướng này", f"agent:job#{job.id}")
    c.jobs.submit(job, good_submission(["Agents", "totally new tags"]))  # alias-insensitive match
    assert c.read.paper("2611.00001")["tags"] == ["Agents", "Totally New Tag"]


def test_claim_needs_an_enabled_logged_in_runner(env):
    c, src, _ = env
    w, token = c.workers.create("no-cli")
    src.days[D1] = [paper("2611.00001", 50)]
    c.digest.run_day(D1, RunTrigger.MANUAL)
    assert c.jobs.claim(c.workers.authenticate(token)) is None  # nothing reported yet


def test_lease_expiry_requeues(env, worker):
    c, src, clock = env
    w, _ = worker
    src.days[D1] = [paper("2611.00001", 50)]
    c.digest.run_day(D1, RunTrigger.MANUAL)
    claim = c.jobs.claim(w)
    clock.advance(minutes=5)
    assert c.jobs.sweep() == 1
    with c.jobs._uow() as uow:
        jobs = uow.jobs.list(None, D1, 10)
    assert [j.status for j in jobs] == [JobStatus.QUEUED, JobStatus.FAILED] and jobs[0].attempt == 2
    assert claim.job.id == jobs[1].id


def test_scheduled_catches_up_missed_days_and_retries_hf_errors(env):
    c, src, _ = env
    c.settings.update({"catch_up_days": 3})
    src.fail.add(date(2026, 11, 27))
    runs = c.digest.scheduled()  # today (VN) is 29/11 → latest digest day 28/11
    assert [(r.digest_date.day, r.status) for r in runs] == [(26, RunStatus.DONE), (27, RunStatus.ERROR), (28, RunStatus.DONE)]
    src.fail.clear()
    again = c.digest.scheduled()
    assert [r.digest_date.day for r in again] == [27, 28]  # 26 covered; 27 retried; newest always refreshed


def test_tag_rename_and_merge(env):
    c, _, _ = env
    seed_tags(c, "LLMs", "Large Language Models")
    req = c.tags.request_rename("LLMs", "Language Models", "Tên đầy đủ, dễ hiểu hơn", "admin")
    c.tags.decide(req.id, "approve")
    assert [t.name for t in c.tags.search("llm", 5)] == ["Language Models"]  # old name kept as alias
    tag = c.tags.propose("Agentic LLM", "Thử nghiệm đề xuất trùng ý", "admin")
    pending = [r for r in c.tags.requests() if r.tag_id == tag.id][0]
    c.tags.decide(pending.id, "merge", target="Large Language Models")
    with c.jobs._uow() as uow:
        assert uow.tags.by_key("agenticllm").name == "Large Language Models"


def test_days_with_catalogued_papers_are_not_missing(env, worker):
    """Imported (legacy) days have accepted papers but no v2 run: neither 'missing' nor re-run by catch-up."""
    c, src, _ = env
    w, _ = worker
    set_n(c, 1)
    seed_tags(c, "Agents", "Benchmark")
    src.days[date(2026, 11, 26)] = [paper("2611.00001", 50)]
    c.digest.run_day(date(2026, 11, 26), RunTrigger.MANUAL)
    finish(c, w)
    with c.jobs._uow() as uow:  # simulate an import: drop the run, keep the accepted entry
        uow.session.execute(__import__("sqlalchemy").text("delete from runs"))
        uow.commit()
    assert date(2026, 11, 26) not in c.digest.missing(5)
    c.settings.update({"catch_up_days": 3})
    assert [r.digest_date.day for r in c.digest.scheduled()] == [27, 28]


def test_full_text_search_folds_accents_prefixes_and_filters(env, worker):
    c, src, _ = env
    w, _ = worker
    set_n(c, 2)
    seed_tags(c, "Agents", "Benchmark", "Diffusion")
    src.days[D1] = [paper("2611.00001", 50, "Mamba State Spaces for Humanoid Control"), paper("2611.00002", 40, "Video Diffusion at Scale")]
    c.digest.run_day(D1, RunTrigger.MANUAL)
    finish(c, w, ("Agents", "Benchmark"))
    sub = good_submission(["Diffusion", "Benchmark"])
    sub.main_problem = "Mô hình khuếch tán video tốn quá nhiều bộ nhớ khi sinh khung hình dài. " * 3
    claim = c.jobs.claim(w)
    c.jobs.submit(c.jobs.job_for_token(claim.token), sub)

    ids = lambda r: [p["id"] for p in r["items"]]  # noqa: E731
    assert ids(c.read.search("khuech tan")) == ["2611.00002"]  # accent-insensitive body hit
    assert ids(c.read.search("HUMAN")) == ["2611.00001"]  # prefix + case
    assert ids(c.read.search("mamba diffusion")) == []  # every word must match
    assert c.read.search("a & !b | (")["total"] == 2  # operators are stripped, not a syntax error
    r = c.read.search("", tags=["Benchmark"], sort="upvotes")
    assert ids(r) == ["2611.00001", "2611.00002"] and {"name": "Benchmark", "count": 2} in r["tags"]
    assert c.read.search("", start=D2)["total"] == 0

    # Tag rename is reflected in the index (tags carry weight A).
    req = c.tags.request_rename("Diffusion", "Generative Diffusion", "Tên rõ nghĩa hơn cho người đọc", "admin")
    c.tags.decide(req.id, "approve")
    assert ids(c.read.search("generative")) == ["2611.00002"]


def test_ensure_worker_is_idempotent_and_rotates(env):
    c, _, _ = env
    t1, t2 = "dpw_" + "a" * 40, "dpw_" + "b" * 40
    assert c.workers.ensure("server", t1)[1] == "created"
    assert c.workers.ensure("server", t1)[1] == "unchanged"
    assert c.workers.ensure("server", t2)[1] == "rotated"
    assert c.workers.authenticate(t2).name == "server"
    with pytest.raises(Exception):
        c.workers.authenticate(t1)
    with pytest.raises(ValidationFailed):
        c.workers.ensure("server", "short")


class RecordingPublisher:
    def __init__(self) -> None:
        self.reasons: list[str] = []

    def request(self, reason: str) -> None:
        self.reasons.append(reason)


def test_static_export_window_and_publish_trigger(env, worker, tmp_path):
    import json

    from app.infrastructure.static_export import export_site

    c, src, _ = env
    w, _ = worker
    pub = RecordingPublisher()
    c.digest._publisher = pub
    set_n(c, 1)
    seed_tags(c, "Agents", "Benchmark")
    old, new = date(2026, 10, 1), D2  # today (clock) is 29/11 → digest day 28/11
    src.days[old] = [paper("2610.00001", 50)]
    src.days[new] = [paper("2611.00002", 60)]
    c.digest.run_day(old, RunTrigger.MANUAL)
    finish(c, w)
    c.digest.run_day(new, RunTrigger.MANUAL)
    assert pub.reasons == ["digest 2026-10-01 done"]  # a day closes when its last slot is decided
    finish(c, w)
    assert pub.reasons[-1] == "digest 2026-11-28 done"

    meta = export_site(c, tmp_path / "site", window_days=30)
    assert (meta["start"], meta["end"], meta["papers"]) == ("2026-10-30", "2026-11-28", 1)
    index = json.loads((tmp_path / "site/index.json").read_text())
    assert [r["id"] for r in index] == ["2611.00002"] and index[0]["date"] == "2026-11-28"
    assert (tmp_path / "site/papers/2611.00002.json").exists()
    assert not (tmp_path / "site/papers/2610.00001.json").exists()  # outside the window, still in the DB
    assert (tmp_path / "site/animations/2611.00002.txt").read_text().startswith("<!doctype html>")
    assert "2611.00002" in json.loads((tmp_path / "site/search.json").read_text())
    with c.jobs._uow() as uow:
        assert uow.papers.get_content("2610.00001") is not None

    again = export_site(c, tmp_path / "site", window_days=30)
    assert again["version"] == meta["version"]  # unchanged data → same hash → no redeploy
    assert export_site(c, tmp_path / "wide", window_days=365)["papers"] == 2
