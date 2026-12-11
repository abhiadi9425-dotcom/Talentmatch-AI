from datetime import datetime
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import insert, select
from sqlalchemy.engine import Connection, RowMapping
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.auth import SignedInRecruiter, require_write_header
from app.matching import SCORING_VERSIONS, TEXT_WITHOUT_NUL, MatchInput, MatchResult, score_match
from app.schema import candidates, jobs, matches

router = APIRouter(prefix="/api/reviews", tags=["Recruiter review"])

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=TEXT_WITHOUT_NUL)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2_000, pattern=TEXT_WITHOUT_NUL)]
SavedId = Annotated[int, Field(strict=True, ge=1, le=2**63 - 1)]


class ReviewInput(MatchInput):
    review_id: UUID
    candidate_name: Label | None = None
    job_title: Label | None = None
    review_note: Note = ""
    confirmed: Literal[True]
    preview: MatchResult
    candidate_id: SavedId | None = None
    job_id: SavedId | None = None

    @model_validator(mode="after")
    def require_record_selections(self):
        if (self.candidate_id is None) == (self.candidate_name is None):
            raise ValueError("Choose a saved candidate or provide a new candidate name.")
        if (self.job_id is None) == (self.job_title is None):
            raise ValueError("Choose a saved job or provide a new job title.")
        return self


class ReviewResult(BaseModel):
    review_id: UUID
    candidate_id: int
    candidate_name: str
    job_id: int
    job_title: str
    review_note: str | None
    explanation: MatchResult
    scoring_version: str
    created_at: datetime


def find_review(connection: Connection, review_id: UUID) -> RowMapping | None:
    query = select(
        matches.c.review_id,
        matches.c.candidate_id,
        candidates.c.full_name.label("candidate_name"),
        matches.c.job_id,
        jobs.c.title.label("job_title"),
        matches.c.review_note,
        matches.c.score_explanation.label("explanation"),
        matches.c.scoring_version,
        matches.c.created_at,
        matches.c.review_fingerprint,
        matches.c.recruiter_id,
    ).select_from(
        matches.join(candidates, matches.c.candidate_id == candidates.c.id)
        .join(jobs, matches.c.job_id == jobs.c.id)
    ).where(matches.c.review_id == review_id)
    return connection.execute(query).mappings().one_or_none()


def restore_review(row: RowMapping, fingerprint: str, recruiter_id: int) -> ReviewResult:
    if row["recruiter_id"] != recruiter_id or row["review_fingerprint"] != fingerprint:
        raise HTTPException(status_code=409, detail="This review ID is already used for different input.")
    return ReviewResult.model_validate(dict(row))


def resolve_candidate(connection: Connection, review: ReviewInput) -> int:
    if review.candidate_id is None:
        return connection.execute(
            insert(candidates).values(full_name=review.candidate_name).returning(candidates.c.id)
        ).scalar_one()
    candidate_id = connection.scalar(
        select(candidates.c.id).where(candidates.c.id == review.candidate_id)
        .with_for_update(read=True, key_share=True)
    )
    if candidate_id is None:
        raise HTTPException(status_code=404, detail="The selected candidate no longer exists.")
    return candidate_id


def resolve_job(connection: Connection, review: ReviewInput) -> int:
    if review.job_id is None:
        return connection.execute(
            insert(jobs).values(title=review.job_title, description=review.job_description).returning(jobs.c.id)
        ).scalar_one()
    description = connection.scalar(
        select(jobs.c.description).where(jobs.c.id == review.job_id).with_for_update(read=True)
    )
    if description is None:
        raise HTTPException(status_code=404, detail="The selected job no longer exists.")
    if description.strip() != review.job_description:
        raise HTTPException(status_code=409, detail="The saved job description differs. Select the job again and recompare.")
    return review.job_id


@router.post("", response_model=ReviewResult, dependencies=[Depends(require_write_header)])
def save_review(review: ReviewInput, request: Request, recruiter: SignedInRecruiter) -> ReviewResult:
    engine = request.app.state.db_engine
    if engine is None:
        raise HTTPException(status_code=503, detail="Database unavailable.")

    # Preserve fingerprints from before record reuse and retain nulls in the score snapshot.
    optional_fields = ("candidate_name", "job_title", "candidate_id", "job_id")
    omitted = {field for field in optional_fields if getattr(review, field) is None}
    fingerprint = sha256(review.model_dump_json(exclude=omitted).encode()).hexdigest()
    try:
        try:
            with engine.begin() as connection:
                existing = find_review(connection, review.review_id)
                if existing is not None:
                    return restore_review(existing, fingerprint, recruiter.id)

                result = score_match(review)
                if result.score is None:
                    raise HTTPException(status_code=422, detail="Only a scored match can be saved.")
                if result != review.preview:
                    raise HTTPException(status_code=409, detail="The score or evidence changed. Compare the documents again before saving.")

                candidate_id = resolve_candidate(connection, review)
                job_id = resolve_job(connection, review)
                connection.execute(insert(matches).values(
                    candidate_id=candidate_id,
                    job_id=job_id,
                    score=result.score,
                    review_id=review.review_id,
                    review_fingerprint=fingerprint,
                    review_note=review.review_note or None,
                    score_explanation=result.model_dump(mode="json"),
                    scoring_version=SCORING_VERSIONS[review.method],
                    recruiter_id=recruiter.id,
                ))
                stored = find_review(connection, review.review_id)
                return ReviewResult.model_validate(dict(stored))
        except IntegrityError as error:
            # A concurrent identical submission can commit after our initial lookup.
            if getattr(getattr(error.orig, "diag", None), "constraint_name", None) != "uq_matches_review_id":
                raise
            with engine.connect() as connection:
                return restore_review(find_review(connection, review.review_id), fingerprint, recruiter.id)
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Could not save the review. Check the database and try again.") from None
