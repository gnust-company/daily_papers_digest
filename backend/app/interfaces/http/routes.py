"""HTTP routes. Thin: parse input, call one use case, shape the output."""

from __future__ import annotations

import threading
from dataclasses import asdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from ...container import Container
from ...domain import rules
from ...domain.models import Job, JobStatus, TagRequestStatus, Worker
from .deps import LoginLimiter, admin, admin_write, container, current_job, current_worker
from .schemas import (
    BackfillIn,
    EventsIn,
    FailIn,
    HeartbeatIn,
    LoginIn,
    RejectIn,
    SubmissionIn,
    TagDecisionIn,
    TagProposeIn,
    TagRenameIn,
    WorkerConfigIn,
    WorkerCreateIn,
    worker_out,
)

# ================================================================= public

public = APIRouter(prefix="/api", tags=["public"])


@public.get("/health")
def health() -> dict:
    return {"ok": True}


@public.get("/papers/index")
def paper_index(response: Response, c: Container = Depends(container)) -> list[dict]:
    response.headers["Cache-Control"] = "public, max-age=60"
    return c.read.catalogue()


@public.get("/papers/{paper_id}")
def paper_detail(paper_id: str, c: Container = Depends(container)) -> dict:
    data = c.read.paper(paper_id)
    if data is None:
        raise HTTPException(404, "Không có bài này")
    return data


@public.get("/papers/{paper_id}/animation")
def paper_animation(paper_id: str, c: Container = Depends(container)) -> Response:
    html = c.read.animation(paper_id)
    if html is None:
        raise HTTPException(404, "Bài chưa có animation")
    # Served as text: the page renders it via <iframe srcdoc sandbox>. If someone opens this URL
    # directly, the browser shows source instead of running agent-written JS on our origin.
    return Response(
        html,
        media_type="text/plain; charset=utf-8",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
            "Cache-Control": "public, max-age=86400",
        },
    )


@public.get("/papers/{paper_id}/thumbnail")
def paper_thumbnail(paper_id: str, c: Container = Depends(container)) -> Response:
    png = c.read.thumbnail(paper_id)
    if png is None:
        raise HTTPException(404, "Không có thumbnail")
    return Response(png, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@public.get("/search")
def search(
    q: str = "",
    tag: list[str] = Query(default=[]),
    start: date | None = None,
    end: date | None = None,
    sort: str = "relevance",
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10_000),
    c: Container = Depends(container),
) -> dict:
    """Full-text search (Postgres): every word must match, accents and case ignored, prefixes allowed."""
    return c.read.search(q[:200], tags=tag, start=start, end=end, sort=sort, limit=limit, offset=offset)


@public.get("/tags")
def tags(c: Container = Depends(container)) -> list[dict]:
    return [t for t in c.read.tags() if t["count"] > 0 or t["status"] == "approved"]


# ================================================================= worker

worker = APIRouter(prefix="/api/worker", tags=["worker"])


@worker.post("/heartbeat")
def worker_heartbeat(body: HeartbeatIn, w: Worker = Depends(current_worker), c: Container = Depends(container)) -> dict:
    cfg = c.workers.heartbeat(w, {k: v.to_domain() for k, v in body.runners.items()})
    return {"id": w.id, "name": w.name, "config": asdict(cfg)}


@worker.post("/claim")
def worker_claim(response: Response, w: Worker = Depends(current_worker), c: Container = Depends(container)) -> dict | None:
    claim = c.jobs.claim(w)
    if claim is None:
        response.status_code = 204
        return None
    p = claim.paper
    return {
        "job_id": claim.job.id,
        "attempt": claim.job.attempt,
        "digest_date": claim.job.digest_date.isoformat(),
        "token": claim.token,
        "runner": claim.runner,
        "model": claim.model,
        "extra_args": claim.extra_args,
        "timeout_min": claim.timeout_min,
        "prompt": claim.prompt,
        "instructions": claim.instructions,
        "paper": {
            "id": p.id,
            "title": p.title,
            "authors": p.authors,
            "abstract": p.abstract,
            "published_at": p.published_at.isoformat() if p.published_at else None,
            "upvotes": p.upvotes,
            "links": p.links,
        },
    }


