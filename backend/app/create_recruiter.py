"""Create a local recruiter account using an interactive password prompt."""

import argparse
import sys
from getpass import getpass

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.auth import Username
from app.db import create_database_engine
from app.passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, hash_password
from app.schema import recruiters


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username")
    args = parser.parse_args()
    try:
        username = TypeAdapter(Username).validate_python(args.username.lower())
    except ValidationError:
        parser.error("Use 3–64 letters, digits, dots, underscores, or hyphens, starting with a letter or digit.")
    if not sys.stdin.isatty():
        parser.error("Run this command from an interactive terminal.")
    password = getpass("Recruiter password (12–128 characters): ")
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        parser.error("Use a password between 12 and 128 characters.")
    if password != getpass("Confirm password: "):
        parser.error("The passwords did not match.")

    try:
        engine = create_database_engine()
    except ValueError:
        parser.error("Set DATABASE_URL to the development database first.")
    try:
        with engine.begin() as connection:
            connection.execute(insert(recruiters).values(username=username, password_hash=hash_password(password)))
    except IntegrityError:
        parser.error("That recruiter username already exists.")
    except SQLAlchemyError:
        parser.error("Could not create the recruiter. Check the database connection and apply migrations.")
    finally:
        engine.dispose()
    print(f"Created recruiter {username}.")


if __name__ == "__main__":
    main()
