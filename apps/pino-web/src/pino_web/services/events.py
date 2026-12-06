from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from urllib.parse import quote
from zoneinfo import ZoneInfo

from pino_core.cities import City, resolve_city
from pino_core.config import PinoConfig
from pino_core.dates import DEFAULT_SOURCE_TIMEZONE
from pino_core.models import Record, Refinement
from pino_core.schedules import ProjectedOccurrence, compile_weekly_pattern, expand_schedule
from pino_core.storage import EventQueryResult, PublishedEvent
from pino_web.repositories.events import EventRepository
from pino_web.schemas import EventDetail, EventItem, EventListResponse

MAX_QUERY_DAYS = 370
DEFAULT_EVENT_LIMIT = 300
MONTHLY_LISTING_DAYS = 30


@dataclass(frozen=True)
class EventFilters:
    date_from: datetime | None = None
    date_to: datetime | None = None
    categories: list[str] = field(default_factory=list)
    min_score: float = 0.0
    query: str = ""
    limit: int = DEFAULT_EVENT_LIMIT
    city: str | None = None


@dataclass(frozen=True)
class MonthlyEvent:
    event_id: str
    event_path: str
    title: str
    location: str | None
    next_date: date
    occurrences: tuple[ProjectedOccurrence, ...]


class EventQueryError(ValueError):
    pass


class EventService:
    def __init__(
        self,
        *,
        config: PinoConfig,
        repository: EventRepository,
        local_timezone: ZoneInfo | None = None,
    ) -> None:
        self.config = config
        self.repository = repository
        self.local_timezone = local_timezone or ZoneInfo(DEFAULT_SOURCE_TIMEZONE)

    def get_event(self, event_id: str) -> EventDetail | None:
        result = self.repository.get_event(event_id)
        if result is None:
            return None
        record, refinement = result.record, result.refinement
        schedule = refinement.schedule
        city = resolve_city(refinement.city_id) if refinement.city_id else None
        timezone_name = city.timezone if city else _timezone_name(self.local_timezone)
        if schedule is not None:
            timezone_name = schedule["timezone"]
        return EventDetail(
            event_id=result.event_id,
            event_path=_event_path(result),
            short_id=result.url_key.rsplit("-", 1)[-1] if result.url_key else None,
            refinement_id=refinement.id,
            record_id=record.id,
            source_event_id=record.external_id,
            source_kind=record.kind,
            title=_event_title(record, refinement),
            source_title=record.title,
            short_title=refinement.short_title,
            summary=refinement.summary,
            text=record.text,
            source=record.source,
            url=record.url,
            images=_event_images(record, self.config.media.public_url),
            location=refinement.location,
            city_id=refinement.city_id,
            timezone=timezone_name,
            published_at=record.published_at,
            captured_at=record.captured_at,
            refined_at=refinement.refined_at,
            relevant_from=refinement.relevant_from,
            relevant_to=refinement.relevant_to,
            schedule=schedule,
            weekly_multirange=(
                compile_weekly_pattern(schedule).as_postgresql_multirange() if schedule else None
            ),
            category_scores=refinement.category_scores,
        )

    def list_events(
        self,
        *,
        filters: EventFilters,
    ) -> EventListResponse:
        selected_city = _selected_city(filters.city)
        timezone_info = _city_timezone(selected_city) if selected_city else self.local_timezone
        try:
            window_start, window_end = _resolve_window(
                filters.date_from,
                filters.date_to,
                timezone_info,
            )
            # Leave room for timezone conversion and overnight recurrence expansion.
            if any(value.year in (1, 9999) for value in (window_start, window_end)):
                raise OverflowError
        except OverflowError:
            raise EventQueryError("date range is outside supported datetime bounds") from None
        if window_end < window_start:
            raise EventQueryError("date_to must be on or after date_from")
        if window_end - window_start > timedelta(days=MAX_QUERY_DAYS):
            raise EventQueryError(f"date range cannot exceed {MAX_QUERY_DAYS} days")

        known_categories = _known_categories(self.config)
        selected_categories = _validate_categories(filters.categories, known_categories)
        results = self.repository.query_events(
            window_start=window_start.astimezone(timezone.utc),
            window_end=window_end.astimezone(timezone.utc),
            categories=selected_categories,
            min_score=filters.min_score,
            text_query=filters.query,
            city_id=selected_city.id if selected_city is not None else None,
            limit=filters.limit,
        )
        events = [
            item
            for result in results
            for item in _to_event_items(
                result,
                timezone_info,
                window_start=window_start,
                window_end=window_end,
                media_public_url=self.config.media.public_url,
            )
        ]
        events.sort(key=lambda event: event.starts_at)
        return EventListResponse(
            timezone=_timezone_name(timezone_info),
            categories=known_categories,
            events=events[: filters.limit],
        )

    def list_monthly_events(self, city: City, *, now: datetime | None = None) -> list[MonthlyEvent]:
        city_timezone = _city_timezone(city)
        if now is None:
            now = datetime.now(timezone.utc)
        elif now.tzinfo is None:
            raise ValueError("now must be timezone-aware")
        window_start = now.astimezone(timezone.utc)
        first_date = now.astimezone(city_timezone).date()
        window_end = datetime.combine(
            first_date + timedelta(days=MONTHLY_LISTING_DAYS), time.min, tzinfo=city_timezone
        ).astimezone(timezone.utc) - timedelta(microseconds=1)

        results = self.repository.query_monthly_events(
            city_id=city.id,
            window_start=window_start,
            window_end=window_end,
        )
        events = []
        for result in results:
            refinement = result.refinement
            if refinement.schedule is None:
                if refinement.relevant_from is None:
                    continue
                # The daily browser splits this interval by day. Keep its actual
                # bounds here without inferring opening hours or separate sessions.
                occurrences = (
                    ProjectedOccurrence(
                        result.event_id, refinement.relevant_from, refinement.relevant_to
                    ),
                )
            else:
                occurrences = tuple(
                    sorted(
                        expand_schedule(
                            refinement.schedule,
                            window_start=window_start,
                            window_end=window_end,
                            key_prefix=result.event_id,
                        ),
                        key=lambda occurrence: occurrence.starts_at.astimezone(timezone.utc),
                    )
                )
                if not occurrences:
                    continue
            next_start = max(window_start, occurrences[0].starts_at.astimezone(timezone.utc))
            events.append(
                MonthlyEvent(
                    event_id=result.event_id,
                    event_path=_event_path(result),
                    title=_event_title(result.record, refinement),
                    location=refinement.location,
                    next_date=next_start.astimezone(city_timezone).date(),
                    occurrences=occurrences,
                )
            )
        events.sort(
            key=lambda event: (
                max(window_start, event.occurrences[0].starts_at.astimezone(timezone.utc)),
                event.event_id,
            )
        )
        return events


