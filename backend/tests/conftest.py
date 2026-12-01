from __future__ import annotations

import os
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import create_engine

from app.config import Config
from app.container import build
from app.domain.models import Paper, RunnerReport
from sqlalchemy import text

from app.infrastructure.db.search import DDL
from app.infrastructure.db.tables import Base

DB = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://dp:dp@127.0.0.1:55432/dp_test")


class FakeSource:
    def __init__(self) -> None:
        self.days: dict[date, list[Paper]] = {}
        self.fail: set[date] = set()

    def daily(self, day: date) -> list[Paper]:
        if day in self.fail:
            raise RuntimeError("HF down")
        return [Paper(**{**p.__dict__}) for p in self.days.get(day, [])]


class FakeClock:
    def __init__(self) -> None:
        self.t = datetime(2026, 11, 29, 3, 0, tzinfo=UTC)  # 10:00 in Vietnam

    def now(self) -> datetime:
        return self.t

    def today(self, tz: str) -> date:
        return (self.t + timedelta(hours=7)).date()

    def advance(self, **kw: float) -> None:
        self.t += timedelta(**kw)


def paper(pid: str, upvotes: int, title: str | None = None) -> Paper:
    return Paper(id=pid, title=title or f"Paper {pid} about methods", authors=["A", "B"], upvotes=upvotes)


@pytest.fixture(scope="session")
def engine():
    admin_url = DB.rsplit("/", 1)[0] + "/dp"
    eng = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    name = DB.rsplit("/", 1)[1]
    with eng.connect() as conn:
        conn.exec_driver_sql(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        conn.exec_driver_sql(f"CREATE DATABASE {name}")
    eng.dispose()
    e = create_engine(DB)
    yield e
    e.dispose()


@pytest.fixture()
def env(engine):
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:  # what migration 0002 installs (extension + dp_fold)
        for stmt in DDL:
            conn.execute(text(stmt))
    Base.metadata.create_all(engine)
    source, clock = FakeSource(), FakeClock()
    c = build(Config(database_url=DB, secret_key="test", admin_password="correct horse"), source, clock)
    c.auth.ensure_admin("correct horse")
    return c, source, clock


@pytest.fixture()
def worker(env):
    c, _, _ = env
    w, token = c.workers.create("test-worker")
    c.workers.heartbeat(w, {"kimi": RunnerReport(installed=True, version="2.5.3", auth_ok=True)})
    return c.workers.authenticate(token), token


GOOD_HTML = "<!doctype html><html><head><meta name=\"dp-aspect\" content=\"16:10\"><style>:root.dark{}</style></head><body><canvas></canvas><script>1</script></body></html>"


def good_submission(tags: list[str]):
    from app.domain.submission import Submission

    return Submission(
        main_problem="P" * 130,
        main_idea="I" * 170,
        animation_html=GOOD_HTML,
        animation_caption="C" * 70,
        main_results="R" * 90,
        conclusion="K" * 70,
        tags=tags,
    )