@worker.post("/jobs/{job_id}/heartbeat")
def worker_job_heartbeat(job_id: int, w: Worker = Depends(current_worker), c: Container = Depends(container)) -> dict:
    return {"status": c.jobs.heartbeat(w, job_id).value}


@worker.post("/jobs/{job_id}/events")
def worker_job_events(job_id: int, body: EventsIn, w: Worker = Depends(current_worker), c: Container = Depends(container)) -> dict:
    c.jobs.log(w, job_id, [(line.kind, line.text) for line in body.lines])
    return {"ok": True}


@worker.post("/jobs/{job_id}/fail")
def worker_job_fail(job_id: int, body: FailIn, w: Worker = Depends(current_worker), c: Container = Depends(container)) -> dict:
    c.jobs.fail(w, job_id, body.error)
    return {"ok": True}


# ===================================================== job token (dp CLI)

job = APIRouter(prefix="/api/job", tags=["dp"])


@job.get("/tags/search")
def job_tag_search(q: str = "", j: Job = Depends(current_job), c: Container = Depends(container)) -> list[dict]:
    return [asdict(t) for t in c.tags.search(q, 20)]


@job.post("/tags/propose")
def job_tag_propose(body: TagProposeIn, j: Job = Depends(current_job), c: Container = Depends(container)) -> dict:
    tag = c.tags.propose(body.name, body.reason, f"agent:job#{j.id}", j.paper_id)
    return {"name": tag.name, "status": tag.status.value}


@job.post("/tags/rename")
def job_tag_rename(body: TagRenameIn, j: Job = Depends(current_job), c: Container = Depends(container)) -> dict:
    req = c.tags.request_rename(body.current, body.new_name, body.reason, f"agent:job#{j.id}")
    return {"request_id": req.id}


@job.post("/check")
def job_check(body: SubmissionIn, j: Job = Depends(current_job), c: Container = Depends(container)) -> dict:
    problems = c.jobs.validate(j, body.to_domain())
    return {"ok": not problems, "problems": problems}


@job.post("/submit")
def job_submit(body: SubmissionIn, j: Job = Depends(current_job), c: Container = Depends(container)) -> dict:
    c.jobs.submit(j, body.to_domain())
    c.read.invalidate()
    return {"ok": True, "paper_id": j.paper_id}


@job.post("/reject")
def job_reject(body: RejectIn, j: Job = Depends(current_job), c: Container = Depends(container)) -> dict:
    c.jobs.reject(j, body.reason)
    return {"ok": True}


# ================================================================== admin

admin_api = APIRouter(prefix="/api/admin", tags=["admin"])
_limiter = LoginLimiter()


@admin_api.post("/login")
def admin_login(body: LoginIn, request: Request, c: Container = Depends(container)) -> dict:
    _limiter.check(request.client.host if request.client else "?")
    token = c.auth.login("admin", body.password)
    if token is None:
        raise HTTPException(401, "Sai mật khẩu")
    return {"token": token, "expires_in": c.auth.TOKEN_TTL}


@admin_api.post("/logout")
def admin_logout() -> dict:
    return {"ok": True}  # stateless: the client drops its token; change the password to revoke all


@admin_api.get("/me", dependencies=[Depends(admin)])
def admin_me() -> dict:
    return {"user": "admin"}


@admin_api.get("/overview", dependencies=[Depends(admin)])
def admin_overview(request: Request, day: date | None = None, c: Container = Depends(container)) -> dict:
    runs = c.read.runs(60)
    target = day or (date.fromisoformat(runs[0]["date"]) if runs else None)
    sched = getattr(request.app.state, "scheduler", None)
    return {
        "runs": runs,
        "board": c.read.day_board(target) if target else None,
        "missing": [d.isoformat() for d in c.digest.missing(c.settings.get().catch_up_days or 7)],
        "missing_30": [d.isoformat() for d in c.digest.missing(30)],
        "next_run": sched.next_run() if sched else None,
        "workers": [worker_out(w) for w in c.workers.list()],
    }


