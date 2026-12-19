"""Database connectivity: one SQLAlchemy engine + session factory for the whole solution.

Connection settings come from environment variables so the same code runs against
the local PostgreSQL 16 instance and Azure Database for PostgreSQL Flexible Server
(set PGHOST=<server>.postgres.database.azure.com, PGSSLMODE=require).
"""
import os
from contextlib import contextmanager

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool


HOSTED = bool(os.environ.get("VERCEL"))      # running as a serverless function on Vercel


def database_url() -> str:
    for var in ("EDA_DATABASE_URL", "DATABASE_URL", "POSTGRES_URL"):   # the last two are set by the Vercel/Neon integration
        url = os.environ.get(var)
        if url:
            if url.startswith("postgres://"):
                url = "postgresql://" + url[len("postgres://"):]
            return url.replace("postgresql://", "postgresql+psycopg2://", 1)
    host = os.environ.get("PGHOST", "/tmp")
    user = os.environ.get("PGUSER", "postgres")
    db = os.environ.get("PGDATABASE", "eda")
    pwd = os.environ.get("PGPASSWORD", "")
    if host.startswith("/"):  # unix socket
        return f"postgresql+psycopg2://{user}:{pwd}@/{db}?host={host}"
    ssl = os.environ.get("PGSSLMODE", "prefer")
    return f"postgresql+psycopg2://{user}:{pwd}@{host}:5432/{db}?sslmode={ssl}"


if HOSTED:
    # serverless: each invocation may run in a fresh container, so no pool is kept
    engine = create_engine(database_url(), poolclass=NullPool, future=True)
else:
    engine = create_engine(
        database_url(),
        pool_size=5, max_overflow=5, pool_pre_ping=True,   # connection pooling for the web tier
        future=True,
    )
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)


# ---- statement counter: used to prove the ORM loading optimisations (report 5.4) ----
class StatementCounter:
    def __init__(self):
        self.count = 0
        self.statements = []

    def __enter__(self):
        event.listen(engine, "before_cursor_execute", self._hook)
        return self

    def __exit__(self, *exc):
        event.remove(engine, "before_cursor_execute", self._hook)

    def _hook(self, conn, cursor, statement, parameters, context, executemany):
        self.count += 1
        self.statements.append(statement)


@contextmanager
def session_scope():
    """Unit of work = one database transaction (atomic commit / rollback)."""
    s = SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()
