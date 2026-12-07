"""Job polling (docs/07 §B)."""

from __future__ import annotations

import hashlib

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.schemas import JobOut
from app.core.errors import NotFound
from app.db.models import Job
from app.db.session import get_session

router = APIRouter(tags=["jobs"])


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(
    job_id: int,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> JobOut:
    job = session.get(Job, job_id)
    if job is None:
        raise NotFound(f"job {job_id} not found")
    response.headers["Cache-Control"] = "no-store"
    etag = hashlib.sha256(
        f"{job.id}:{job.status}:{job.stage}:{job.progress}:{job.finished_at}".encode()
    ).hexdigest()
    response.headers["ETag"] = f'"{etag}"'
    if request.headers.get("if-none-match") == f'"{etag}"':
        response.status_code = 304
    return JobOut(
        id=job.id,
        status=job.status,
        stage=job.stage,
        progress=job.progress,
        error=job.error,
        finished_at=job.finished_at,
    )
