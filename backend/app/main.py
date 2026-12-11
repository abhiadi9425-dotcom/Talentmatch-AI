import os
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.applications import router as application_router
from app.auth import router as auth_router
from app.db import create_database_engine
from app.dashboard import router as dashboard_router
from app.matching import EmbeddingUnavailable, MatchInput, MatchResult, score_match
from app.resume_pdf import router as resume_router
from app.reviews import router as review_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = create_database_engine() if os.getenv("DATABASE_URL") else None
    app.state.db_engine = engine
    try:
        yield
    finally:
        if engine is not None:
            engine.dispose()


app = FastAPI(title="TalentMatch AI", lifespan=lifespan)
app.include_router(resume_router)
app.include_router(review_router)
app.include_router(dashboard_router)
app.include_router(auth_router)
app.include_router(application_router)


@app.exception_handler(EmbeddingUnavailable)
async def embedding_unavailable(_request: Request, _error: EmbeddingUnavailable):
    return JSONResponse(
        {"detail": "Embedding matching is unavailable. Set up the local model or select contextual matching."},
        status_code=503,
    )


@app.middleware("http")
async def prevent_private_response_caching(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/api/auth/", "/api/dashboard/", "/api/reviews")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def redact_invalid_credentials(request: Request, error: RequestValidationError):
    if request.url.path == "/api/auth/sign-in":
        return JSONResponse({"detail": "Invalid username or password format."}, status_code=422)
    if request.url.path == "/api/auth/reset-password":
        return JSONResponse({"detail": "Enter a valid reset code and a password between 12 and 128 characters."}, status_code=422)
    return await request_validation_exception_handler(request, error)


@app.post("/api/matches/preview", response_model=MatchResult)
def preview_match(documents: MatchInput) -> MatchResult:
    return score_match(documents)


@app.get("/health")
def health() -> dict[str, Literal["ok"]]:
    return {"status": "ok"}


@app.get("/ready", responses={503: {"description": "Database unavailable"}})
def ready(request: Request) -> dict[str, Literal["ok"]]:
    engine = request.app.state.db_engine
    if engine is None:
        raise HTTPException(status_code=503, detail="Database unavailable")

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return {"status": "ok"}
