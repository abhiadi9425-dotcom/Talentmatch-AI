import os

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, URL, make_url


def database_url() -> URL:
    value = os.getenv("DATABASE_URL")
    if not value:
        raise ValueError("Set DATABASE_URL to a PostgreSQL connection URL")
    url = make_url(value)
    if url.drivername not in {"postgresql", "postgresql+psycopg"}:
        raise ValueError("DATABASE_URL must use PostgreSQL with psycopg")
    return url.set(drivername="postgresql+psycopg")


def create_database_engine() -> Engine:
    return create_engine(
        database_url(),
        pool_pre_ping=True,
        pool_timeout=3,
        connect_args={"connect_timeout": 3},
    )
