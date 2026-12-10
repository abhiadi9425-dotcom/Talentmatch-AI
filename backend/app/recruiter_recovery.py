"""Issue and consume recruiter recovery codes."""

from datetime import timedelta
from secrets import token_urlsafe

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine

from app.auth_limits import clear_login_attempts
from app.passwords import hash_password, token_digest
from app.schema import recruiter_password_resets as resets
from app.schema import recruiter_sessions, recruiters

RESET_MINUTES = 15


def issue_reset_code(engine: Engine, username: str) -> str | None:
    code = token_urlsafe(32)
    with engine.begin() as connection:
        recruiter_id = connection.scalar(
            select(recruiters.c.id).where(recruiters.c.username == username).with_for_update()
        )
        if recruiter_id is None:
            return None
        statement = insert(resets).values(
            recruiter_id=recruiter_id, token_hash=token_digest(code),
            expires_at=func.clock_timestamp() + timedelta(minutes=RESET_MINUTES),
        )
        connection.execute(statement.on_conflict_do_update(
            index_elements=[resets.c.recruiter_id],
            set_={"token_hash": statement.excluded.token_hash, "expires_at": statement.excluded.expires_at},
        ))
    return code


def reset_password(engine: Engine, code: str, password: str) -> bool:
    digest = token_digest(code)
    with engine.begin() as connection:
        recruiter_id = connection.scalar(select(resets.c.recruiter_id).where(
            resets.c.token_hash == digest, resets.c.expires_at > func.clock_timestamp(),
        ))
        if recruiter_id is None:
            return False
        # Serialize issuance, reset, and session creation for the same recruiter.
        username = connection.scalar(
            select(recruiters.c.username).where(recruiters.c.id == recruiter_id).with_for_update()
        )
        if username is None:
            return False
        used = connection.scalar(delete(resets).where(
            resets.c.recruiter_id == recruiter_id,
            resets.c.token_hash == digest,
            resets.c.expires_at > func.clock_timestamp(),
        ).returning(resets.c.recruiter_id))
        if used is None:
            return False
        connection.execute(update(recruiters).where(recruiters.c.id == recruiter_id).values(
            password_hash=hash_password(password),
        ))
        connection.execute(delete(recruiter_sessions).where(recruiter_sessions.c.recruiter_id == recruiter_id))
        clear_login_attempts(connection, username)
    return True
