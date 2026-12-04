from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import settings

_is_sqlite = "sqlite" in settings.DATABASE_URL

engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 30} if _is_sqlite else {},
    echo=False
)

if _is_sqlite:
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, connection_record):
        """
        WAL lets the 60 s prediction cycle write while API reads run, and a 30 s
        busy_timeout waits for the write lock instead of raising 'database is locked'.
        """
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.execute("PRAGMA synchronous=NORMAL")
        finally:
            cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def _migrate_sqlite_schema():
    """Ensure newly added columns exist in sqlite tables."""
    from sqlalchemy import text
    with engine.connect() as conn:
        try:
            result = conn.execute(text("PRAGMA table_info(zones)"))
            existing_cols = {row[1] for row in result.fetchall()}
            cols_to_add = [
                ("zone_code", "VARCHAR(50)"),
                ("state_code", "VARCHAR(10) DEFAULT 'MH'"),
                ("city", "VARCHAR(50) DEFAULT 'Mumbai'"),
                ("police_zone", "VARCHAR(50) DEFAULT 'TO_VERIFY'"),
                ("division", "VARCHAR(50) DEFAULT 'TO_VERIFY'"),
                ("police_station", "VARCHAR(100) DEFAULT 'TO_VERIFY'"),
                ("locality", "VARCHAR(100)"),
                ("landmark", "VARCHAR(150)"),
                ("zone_type", "VARCHAR(50) DEFAULT 'railway_station'"),
                ("display_name", "VARCHAR(255)"),
                ("lat", "FLOAT"),
                ("lon", "FLOAT"),
                ("active", "BOOLEAN DEFAULT 1"),
                ("danger_override_active", "BOOLEAN DEFAULT 0"),
                ("danger_override_started_at", "DATETIME"),
            ]
            for col_name, col_def in cols_to_add:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE zones ADD COLUMN {col_name} {col_def}"))
            conn.commit()
        except Exception:
            pass

def init_db():
    from app.db import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _migrate_sqlite_schema()
    from app.db.seed import seed_database
    seed_database()
