import os
import re
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr, StringConstraints
from sqlalchemy import delete, insert, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.auth_limits import clear_login_attempts, reserve_login_attempt, reserve_reset_attempt
from app.passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, token_digest, verify_password
from app.recruiter_recovery import reset_password
from app.schema import recruiter_sessions, recruiters

router = APIRouter(prefix="/api/auth", tags=["Recruiter authentication"])
SESSION_COOKIE = "talentmatch_session"
SESSION_SECONDS = 8 * 60 * 60
Username = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=3, max_length=64,
                                            pattern=r"^[a-z0-9][a-z0-9._-]*$")]


class Credentials(BaseModel):
    username: Username
    password: SecretStr = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class PasswordReset(BaseModel):
    code: SecretStr = Field(min_length=43, max_length=43)
    new_password: SecretStr = Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)


class Recruiter(BaseModel):
    id: int
    username: str
    expires_at: datetime


def require_write_header(x_talentmatch_request: Annotated[str | None, Header()] = None) -> None:
    # Cross-site forms cannot add this header, and the API does not allow cross-origin requests.
    if x_talentmatch_request != "1":
        raise HTTPException(status_code=403, detail="This request must come from the TalentMatch app.")


def _engine(request: Request) -> Engine:
    engine = request.app.state.db_engine
    if engine is None:
        raise HTTPException(status_code=503, detail="Recruiter sign-in is unavailable.")
    return engine


def _client_address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _reject_if_throttled(retry_after: int) -> None:
    if retry_after:
        raise HTTPException(
            status_code=429, detail="Too many attempts. Wait before trying again.",
            headers={"Retry-After": str(retry_after)},
        )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE, httponly=True, samesite="strict", path="/api",
        secure=os.getenv("TALENTMATCH_SECURE_COOKIE") == "1",
    )


def require_recruiter(request: Request) -> Recruiter:
    token = request.cookies.get(SESSION_COOKIE, "")
    if len(token) != 43 or not token.isascii():
        raise HTTPException(status_code=401, detail="Recruiter sign-in required.")
    try:
        with _engine(request).connect() as connection:
            row = connection.execute(
                select(recruiters.c.id, recruiters.c.username, recruiter_sessions.c.expires_at)
                .join(recruiter_sessions)
                .where(
                    recruiter_sessions.c.token_hash == token_digest(token),
                    recruiter_sessions.c.expires_at > datetime.now(timezone.utc),
                )
            ).mappings().one_or_none()
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Recruiter sign-in is unavailable.") from None
    if row is None:
        raise HTTPException(status_code=401, detail="Recruiter sign-in required.")
    return Recruiter(id=row["id"], username=row["username"], expires_at=row["expires_at"].astimezone(timezone.utc))


SignedInRecruiter = Annotated[Recruiter, Depends(require_recruiter)]


@router.post("/sign-in", dependencies=[Depends(require_write_header)])
def sign_in(credentials: Credentials, request: Request, response: Response) -> Recruiter:
    engine = _engine(request)
    try:
        _reject_if_throttled(reserve_login_attempt(engine, _client_address(request), credentials.username))
        with engine.connect() as connection:
            row = connection.execute(
                select(recruiters).where(recruiters.c.username == credentials.username)
            ).mappings().one_or_none()
        if not verify_password(credentials.password.get_secret_value(), row["password_hash"] if row else None):
            raise HTTPException(status_code=401, detail="Invalid username or password.")
        token = token_urlsafe(32)
        previous = request.cookies.get(SESSION_COOKIE)
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(seconds=SESSION_SECONDS)
        with engine.begin() as connection:
            current_hash = connection.scalar(
                select(recruiters.c.password_hash).where(recruiters.c.id == row["id"]).with_for_update()
            )
            if current_hash != row["password_hash"]:
                raise HTTPException(status_code=401, detail="Invalid username or password.")
            connection.execute(delete(recruiter_sessions).where(
                recruiter_sessions.c.recruiter_id == row["id"], recruiter_sessions.c.expires_at <= now,
            ))
            if previous:
                connection.execute(delete(recruiter_sessions).where(
                    recruiter_sessions.c.token_hash == token_digest(previous),
                    recruiter_sessions.c.recruiter_id == row["id"],
                ))
            connection.execute(insert(recruiter_sessions).values(
                token_hash=token_digest(token), recruiter_id=row["id"],
                expires_at=expires_at,
            ))
            clear_login_attempts(connection, row["username"])
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Recruiter sign-in is unavailable.") from None
    response.set_cookie(
        SESSION_COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="strict",
        secure=os.getenv("TALENTMATCH_SECURE_COOKIE") == "1", path="/api",
    )
    return Recruiter(id=row["id"], username=row["username"], expires_at=expires_at)


@router.get("/session")
def session(recruiter: SignedInRecruiter) -> Recruiter:
    return recruiter


@router.post("/reset-password", status_code=204, dependencies=[Depends(require_write_header)])
def recover_password(reset: PasswordReset, request: Request, response: Response) -> None:
    engine = _engine(request)
    try:
        _reject_if_throttled(reserve_reset_attempt(engine, _client_address(request)))
        code = reset.code.get_secret_value()
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", code) or not reset_password(engine, code, reset.new_password.get_secret_value()):
            raise HTTPException(status_code=400, detail="This reset code is invalid or expired.")
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Password reset is unavailable. Try again.") from None
    _clear_session_cookie(response)


@router.post("/sign-out", status_code=204, dependencies=[Depends(require_write_header)])
def sign_out(request: Request, response: Response) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        try:
            with _engine(request).begin() as connection:
                connection.execute(delete(recruiter_sessions).where(recruiter_sessions.c.token_hash == token_digest(token)))
        except SQLAlchemyError:
            raise HTTPException(status_code=503, detail="Could not sign out. Try again.") from None
    _clear_session_cookie(response)
