from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args, future=True)


if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def ensure_schema_migrations():
    """Safely add SupplyOS 2.0 / 3.0 columns and repair oversized budgets on existing SQLite DBs."""
    if not settings.database_url.startswith("sqlite"):
        return
    with engine.begin() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(products)")).fetchall()}
        if cols:
            if "selling_price" not in cols:
                conn.execute(text("ALTER TABLE products ADD COLUMN selling_price FLOAT NOT NULL DEFAULT 40.0"))
            if "min_order_qty" not in cols:
                conn.execute(text("ALTER TABLE products ADD COLUMN min_order_qty INTEGER NOT NULL DEFAULT 10"))
            if "is_archived" not in cols:
                conn.execute(text("ALTER TABLE products ADD COLUMN is_archived BOOLEAN NOT NULL DEFAULT 0"))
        # Clean up any legacy corrupted budgets exceeding max_budget_amount
        bcols = {row[1] for row in conn.execute(text("PRAGMA table_info(budget_periods)")).fetchall()}
        if bcols:
            conn.execute(
                text("UPDATE budget_periods SET total_budget = 250000.0 WHERE total_budget > :cap OR total_budget <= 0"),
                {"cap": settings.max_budget_amount},
            )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
