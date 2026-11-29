from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker


def make_session_factory(url: str) -> sessionmaker[Session]:
    engine = create_engine(url, pool_pre_ping=True, pool_size=10, max_overflow=10, future=True)
    return sessionmaker(engine, expire_on_commit=False)
