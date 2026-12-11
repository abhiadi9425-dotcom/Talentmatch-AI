from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, insert, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Connection, RowMapping
from sqlalchemy.exc import SQLAlchemyError

from app.auth import SignedInRecruiter, require_recruiter, require_write_header
from app.dashboard import Offset, Page, PageSize, Search, database, read_page
from app.matching import TEXT_WITHOUT_NUL
from app.schema import application_history as history
from app.schema import applications, candidates, jobs, matches, recruiters

router = APIRouter(
    prefix="/api/dashboard/applications", tags=["Application tracking"], dependencies=[Depends(require_recruiter)],
)
ApplicationId = Annotated[int, Path(ge=1, le=2**63 - 1)]


class Stage(StrEnum):
    APPLIED = "applied"
    SCREENING = "screening"
    INTERVIEW = "interview"
    OFFER = "offer"
    HIRED = "hired"
    REJECTED = "rejected"


class Application(BaseModel):
    id: int
    candidate_name: str
    job_title: str
    stage: Stage
    revision: int
    updated_at: datetime


class StageEvent(BaseModel):
    revision: int
    stage: Stage
    recruiter: str | None
    changed_at: datetime
    note: str | None


class ApplicationDetail(Application):
    history: list[StageEvent]


class StageChange(BaseModel):
    stage: Stage
    expected_revision: int = Field(ge=1, le=2**31 - 1)
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2_000, pattern=TEXT_WITHOUT_NUL)] | None = None


def application_query():
    return select(
        applications.c.id, applications.c.stage, applications.c.revision, applications.c.updated_at,
        candidates.c.full_name.label("candidate_name"), jobs.c.title.label("job_title"),
    ).select_from(applications.join(candidates).join(jobs))


def detail(connection: Connection, application_id: int) -> ApplicationDetail:
    application = connection.execute(
        application_query().where(applications.c.id == application_id)
    ).mappings().one_or_none()
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found.")
    events = connection.execute(select(
        history.c.revision, history.c.stage, history.c.changed_at, history.c.note,
        recruiters.c.username.label("recruiter"),
    ).select_from(history.outerjoin(recruiters)).where(
        history.c.application_id == application_id, history.c.revision <= application["revision"],
    ).order_by(history.c.revision.desc()).limit(100)).mappings().all()
    return ApplicationDetail.model_validate(dict(application, history=events))


def record_event(connection: Connection, row: RowMapping, recruiter_id: int, note: str | None = None) -> None:
    connection.execute(insert(history).values(
        application_id=row["id"], revision=row["revision"], stage=row["stage"],
        recruiter_id=recruiter_id, changed_at=row["updated_at"], note=note,
    ))


@router.get("", response_model=Page[Application])
def list_applications(
    request: Request, stage: Stage | None = None, limit: PageSize = 10, offset: Offset = 0, q: Search = "",
):
    query = application_query()
    if stage is not None:
        query = query.where(applications.c.stage == stage)
    term = q.strip()
    if term:
        query = query.where(or_(
            candidates.c.full_name.icontains(term, autoescape=True),
            jobs.c.title.icontains(term, autoescape=True),
        ))
    return read_page(request, query.order_by(applications.c.id.desc()), limit, offset)


@router.get("/stage-counts", response_model=dict[Stage, int])
def get_stage_counts(request: Request):
    current_stage = applications.c.stage
    query = select(current_stage, func.count()).group_by(current_stage)
    try:
        with database(request).connect() as connection:
            counts = {stage: count for stage, count in connection.execute(query)}
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Could not load application stage counts.") from None
    return {stage: counts.get(stage, 0) for stage in Stage}


@router.get("/{application_id}", response_model=ApplicationDetail)
def get_application(application_id: ApplicationId, request: Request):
    try:
        with database(request).connect() as connection:
            return detail(connection, application_id)
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Could not load the application.") from None


@router.post("/from-review/{review_id}", response_model=Application, dependencies=[Depends(require_write_header)])
def track_application(review_id: UUID, request: Request, recruiter: SignedInRecruiter):
    try:
        with database(request).begin() as connection:
            pair = connection.execute(select(matches.c.candidate_id, matches.c.job_id).where(
                matches.c.review_id == review_id,
            )).mappings().one_or_none()
            if pair is None:
                raise HTTPException(status_code=404, detail="Saved review not found.")
            created = connection.execute(pg_insert(applications).values(**pair).on_conflict_do_nothing(
                constraint="uq_applications_candidate_job",
            ).returning(applications)).mappings().one_or_none()
            if created is not None:
                record_event(connection, created, recruiter.id)
            row = connection.execute(application_query().where(
                applications.c.candidate_id == pair["candidate_id"], applications.c.job_id == pair["job_id"],
            )).mappings().one()
            return Application.model_validate(dict(row))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Could not start application tracking.") from None


@router.patch("/{application_id}/stage", response_model=ApplicationDetail, dependencies=[Depends(require_write_header)])
def move_application(application_id: ApplicationId, change: StageChange, request: Request, recruiter: SignedInRecruiter):
    try:
        with database(request).begin() as connection:
            current = connection.execute(select(applications.c.stage, applications.c.revision).where(
                applications.c.id == application_id,
            ).with_for_update()).mappings().one_or_none()
            if current is None:
                raise HTTPException(status_code=404, detail="Application not found.")
            if current["revision"] != change.expected_revision:
                raise HTTPException(status_code=409, detail="The stage changed since you opened this application. Reload it and try again.")
            if current["stage"] != change.stage:
                changed = connection.execute(update(applications).where(applications.c.id == application_id).values(
                    stage=change.stage, revision=current["revision"] + 1, updated_at=func.clock_timestamp(),
                ).returning(applications)).mappings().one()
                record_event(connection, changed, recruiter.id, note=change.note or None)
            return detail(connection, application_id)
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Could not save the application stage.") from None
