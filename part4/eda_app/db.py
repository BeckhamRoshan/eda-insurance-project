"""Database connectivity: one SQLAlchemy engine + session factory for the whole solution.

Connection settings come from environment variables so the same code runs against
the local PostgreSQL 16 instance and Azure Database for PostgreSQL Flexible Server
(set PGHOST=<server>.postgres.database.azure.com, PGSSLMODE=require).
"""
import os
from contextlib import contextmanager

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker


def database_url() -> str:
    if os.environ.get("EDA_DATABASE_URL"):
        return os.environ["EDA_DATABASE_URL"]
    host = os.environ.get("PGHOST", "/tmp")
    user = os.environ.get("PGUSER", "postgres")
    db = os.environ.get("PGDATABASE", "eda")
    pwd = os.environ.get("PGPASSWORD", "")
    if host.startswith("/"):  # unix socket
        return f"postgresql+psycopg2://{user}:{pwd}@/{db}?host={host}"
    ssl = os.environ.get("PGSSLMODE", "prefer")
    return f"postgresql+psycopg2://{user}:{pwd}@{host}:5432/{db}?sslmode={ssl}"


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
