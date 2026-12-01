from __future__ import annotations

from datetime import datetime

from pino_core.models import Record, Refinement
from pino_core.storage import DatabaseStore, EventQueryResult


class EventRepository:
    def __init__(self, store: DatabaseStore) -> None:
        self.store = store

    def get_event(self, refinement_id: str) -> tuple[Record, Refinement] | None:
        return self.store.get_event(refinement_id)

    def query_events(
        self,
        *,
        window_start: datetime,
        window_end: datetime,
        categories: list[str],
        min_score: float,
        text_query: str,
        limit: int,
        city_id: str | None = None,
    ) -> list[EventQueryResult]:
        return self.store.query_events(
            window_start=window_start,
            window_end=window_end,
            categories=categories,
            min_score=min_score,
            text_query=text_query,
            city_id=city_id,
            limit=limit,
        )

    def query_monthly_events(
        self, *, city_id: str, window_start: datetime, window_end: datetime
    ) -> list[EventQueryResult]:
        return self.store.query_events(
            city_id=city_id,
            window_start=window_start,
            window_end=window_end,
            limit=None,
            include_open_schedules=True,
        )
