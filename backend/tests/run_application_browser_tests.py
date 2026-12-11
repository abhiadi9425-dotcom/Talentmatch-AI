"""Seed a disposable PostgreSQL schema and run the frontend browser suite."""

import os
import subprocess
from pathlib import Path
from secrets import token_urlsafe

from sqlalchemy import insert

from app.passwords import hash_password
from app.schema import recruiters
from postgres_test_support import DATABASE_ENV, isolated_database


def main():
    database_url = os.getenv(DATABASE_ENV)
    if not database_url:
        raise SystemExit(f"Set {DATABASE_ENV} to a PostgreSQL test database URL.")

    username = "synthetic-browser-recruiter"
    password = token_urlsafe(24)
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    with isolated_database(database_url) as (url, engine):
        with engine.begin() as connection:
            connection.execute(insert(recruiters).values(
                username=username, password_hash=hash_password(password),
            ))
        return subprocess.run(
            ["npm", "run", "test:e2e"],
            cwd=frontend,
            env={
                **os.environ,
                "TALENTMATCH_BROWSER_DATABASE_URL": url.render_as_string(hide_password=False),
                "TALENTMATCH_BROWSER_TEST_USERNAME": username,
                "TALENTMATCH_BROWSER_TEST_PASSWORD": password,
            },
            check=False,
        ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