def _selected_city(value: str | None) -> City | None:
    if value is None:
        return None
    city = resolve_city(value)
    if city is None:
        raise EventQueryError(f"unknown city: {value}")
    return city


def _city_timezone(city: City) -> ZoneInfo:
    return ZoneInfo(city.timezone)


def _timezone_name(value: tzinfo) -> str:
    key = getattr(value, "key", None)
    if isinstance(key, str) and key:
        return key
    return value.tzname(None) or str(value)


def _resolve_window(
    date_from: datetime | None,
    date_to: datetime | None,
    local_timezone: ZoneInfo,
) -> tuple[datetime, datetime]:
    if date_from is None:
        now = datetime.now(local_timezone)
        date_from = datetime.combine(now.date(), time.min, tzinfo=local_timezone)
    else:
        date_from = _ensure_timezone(date_from, local_timezone)
    if date_to is None:
        date_to = date_from + timedelta(days=MAX_QUERY_DAYS)
    else:
        date_to = _ensure_timezone(date_to, local_timezone)
    return date_from, date_to


def _ensure_timezone(value: datetime, local_timezone: ZoneInfo) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=local_timezone)
    return value


def _known_categories(config: PinoConfig) -> list[str]:
    return [category.name for category in config.refinement.categories]


def _validate_categories(values: list[str], known_categories: list[str]) -> list[str]:
    selected = [value.strip() for value in values if value.strip()]
    unknown = sorted(set(selected) - set(known_categories))
    if unknown:
        raise EventQueryError(f"unknown category: {', '.join(unknown)}")
    return selected


