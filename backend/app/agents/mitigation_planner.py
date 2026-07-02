"""Agent 4 – Mitigation Planner.

For each RiskPrediction, generates a concrete mitigation plan with:
* strategies (free-text recommendations)
* inventory_actions
* supplier_alternatives
* recovery_days_estimate (int)
* priority (enum)
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import Event, MitigationPlan, PriorityEnum, RiskPrediction
from ..services.llm_client import LLMClient
from .base import BaseAgent

SYSTEM_PROMPT = """\
You are a supply-chain mitigation planner. Given a risk prediction, propose a
short, actionable plan. Return ONLY valid JSON:

{
  "strategies": ["<short strategy>", ...],
  "inventory_actions": ["<inventory action>", ...],
  "supplier_alternatives": ["<alternative supplier / region>", ...],
  "recovery_days_estimate": <integer days, 1..365>,
  "priority": "<one of: low, medium, high, urgent>"
}

Keep each list to at most 5 short bullet items. No markdown, no fences.
"""


def _coerce_list(value: Any, max_len: int = 5) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(v).strip()[:300] for v in value if str(v).strip()][:max_len]


def _coerce_priority(value: Any) -> PriorityEnum:
    try:
        return PriorityEnum(value)
    except (ValueError, TypeError):
        return PriorityEnum.medium


def _coerce_recovery_days(value: Any) -> int:
    try:
        days = int(value)
    except (TypeError, ValueError):
        return 14
    return max(1, min(days, 365))


class MitigationPlannerAgent(BaseAgent):
    name = "mitigation_planner"

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def _execute(self, ctx: dict[str, Any]) -> dict[str, Any]:
        session: AsyncSession = ctx["session"]
        prediction_ids: list[str] = ctx.get("prediction_ids") or []
        if not prediction_ids:
            ctx["mitigation_ids"] = []
            return ctx

        result = await session.execute(
            select(RiskPrediction, Event)
            .join(Event, RiskPrediction.event_id == Event.id)
            .where(RiskPrediction.id.in_(prediction_ids))
        )

        mitigation_ids: list[str] = []
        for prediction, event in result.all():
            user_prompt = (
                f"Event type: {event.event_type.value}\n"
                f"Severity: {event.severity.value}\n"
                f"Country: {event.country or 'unknown'}\n"
                f"Industry: {event.industry or 'unknown'}\n"
                f"Disruption probability: {prediction.disruption_probability:.2f}\n"
                f"Downstream impact: {prediction.downstream_impact}\n"
            )
            parsed = await self._llm.complete_json(SYSTEM_PROMPT, user_prompt)
            if not isinstance(parsed, dict):
                parsed = {}
            plan = MitigationPlan(
                prediction_id=prediction.id,
                strategies=_coerce_list(parsed.get("strategies")) or ["Diversify suppliers"],
                inventory_actions=_coerce_list(parsed.get("inventory_actions"))
                or ["Build safety stock for critical SKUs"],
                supplier_alternatives=_coerce_list(parsed.get("supplier_alternatives"))
                or ["Evaluate regional alternative suppliers"],
                recovery_days_estimate=_coerce_recovery_days(parsed.get("recovery_days_estimate")),
                priority=_coerce_priority(parsed.get("priority")),
            )
            session.add(plan)
            await session.flush()
            mitigation_ids.append(str(plan.id))

        ctx["mitigation_ids"] = mitigation_ids
        return ctx
