from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine

from app.config import load
from app.infrastructure.db.tables import Base

target_metadata = Base.metadata


def run() -> None:
    url = load().database_url
    if context.is_offline_mode():
        context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    engine = create_engine(url)
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


run()
