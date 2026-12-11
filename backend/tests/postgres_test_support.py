"""Disposable PostgreSQL schemas for integration tests."""

from contextlib import contextmanager
from secrets import token_hex

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from app.schema import metadata

DATABASE_ENV = "TALENTMATCH_AUTH_TEST_DATABASE_URL"


@contextmanager
def isolated_database(database_url):
    url = make_url(database_url).set(drivername="postgresql+psycopg")
    admin = create_engine(url)
    schema = f"talentmatch_test_{token_hex(8)}"
    try:
        with admin.begin() as connection:
            connection.execute(CreateSchema(schema))

        try:
            scoped_url = url.update_query_dict({"options": f"-c search_path={schema}"})
            engine = create_engine(scoped_url)
            try:
                with engine.connect() as connection:
                    if connection.scalar(text("SELECT current_schema()")) != schema:
                        raise RuntimeError("Integration tests require an isolated PostgreSQL schema.")
                metadata.create_all(engine)
                yield scoped_url, engine
            finally:
                engine.dispose()
        finally:
            with admin.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
    finally:
        admin.dispose()
