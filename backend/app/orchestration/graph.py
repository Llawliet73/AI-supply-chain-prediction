"""LangGraph-based pipeline orchestrator.

The pipeline is linear:
    ingest -> extract -> predict -> mitigate

We use LangGraph's `StateGraph` so the workflow is declarative, observable,
and easy to extend with conditional branches in the future. Each node is a
thin adapter that calls one agent.
"""
from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, StateGraph

from ..agents.event_extraction import EventExtractionAgent
from ..agents.mitigation_planner import MitigationPlannerAgent
from ..agents.news_ingestion import NewsIngestionAgent
from ..agents.risk_prediction import RiskPredictionAgent
from ..config.logging import get_logger
from ..services.llm_client import LLMClient

logger = get_logger(__name__)


class PipelineState(TypedDict, total=False):
    session: Any
    article: dict[str, Any]
    article_id: str
    deduplicated: bool
    event_ids: list[str]
    prediction_ids: list[str]
    mitigation_ids: list[str]
    user_id: Any
    request_id: str
    skip_mitigation: bool


def build_pipeline(llm: LLMClient):
    """Build and compile the LangGraph state machine."""
    ingest_agent = NewsIngestionAgent()
    extract_agent = EventExtractionAgent(llm)
    risk_agent = RiskPredictionAgent(llm)
    mitigate_agent = MitigationPlannerAgent(llm)

    async def _ingest(state: PipelineState) -> PipelineState:
        return await ingest_agent.run(state)  # type: ignore[arg-type]

    async def _extract(state: PipelineState) -> PipelineState:
        return await extract_agent.run(state)  # type: ignore[arg-type]

    async def _predict(state: PipelineState) -> PipelineState:
        return await risk_agent.run(state)  # type: ignore[arg-type]

    async def _mitigate(state: PipelineState) -> PipelineState:
        if state.get("skip_mitigation"):
            state["mitigation_ids"] = []
            return state
        return await mitigate_agent.run(state)  # type: ignore[arg-type]

    graph = StateGraph(PipelineState)
    graph.add_node("ingest", _ingest)
    graph.add_node("extract", _extract)
    graph.add_node("predict", _predict)
    graph.add_node("mitigate", _mitigate)
    graph.set_entry_point("ingest")
    graph.add_edge("ingest", "extract")
    graph.add_edge("extract", "predict")
    graph.add_edge("predict", "mitigate")
    graph.add_edge("mitigate", END)
    return graph.compile()
