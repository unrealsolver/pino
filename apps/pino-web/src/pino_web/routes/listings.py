from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from itertools import groupby
from typing import Annotated
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from jinja2 import Environment, PackageLoader, select_autoescape
from pino_core.cities import resolve_city
from pino_core.schedules import ProjectedOccurrence

from pino_web.deps import get_event_service
from pino_web.services.events import MONTHLY_LISTING_DAYS, EventService

PUBLIC_ORIGIN = "https://pino.based.lt"
VILNIUS_CITY_ID = "lt/vilnius"
LEGACY_FILTER_KEYS = {"date_from", "date_to", "category", "min_score", "q"}
EDITIONS = {
    "lt": {
        "language": "Lietuvių",
        "title": "Renginiai Vilniuje",
        "description": "Artimiausių 30 dienų renginiai Vilniuje. Raskite renginių datas ir vietas.",
        "browse": "Naršyti visus renginius",
        "browse_day": "Šios dienos renginiai",
        "schedule": "Kitos datos",
        "empty": "Šiuo laikotarpiu renginių nėra.",
        "weekdays": (
            "pirmadienis", "antradienis", "trečiadienis", "ketvirtadienis",
            "penktadienis", "šeštadienis", "sekmadienis",
        ),
        "months": (
            "sausio", "vasario", "kovo", "balandžio", "gegužės", "birželio",
            "liepos", "rugpjūčio", "rugsėjo", "spalio", "lapkričio", "gruodžio",
        ),
    },
    "en": {
        "language": "English",
        "title": "Events in Vilnius",
        "description": "Find dates and venues for events in Vilnius over the next 30 days.",
        "browse": "Browse all events",
        "browse_day": "Browse this day",
        "schedule": "Other dates",
        "empty": "There are no events listed for these dates.",
        "weekdays": (
            "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
        ),
        "months": (
            "January", "February", "March", "April", "May", "June", "July", "August",
            "September", "October", "November", "December",
        ),
    },
}

router = APIRouter()
templates = Environment(loader=PackageLoader("pino_web"), autoescape=select_autoescape())


@router.get("/{language}/vilnius", response_class=HTMLResponse, include_in_schema=False)
def city_listing(
    language: str, request: Request, service: Annotated[EventService, Depends(get_event_service)]
) -> Response:
    edition = EDITIONS.get(language)
    city = resolve_city(VILNIUS_CITY_ID)
    if edition is None or city is None:
        raise HTTPException(status_code=404, detail="City listing not found")
    if language == "lt" and LEGACY_FILTER_KEYS.intersection(request.query_params):
        return RedirectResponse(f"/vilnius?{request.url.query}", status_code=307)

    city_timezone = ZoneInfo(city.timezone)
    now = datetime.now(city_timezone)
    first_day = now.date()
    last_day = first_day + timedelta(days=MONTHLY_LISTING_DAYS - 1)

    def format_date(day: date) -> str:
        month = edition["months"][day.month - 1]
        if language == "lt":
            return f"{month} {day.day} d."
        return f"{day.day} {month}"

    events = service.list_monthly_events(city, now=now)
    days = [
        {
            "date": day.isoformat(),
            "label": f"{edition['weekdays'][day.weekday()]}, {format_date(day)}",
            "browse_url": _day_link(day, city_timezone),
            "events": [
                {
                    "href": f"/event/{quote(event.refinement_id, safe='')}",
                    "title": event.title,
                    "location": event.location,
                    "occurrences": [
                        _format_occurrence(occurrence, city_timezone, format_date)
                        for occurrence in event.occurrences
                    ],
                }
                for event in day_events
            ],
        }
        for day, day_events in groupby(events, key=lambda event: event.next_date)
    ]
    return HTMLResponse(
        templates.get_template("city_listing.html").render(
            language=language,
            edition=edition,
            editions=EDITIONS,
            public_origin=PUBLIC_ORIGIN,
            first_day=format_date(first_day),
            last_day=format_date(last_day),
            days=days,
        ),
        headers={"Content-Language": language},
    )


def _day_link(day: date, city_timezone: ZoneInfo) -> str:
    day_end = datetime.combine(day, time(23, 59, 59, 999000), tzinfo=city_timezone)
    params = urlencode({"date_from": day.isoformat(), "date_to": day_end.isoformat()})
    return f"/vilnius?{params}"


def _format_occurrence(
    occurrence: ProjectedOccurrence,
    city_timezone: ZoneInfo,
    format_date: Callable[[date], str],
) -> str:
    start = occurrence.starts_at.astimezone(city_timezone)
    end = occurrence.ends_at.astimezone(city_timezone) if occurrence.ends_at else None
    day = format_date(start.date())
    if end is None or end == start:
        return f"{day} · {start:%H:%M}"
    if end.date() == start.date():
        if start.time() == time.min and end.time() >= time(23, 59):
            return day
        return f"{day} · {start:%H:%M}–{end:%H:%M}"
    if end.date() == start.date() + timedelta(days=1):
        return f"{day} · {start:%H:%M} – {format_date(end.date())} · {end:%H:%M}"
    return f"{day} – {format_date(end.date())}"
