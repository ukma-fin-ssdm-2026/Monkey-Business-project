"""Analytics calculations for the candidate's application funnel (FR-019–021).

Використання ШІ: GitHub Copilot — реалізовано обчислення статусів когорти,
накопичувальної воронки та конверсії на основі журналу card_moves.
Верифікація: На прикладі карток, що пройшли різні етапи, вручну звірив
накопичувальні кількості та відсотки переходу з формулами у вимогах.
"""

from __future__ import annotations

from datetime import date
from uuid import UUID

from .domain import Card, CardMoveRecord, Stage
from .schemas import AnalyticsOut, AnalyticsStageOut


def build_analytics(
    *,
    from_date: date,
    to_date: date,
    stages: list[Stage],
    cards: list[Card],
    history: list[CardMoveRecord],
) -> AnalyticsOut:
    """Build a creation-date cohort report using each card's recorded progress."""
    ordered_stages = sorted(
        stages, key=lambda stage: (stage.order_index, stage.created_at)
    )
    stage_order = {stage.id: index for index, stage in enumerate(ordered_stages)}
    cohort = [card for card in cards if from_date <= card.created_at.date() <= to_date]
    cohort_ids = {card.id for card in cohort}
    furthest_reached: dict[UUID, int] = {}
    for event in history:
        if event.card_id not in cohort_ids or event.to_stage_id not in stage_order:
            continue
        order = stage_order[event.to_stage_id]
        furthest_reached[event.card_id] = max(
            furthest_reached.get(event.card_id, -1), order
        )

    stage_counts = [
        sum(1 for furthest in furthest_reached.values() if furthest >= index)
        for index in range(len(ordered_stages))
    ]
    stage_results: list[AnalyticsStageOut] = []
    for index, stage in enumerate(ordered_stages):
        conversion = None
        if index > 0 and stage_counts[index - 1] > 0:
            conversion = round(stage_counts[index] / stage_counts[index - 1] * 100, 1)
        stage_results.append(
            AnalyticsStageOut(
                stage_id=stage.id,
                stage_name=stage.name,
                order_index=stage.order_index,
                card_count=stage_counts[index],
                conversion_rate=conversion,
            )
        )

    return AnalyticsOut(
        from_date=from_date,
        to_date=to_date,
        active_count=sum(card.status == "active" for card in cohort),
        closed_count=sum(
            card.status in {"rejected", "offer_accepted"} for card in cohort
        ),
        stages=stage_results,
    )
