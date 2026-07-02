"""Similar-events endpoint powered by pgvector cosine distance."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.models import Event, User
from ...db.session import get_db
from ...schemas.common import SuccessResponse
from ...schemas.extra import SimilarEventOut
from ...schemas.news import EventOut
from ...services.auth_service import get_current_user

router = APIRouter(tags=["events"])


@router.get(
    "/events/{event_id}/similar",
    response_model=SuccessResponse[list[SimilarEventOut]],
)
async def similar_events(
    event_id: str = Path(min_length=32, max_length=36),
    limit: int = Query(default=5, ge=1, le=50),
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),  # noqa: ARG001
) -> SuccessResponse[list[SimilarEventOut]]:
    """Return the top-K semantically nearest events using pgvector cosine distance."""
    result = await session.execute(select(Event).where(Event.id == event_id))
    src = result.scalar_one_or_none()
    if src is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "event_not_found", "message": "Event not found"},
        )
    if src.embedding is None:
        return SuccessResponse(data=[])

    distance = Event.embedding.cosine_distance(src.embedding)
    stmt = (
        select(Event, distance.label("dist"))
        .where(Event.id != src.id)
        .where(Event.embedding.is_not(None))
        .order_by(distance)
        .limit(limit)
    )
    rows = (await session.execute(stmt)).all()

    return SuccessResponse(
        data=[
            SimilarEventOut(
                event=EventOut(
                    id=str(e.id),
                    article_id=str(e.article_id),
                    country=e.country,
                    industry=e.industry,
                    event_type=e.event_type,
                    severity=e.severity,
                    confidence=e.confidence,
                    summary=e.summary,
                    created_at=e.created_at,
                ),
                # Cosine distance ∈ [0,2] → similarity ∈ [0,1].
                similarity=max(0.0, min(1.0, 1.0 - float(dist) / 2.0)),
            )
            for e, dist in rows
        ]
    )