@admin_api.post("/runs", dependencies=[Depends(admin_write)])
def admin_backfill(body: BackfillIn, c: Container = Depends(container)) -> dict:
    """Re-run chosen days (after downtime). Runs in a background thread; poll /overview."""
    if body.dates:
        days = sorted(set(body.dates))
    elif body.start:
        try:
            days = rules.expand_dates(body.start, body.end or body.start)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    else:
        raise HTTPException(422, "Chọn ngày cần chạy lại")
    if len(days) > 62:
        raise HTTPException(422, "Tối đa 62 ngày mỗi lần")
    threading.Thread(target=c.digest.backfill, args=(days,), daemon=True).start()
    return {"queued": [d.isoformat() for d in days]}


@admin_api.get("/jobs", dependencies=[Depends(admin)])
def admin_jobs(status: JobStatus | None = None, day: date | None = None, c: Container = Depends(container)) -> list[dict]:
    return c.read.jobs(status.value if status else None, day)


@admin_api.get("/jobs/{job_id}/events", dependencies=[Depends(admin)])
def admin_job_events(job_id: int, after: int = 0, c: Container = Depends(container)) -> list[dict]:
    return [asdict(e) for e in c.jobs.events(job_id, after)]


@admin_api.post("/jobs/{job_id}/retry", dependencies=[Depends(admin_write)])
def admin_job_retry(job_id: int, c: Container = Depends(container)) -> dict:
    return {"job_id": c.jobs.retry(job_id).id}


@admin_api.post("/jobs/{job_id}/cancel", dependencies=[Depends(admin_write)])
def admin_job_cancel(job_id: int, c: Container = Depends(container)) -> dict:
    c.jobs.cancel(job_id)
    return {"ok": True}


@admin_api.get("/workers", dependencies=[Depends(admin)])
def admin_workers(c: Container = Depends(container)) -> list[dict]:
    return [worker_out(w) for w in c.workers.list()]


@admin_api.post("/workers", dependencies=[Depends(admin_write)])
def admin_worker_create(body: WorkerCreateIn, c: Container = Depends(container)) -> dict:
    w, token = c.workers.create(body.name)
    return {"worker": worker_out(w), "token": token}


@admin_api.put("/workers/{worker_id}/config", dependencies=[Depends(admin_write)])
def admin_worker_config(worker_id: int, body: WorkerConfigIn, c: Container = Depends(container)) -> dict:
    return worker_out(c.workers.update_config(worker_id, body.to_domain()))


@admin_api.post("/workers/{worker_id}/revoke", dependencies=[Depends(admin_write)])
def admin_worker_revoke(worker_id: int, c: Container = Depends(container)) -> dict:
    c.workers.revoke(worker_id)
    return {"ok": True}


@admin_api.get("/tag-requests", dependencies=[Depends(admin)])
def admin_tag_requests(status: TagRequestStatus | None = TagRequestStatus.OPEN, c: Container = Depends(container)) -> list[dict]:
    names = {t.id: t.name for t in c.tags.all()}
    return [{**asdict(r), "tag_name": names.get(r.tag_id)} for r in c.tags.requests(status)]


@admin_api.post("/tag-requests/{req_id}/decide", dependencies=[Depends(admin_write)])
def admin_tag_decide(req_id: int, body: TagDecisionIn, c: Container = Depends(container)) -> dict:
    out = asdict(c.tags.decide(req_id, body.action, body.reason, body.target))
    c.read.invalidate()
    return out


@admin_api.post("/tags/rename", dependencies=[Depends(admin_write)])
def admin_tag_rename(body: TagRenameIn, c: Container = Depends(container)) -> dict:
    return {"request_id": c.tags.request_rename(body.current, body.new_name, body.reason, "admin").id}


@admin_api.get("/tags", dependencies=[Depends(admin)])
def admin_tags(c: Container = Depends(container)) -> list[dict]:
    return c.read.tags()


@admin_api.get("/settings", dependencies=[Depends(admin)])
def admin_settings_get(c: Container = Depends(container)) -> dict:
    return asdict(c.settings.get())


@admin_api.put("/settings", dependencies=[Depends(admin_write)])
def admin_settings_put(body: dict, request: Request, c: Container = Depends(container)) -> dict:
    s = c.settings.update(body)
    sched = getattr(request.app.state, "scheduler", None)
    if sched:
        sched.apply(s)
    return asdict(s)
