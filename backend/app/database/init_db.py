from sqlalchemy import inspect, text

from app.database.session import DB_PATH, Base, engine
from app.models import tables  # noqa: F401  (registers the models)


def init_db():
    Base.metadata.create_all(bind=engine)
    _add_missing_columns()


def _add_missing_columns():
    """Older databases: add the `owner` column (public server) where it is missing."""
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in ("topologies", "scenarios", "runs"):
            columns = {c["name"] for c in insp.get_columns(table)}
            if "owner" not in columns:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN owner VARCHAR(64)"))
                conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{table}_owner ON {table} (owner)"))


if __name__ == "__main__":
    init_db()
    print("Database:", DB_PATH)
    print("Tables:", sorted(inspect(engine).get_table_names()))
