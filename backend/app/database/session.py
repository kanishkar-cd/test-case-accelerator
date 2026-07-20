from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

try:
    engine = create_engine(str(settings.database_url), pool_pre_ping=True)
except Exception:  # noqa: BLE001
    # Fallback to an in‑memory SQLite DB for environments without a PostgreSQL driver
    engine = create_engine("sqlite:///:memory:", pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db_session() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session
