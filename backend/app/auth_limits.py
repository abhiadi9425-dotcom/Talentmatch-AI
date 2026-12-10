"""Fixed-window authentication budgets shared by all API workers."""

from datetime import datetime, timedelta
from math import ceil

from sqlalchemy import case, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection, Engine

from app.passwords import token_digest
from app.schema import auth_attempt_limits as limits

LOGIN_ACCOUNT_LIMIT = 5
LOGIN_ADDRESS_LIMIT = 30
RESET_ADDRESS_LIMIT = 10


def clear_login_attempts(connection: Connection, username: str) -> None:
    connection.execute(delete(limits).where(limits.c.bucket == token_digest(f"login-account:{username}")))


def _reserve(connection: Connection, key: str, limit: int, window: int, now: datetime) -> int:
    bucket = token_digest(key)
    expired = limits.c.expires_at <= now
    statement = insert(limits).values(bucket=bucket, attempts=1, expires_at=now + timedelta(seconds=window))
    allowed = connection.scalar(statement.on_conflict_do_update(
        index_elements=[limits.c.bucket],
        set_={
            "attempts": case((expired, 1), else_=limits.c.attempts + 1),
            "expires_at": case((expired, statement.excluded.expires_at), else_=limits.c.expires_at),
        },
        where=or_(expired, limits.c.attempts < limit),
    ).returning(limits.c.attempts))
    if allowed is not None:
        return 0
    expires_at = connection.execute(select(limits.c.expires_at).where(limits.c.bucket == bucket)).scalar_one()
    return max(1, ceil((expires_at - now).total_seconds()))


def reserve_login_attempt(engine: Engine, address: str, username: str) -> int:
    with engine.begin() as connection:
        now = connection.execute(select(func.clock_timestamp())).scalar_one()
        connection.execute(delete(limits).where(limits.c.expires_at <= now))
        retry_after = _reserve(connection, f"login-address:{address}", LOGIN_ADDRESS_LIMIT, 300, now)
        if retry_after:
            return retry_after
        return _reserve(connection, f"login-account:{username}", LOGIN_ACCOUNT_LIMIT, 900, now)


def reserve_reset_attempt(engine: Engine, address: str) -> int:
    with engine.begin() as connection:
        now = connection.execute(select(func.clock_timestamp())).scalar_one()
        connection.execute(delete(limits).where(limits.c.expires_at <= now))
        return _reserve(connection, f"reset-address:{address}", RESET_ADDRESS_LIMIT, 300, now)
