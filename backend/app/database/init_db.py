from sqlalchemy import inspect

from app.database.session import DB_PATH, Base, engine
from app.models import tables  # noqa: F401  (registers the models)


def init_db():
    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    init_db()
    print("Database:", DB_PATH)
    print("Tables:", sorted(inspect(engine).get_table_names()))
