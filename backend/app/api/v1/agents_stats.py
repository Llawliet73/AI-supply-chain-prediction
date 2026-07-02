"""Per-agent execution stats.

Stats are derived from persisted artifacts (events, predictions, mitigations)
since we don't yet keep an execution-history table. Every artifact carries a
`created_at` and links back to its producing agent, giving us:

* last_execution: `max(created_at)` of the agent's output table.
* total_runs   : `count(*)` of the agent's output rows.
* success_rate : downstream / upstream ratio.

This is intentionally lightweight and O(1) queries — good enough to power a
monitoring page without a dedicated events log.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ...db.models import Event, MitigationPlan, NewsArticle, RiskPrediction, User
from ...db.session import get_db
from ...schemas.common import SuccessResponse
from ...services.auth_service import get_current_user

router = APIRouter(prefix="/agents", tags=["agents"])


async def _stats(session: AsyncSession, model) -> tuple[int, str | None]:
    total = (await session.execute(select(func.count(model.id)))).scalar_one()
    last = (await session.execute(select(func.max(model.created_at)))).scalar()
    return int(total), (last.isoformat() if last else None)


@router.get("/stats", response_model=SuccessResponse[list[dict]])
async def agents_stats(
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),  # noqa: ARG001
) -> SuccessResponse[list[dict]]:
    art_total, art_last = await _stats(session, NewsArticle)
    ev_total, ev_last = await _stats(session, Event)
    pr_total, pr_last = await _stats(session, RiskPrediction)
    mt_total, mt_last = await _stats(session, MitigationPlan)

    def rate(num: int, denom: int) -> float:
        return 1.0 if denom == 0 else min(1.0, num / denom)

    return SuccessResponse(data=[
        {
            "name": "news_ingestion",
            "display_name": "News Ingestion Agent",
            "total_runs": art_total,
            "last_execution": art_last,
            "success_rate": 1.0,
            "downstream_output": ev_total,
        },
        {
            "name": "event_extraction",
            "display_name": "Event Extraction Agent",
            "total_runs": art_total,
            "last_execution": ev_last,
            "success_rate": rate(ev_total, art_total),
            "downstream_output": ev_total,
        },
        {
            "name": "risk_prediction",
            "display_name": "Risk Prediction Agent",
            "total_runs": ev_total,
            "last_execution": pr_last,
            "success_rate": rate(pr_total, ev_total),
            "downstream_output": pr_total,
        },
        {
            "name": "mitigation_planner",
            "display_name": "Mitigation Planner Agent",
            "total_runs": pr_total,
            "last_execution": mt_last,
            "success_rate": rate(mt_total, pr_total),
            "downstream_output": mt_total,
        },
    ])
