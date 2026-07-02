"""News ingestion + risk prediction endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...config.logging import get_logger
from ...db.models import (
    Event,
    MitigationPlan,
    NewsArticle,
    RiskPrediction,
    User,
)
from ...db.session import get_db
from ...orchestration.graph import build_pipeline
from ...schemas.common import SuccessResponse
from ...schemas.news import (
    EventOut,
    FetchExternalNewsRequest,
    IngestNewsRequest,
    MitigationPlanOut,
    PredictRiskRequest,
    PredictRiskResponse,
    RiskPredictionOut,
)
from ...services.auth_service import get_current_user
from ...services.llm_client import get_llm_client
from ...services.news_providers import get_news_provider

logger = get_logger(__name__)

router = APIRouter(tags=["pipeline"])

# Build the pipeline once at import time – the agents are stateless.
_pipeline = None


def _get_pipeline():
    global _pipeline
    if _pipeline is None:
        _pipeline = build_pipeline(get_llm_client())
    return _pipeline


def _serialize_pipeline_output(
    article_id: str,
    events: list[Event],
    predictions: list[RiskPrediction],
    mitigations: list[MitigationPlan],
) -> PredictRiskResponse:
    return PredictRiskResponse(
        article_id=article_id,
        events=[
            EventOut(
                id=str(e.id),
                article_id=str(e.article_id),
                country=e.country,
                industry=e.industry,
                event_type=e.event_type,
                severity=e.severity,
                confidence=e.confidence,
                summary=e.summary,
                created_at=e.created_at,
            )
            for e in events
        ],
        predictions=[
            RiskPredictionOut(
                id=str(p.id),
                event_id=str(p.event_id),
                disruption_probability=p.disruption_probability,
                downstream_impact=p.downstream_impact,
                reasoning=p.reasoning,
                confidence=p.confidence,
                model=p.model,
                created_at=p.created_at,
            )
            for p in predictions
        ],
        mitigations=[
            MitigationPlanOut(
                id=str(m.id),
                prediction_id=str(m.prediction_id),
                strategies=m.strategies,
                inventory_actions=m.inventory_actions,
                supplier_alternatives=m.supplier_alternatives,
                recovery_days_estimate=m.recovery_days_estimate,
                priority=m.priority,
                created_at=m.created_at,
            )
            for m in mitigations
        ],
    )


@router.post("/ingest-news", response_model=SuccessResponse[PredictRiskResponse])
async def ingest_news(
    payload: IngestNewsRequest,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SuccessResponse[PredictRiskResponse]:
    """Manually ingest an article; runs the full pipeline."""
    pipeline = _get_pipeline()
    state = await pipeline.ainvoke(
        {
            "session": session,
            "article": payload.model_dump(mode="python"),
            "user_id": user.id,
        }
    )
    await session.commit()

    article_id = state["article_id"]
    events = (
        await session.execute(select(Event).where(Event.article_id == article_id))
    ).scalars().all()
    event_ids = [e.id for e in events]
    predictions = (
        await session.execute(
            select(RiskPrediction).where(RiskPrediction.event_id.in_(event_ids))
        )
    ).scalars().all() if event_ids else []
    pred_ids = [p.id for p in predictions]
    mitigations = (
        await session.execute(
            select(MitigationPlan).where(MitigationPlan.prediction_id.in_(pred_ids))
        )
    ).scalars().all() if pred_ids else []

    return SuccessResponse(
        data=_serialize_pipeline_output(article_id, events, predictions, mitigations)
    )


@router.post("/predict-risk", response_model=SuccessResponse[PredictRiskResponse])
async def predict_risk(
    payload: PredictRiskRequest,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),  # noqa: ARG001
) -> SuccessResponse[PredictRiskResponse]:
    """Re-run risk prediction + mitigation for an existing article."""
    if not payload.article_id and not payload.event_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "missing_input", "message": "article_id or event_id required"},
        )

    article_id = payload.article_id
    if article_id is None and payload.event_id:
        ev = (
            await session.execute(select(Event).where(Event.id == payload.event_id))
        ).scalar_one_or_none()
        if ev is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "event_not_found", "message": "Event not found"},
            )
        article_id = str(ev.article_id)

    article = (
        await session.execute(select(NewsArticle).where(NewsArticle.id == article_id))
    ).scalar_one_or_none()
    if article is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "article_not_found", "message": "Article not found"},
        )

    pipeline = _get_pipeline()
    article_payload = {
        "title": article.title,
        "content": article.content,
        "source": article.source,
        "url": article.url,
        "author": article.author,
        "language": article.language,
        "published_at": article.published_at,
        "provider": article.provider or "manual",
    }
    state = await pipeline.ainvoke(
        {
            "session": session,
            "article": article_payload,
            "user_id": None,
            "skip_mitigation": not payload.auto_mitigate,
        }
    )
    await session.commit()

    events = (
        await session.execute(select(Event).where(Event.article_id == state["article_id"]))
    ).scalars().all()
    event_ids = [e.id for e in events]
    predictions = (
        await session.execute(
            select(RiskPrediction).where(RiskPrediction.event_id.in_(event_ids))
        )
    ).scalars().all() if event_ids else []
    pred_ids = [p.id for p in predictions]
    mitigations = (
        await session.execute(
            select(MitigationPlan).where(MitigationPlan.prediction_id.in_(pred_ids))
        )
    ).scalars().all() if pred_ids else []

    return SuccessResponse(
        data=_serialize_pipeline_output(state["article_id"], events, predictions, mitigations)
    )


@router.post("/fetch-external-news", response_model=SuccessResponse[dict])
async def fetch_external_news(
    payload: FetchExternalNewsRequest,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SuccessResponse[dict]:
    """Pull articles from the configured external provider and run the pipeline.

    Falls back gracefully if the provider is unavailable.
    """
    provider = get_news_provider()
    if provider is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "external_news_unavailable",
                "message": "No configured external news provider. Use /ingest-news instead.",
            },
        )

    articles = await provider.fetch(
        payload.query, page_size=payload.page_size, language=payload.language
    )
    pipeline = _get_pipeline()
    processed: list[str] = []
    skipped: list[str] = []
    for raw in articles:
        if not raw.title or not raw.content:
            continue
        try:
            state = await pipeline.ainvoke(
                {
                    "session": session,
                    "article": {
                        "title": raw.title,
                        "content": raw.content,
                        "source": raw.source,
                        "url": raw.url,
                        "author": raw.author,
                        "language": raw.language or "en",
                        "published_at": raw.published_at,
                        "provider": raw.provider,
                    },
                    "user_id": user.id,
                }
            )
            await session.commit()
            (processed if not state.get("deduplicated") else skipped).append(state["article_id"])
        except Exception as exc:  # noqa: BLE001 – individual article failures shouldn't abort the batch
            await session.rollback()
            logger.warning("pipeline_article_failed", error_type=type(exc).__name__)

    return SuccessResponse(
        data={
            "fetched": len(articles),
            "processed_article_ids": processed,
            "deduplicated_article_ids": skipped,
            "provider": provider.name,
        }
    )
