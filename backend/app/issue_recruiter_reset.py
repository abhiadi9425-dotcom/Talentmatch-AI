"""Issue a reset code for a recruiter whose identity the operator verified."""

import argparse
import sys

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.auth import Username
from app.db import create_database_engine
from app.recruiter_recovery import RESET_MINUTES, issue_reset_code


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username")
    args = parser.parse_args()
    if not sys.stdout.isatty():
        parser.error("Run this command in a private interactive terminal.")
    try:
        username = TypeAdapter(Username).validate_python(args.username.lower())
        engine = create_database_engine()
    except ValidationError:
        parser.error("Enter a valid recruiter username.")
    except ValueError:
        parser.error("Set DATABASE_URL to the development database first.")
    try:
        code = issue_reset_code(engine, username)
    except SQLAlchemyError:
        parser.error("Could not issue a reset code. Check the database connection and apply migrations.")
    finally:
        engine.dispose()
    if code is None:
        parser.error("Recruiter account does not exist.")
    print(f"Single-use reset code for {username} (expires in {RESET_MINUTES} minutes): {code}")


if __name__ == "__main__":
    main()