def _event_title(record: Record, refinement: Refinement) -> str:
    return (refinement.summary or "").strip() or record.title or "Untitled event"


def _event_images(record: Record, media_public_url: str) -> list[str]:
    return [f"{media_public_url.rstrip('/')}/{image.path}" for image in record.images]


def _to_event_items(
    result: EventQueryResult,
    local_timezone: tzinfo,
    *,
    window_start: datetime,
    window_end: datetime,
    media_public_url: str = "/media",
) -> list[EventItem]:
    record = result.record
    refinement = result.refinement
    if refinement.relevant_from is None:
        raise ValueError("event query returned an undated refinement")
    if refinement.schedule is not None:
        occurrences = [
            (item.key, item.starts_at, item.ends_at)
            for item in expand_schedule(
                refinement.schedule,
                window_start=window_start,
                window_end=window_end,
                key_prefix=result.event_id,
            )
        ]
    else:
        occurrences = _expand_default_occurrences(
            refinement,
            result.event_id,
            window_start,
            window_end,
            display_timezone=local_timezone,
        )
    return [
        EventItem(
            images=_event_images(record, media_public_url),
            event_id=result.event_id,
            event_path=_event_path(result),
            refinement_id=refinement.id,
            occurrence_id=occurrence_id,
            title=_event_title(record, refinement),
            short_title=refinement.short_title,
            text=record.text,
            source=record.source,
            url=record.url,
            location=refinement.location,
            city_id=refinement.city_id,
            starts_at=starts_at.astimezone(timezone.utc),
            ends_at=ends_at.astimezone(timezone.utc) if ends_at is not None else None,
            relevant_from=refinement.relevant_from.astimezone(timezone.utc),
            relevant_to=refinement.relevant_to.astimezone(timezone.utc)
            if refinement.relevant_to is not None
            else None,
            category_scores=refinement.category_scores,
            matching_score=result.score,
        )
        for occurrence_id, starts_at, ends_at in occurrences
    ]


def _event_path(event: PublishedEvent) -> str:
    return f"/event/{quote(event.url_key or event.event_id, safe='')}"


def _expand_default_occurrences(
    refinement: Refinement,
    event_id: str,
    window_start: datetime,
    window_end: datetime,
    *,
    display_timezone: tzinfo,
) -> list[tuple[str, datetime, datetime | None]]:
    relevant_from = refinement.relevant_from
    relevant_to = refinement.relevant_to
    if relevant_to is None:
        if not (window_start <= relevant_from <= window_end):
            return []
        occurrence_key = relevant_from.strftime("%Y-%m-%dT%H%M%S")
        return [(f"{event_id}:{occurrence_key}", relevant_from, None)]

    starts_at = max(relevant_from, window_start)
    ends_at = min(relevant_to, window_end)
    if ends_at < starts_at:
        return []
    window_timezone = display_timezone
    starts_at = starts_at.astimezone(window_timezone)
    ends_at = ends_at.astimezone(window_timezone)
    if starts_at.date() == ends_at.date():
        occurrence_key = starts_at.strftime("%Y-%m-%dT%H%M%S")
        return [(f"{event_id}:{occurrence_key}", starts_at, ends_at)]

    occurrences: list[tuple[str, datetime, datetime | None]] = []
    first_day = _start_of_day(starts_at)
    last_day = _start_of_day(ends_at)
    for day in _iter_days(first_day.date(), last_day.date(), window_timezone):
        day_start = day
        day_end = day + timedelta(days=1)
        occurrence_start = max(day_start, starts_at)
        occurrence_end = min(day_end, ends_at)
        if occurrence_end >= occurrence_start:
            occurrence_key = day.strftime("%Y-%m-%d")
            occurrences.append(
                (f"{event_id}:{occurrence_key}", occurrence_start, occurrence_end)
            )
    return occurrences


def _start_of_day(value: datetime) -> datetime:
    return datetime.combine(value.date(), time.min, tzinfo=value.tzinfo)


def _iter_days(start: date, end: date, timezone_info: tzinfo) -> list[datetime]:
    days: list[datetime] = []
    current = start
    while current <= end:
        days.append(datetime.combine(current, time.min, tzinfo=timezone_info))
        current += timedelta(days=1)
    return days
