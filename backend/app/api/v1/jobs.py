"""Background job endpoints (enqueue + status).

Enqueues external-news fetch to the RQ worker so the request returns
immediately. The synchronous `/fetch-external-news` endpoint still exists for
callers that want blocking behavior.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Path, status
from rq.exceptions import NoSuchJobError
from rq.job import Job

from ...db.models import User
from ...schemas.common import SuccessResponse
from ...schemas.extra import JobEnqueuedResponse, JobStatusResponse
from ...schemas.news import FetchExternalNewsRequest
from ...services.auth_service import get_current_user
from ...workers.queue import get_queue, get_sync_redis

router = APIRouter(tags=["jobs"])


@router.post(
    "/fetch-external-news-async",
    response_model=SuccessResponse[JobEnqueuedResponse],
    status_code=202,
)
async def enqueue_external_fetch(
    payload: FetchExternalNewsRequest,
    user: User = Depends(get_current_user),  # noqa: ARG001
) -> SuccessResponse[JobEnqueuedResponse]:
    """Enqueue an external-news ingestion batch. Returns 202 + job id."""
    job = get_queue().enqueue(
        "app.workers.tasks.fetch_and_process_news",
        payload.query,
        payload.page_size,
        payload.language,
        None,
    )
    return SuccessResponse(
        data=JobEnqueuedResponse(
            job_id=job.id,
            status=job.get_status(refresh=False) or "queued",
            enqueued_at=datetime.now(timezone.utc),
        )
    )


@router.get(
    "/jobs/{job_id}",
    response_model=SuccessResponse[JobStatusResponse],
)
async def get_job_status(
    job_id: str = Path(min_length=8, max_length=64),
    user: User = Depends(get_current_user),  # noqa: ARG001
) -> SuccessResponse[JobStatusResponse]:
    try:
        job = Job.fetch(job_id, connection=get_sync_redis())
    except NoSuchJobError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "job_not_found", "message": "Job not found or expired"},
        )
    return SuccessResponse(
        data=JobStatusResponse(
            job_id=job.id,
            status=job.get_status(refresh=True) or "unknown",
            result=job.result if job.result and isinstance(job.result, dict) else None,
            error=str(job.exc_info)[:400] if job.exc_info else None,
        )
    )
