from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import Select, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.auth import require_recruiter
from app.matching import TEXT_WITHOUT_NUL
from app.reviews import ReviewResult, find_review
from app.schema import candidates, jobs, matches

router = APIRouter(
    prefix="/api/dashboard", tags=["Recruiter dashboard"], dependencies=[Depends(require_recruiter)],
)

PageSize = Annotated[int, Query(ge=1, le=50)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]
RecordId = Annotated[int, Query(ge=1, le=2**63 - 1)]
Search = Annotated[str, Query(max_length=200, pattern=TEXT_WITHOUT_NUL)]


class Page[Item](BaseModel):
    items: list[Item]
    has_more: bool


class CandidateSummary(BaseModel):
    id: int
    full_name: str
    created_at: datetime


class JobSummary(BaseModel):
    id: int
    title: str
    description: str
    created_at: datetime


class ReviewSummary(BaseModel):
    review_id: UUID
    candidate_id: int
    candidate_name: str
    job_id: int
    job_title: str
    score: float
    created_at: datetime


def database(request: Request) -> Engine:
    engine = request.app.state.db_engine
    if engine is None:
        raise HTTPException(status_code=503, detail="Database unavailable.")
    return engine


def read_page(request: Request, query: Select, limit: int, offset: int) -> dict:
    try:
        with database(request).connect() as connection:
            rows = connection.execute(query.limit(limit + 1).offset(offset)).mappings().all()
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Could not load saved records.") from None
    return {"items": rows[:limit], "has_more": len(rows) > limit}


@router.get("/candidates", response_model=Page[CandidateSummary])
def list_candidates(request: Request, limit: PageSize = 10, offset: Offset = 0, q: Search = ""):
    query = select(candidates)
    if q.strip():
        query = query.where(candidates.c.full_name.icontains(q.strip(), autoescape=True))
    return read_page(request, query.order_by(candidates.c.id.desc()), limit, offset)


@router.get("/jobs", response_model=Page[JobSummary])
def list_jobs(request: Request, limit: PageSize = 10, offset: Offset = 0, q: Search = ""):
    query = select(jobs)
    if q.strip():
        query = query.where(jobs.c.title.icontains(q.strip(), autoescape=True))
    return read_page(request, query.order_by(jobs.c.id.desc()), limit, offset)


@router.get("/reviews", response_model=Page[ReviewSummary])
def list_reviews(
    request: Request,
    limit: PageSize = 10,
    offset: Offset = 0,
    candidate_id: RecordId | None = None,
    job_id: RecordId | None = None,
):
    query = select(
        matches.c.review_id,
        matches.c.candidate_id,
        candidates.c.full_name.label("candidate_name"),
        matches.c.job_id,
        jobs.c.title.label("job_title"),
        matches.c.score_explanation["score"].as_float().label("score"),
        matches.c.created_at,
    ).select_from(
        matches.join(candidates).join(jobs)
    ).where(matches.c.review_id.is_not(None))
    if candidate_id is not None:
        query = query.where(matches.c.candidate_id == candidate_id)
    if job_id is not None:
        query = query.where(matches.c.job_id == job_id)
    query = query.order_by(matches.c.created_at.desc(), matches.c.review_id.desc())
    return read_page(request, query, limit, offset)


@router.get("/reviews/{review_id}", response_model=ReviewResult)
def get_review(review_id: UUID, request: Request):
    try:
        with database(request).connect() as connection:
            review = find_review(connection, review_id)
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Could not load the saved review.") from None
    if review is None:
        raise HTTPException(status_code=404, detail="Review not found.")
    return ReviewResult.model_validate(dict(review))
