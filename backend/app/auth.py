import os
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr, StringConstraints
from sqlalchemy import delete, insert, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.passwords import verify_password
from app.schema import recruiter_sessions, recruiters

router = APIRouter(prefix="/api/auth", tags=["Recruiter authentication"])
SESSION_COOKIE = "talentmatch_session"
SESSION_SECONDS = 8 * 60 * 60
Username = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=3, max_length=64,
                                            pattern=r"^[a-z0-9][a-z0-9._-]*$")]


class Credentials(BaseModel):
    username: Username
    password: SecretStr = Field(min_length=1, max_length=128)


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


def _token_hash(token: str) -> str:
    return sha256(token.encode()).hexdigest()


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
                    recruiter_sessions.c.token_hash == _token_hash(token),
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
            connection.execute(delete(recruiter_sessions).where(recruiter_sessions.c.expires_at <= now))
            if previous:
                connection.execute(delete(recruiter_sessions).where(recruiter_sessions.c.token_hash == _token_hash(previous)))
            connection.execute(insert(recruiter_sessions).values(
                token_hash=_token_hash(token), recruiter_id=row["id"],
                expires_at=expires_at,
            ))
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


@router.post("/sign-out", status_code=204, dependencies=[Depends(require_write_header)])
def sign_out(request: Request, response: Response) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        try:
            with _engine(request).begin() as connection:
                connection.execute(delete(recruiter_sessions).where(recruiter_sessions.c.token_hash == _token_hash(token)))
        except SQLAlchemyError:
            raise HTTPException(status_code=503, detail="Could not sign out. Try again.") from None
    response.delete_cookie(
        SESSION_COOKIE, httponly=True, samesite="strict", path="/api",
        secure=os.getenv("TALENTMATCH_SECURE_COOKIE") == "1",
    )
