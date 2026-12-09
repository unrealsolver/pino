from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from itertools import groupby
from typing import Annotated
from urllib.parse import quote, urlencode, urlsplit
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from jinja2 import Environment, PackageLoader, select_autoescape
from pino_core.cities import resolve_city
from pino_core.schedules import ProjectedOccurrence, expand_schedule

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


@router.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
@router.api_route("/vilnius", methods=["GET", "HEAD"], include_in_schema=False)
@router.api_route("/vilnius/", methods=["GET", "HEAD"], include_in_schema=False)
@router.get("/lt", include_in_schema=False)
@router.get("/en", include_in_schema=False)
def discovery_entry(request: Request) -> RedirectResponse:
    language = "en" if request.url.path == "/en" else "lt"
    destination = f"/{language}/vilnius"
    query = request.url.query
    if request.url.path in {"/", "/vilnius", "/vilnius/"}:
        return RedirectResponse(f"/app?{query}" if query else "/app", status_code=308)
    if language == "lt" and LEGACY_FILTER_KEYS.intersection(request.query_params):
        destination = "/app"
    return RedirectResponse(f"{destination}?{query}" if query else destination)


@router.get("/robots.txt", response_class=PlainTextResponse, include_in_schema=False)
def robots() -> str:
    return f"Sitemap: {PUBLIC_ORIGIN}/sitemap.xml\n"


@router.get("/sitemap.xml", include_in_schema=False)
def sitemap() -> Response:
    return Response(
        templates.get_template("sitemap.xml").render(
            urls=[f"{PUBLIC_ORIGIN}/{language}/vilnius" for language in EDITIONS]
        ),
        media_type="application/xml",
    )


@router.get("/event/{event_id}", response_class=HTMLResponse, include_in_schema=False)
def event_page(
    event_id: str, request: Request,
    service: Annotated[EventService, Depends(get_event_service)],
) -> Response:
    event = service.get_event(event_id)
    if event is None:
        return HTMLResponse(
            templates.get_template("event_detail.html").render(
                event=None, app_version=request.app.version
            ),
            status_code=404,
        )

    if event.event_path != f"/event/{quote(event_id, safe='')}":
        query = f"?{request.url.query}" if request.url.query else ""
        return RedirectResponse(f"{event.event_path}{query}", status_code=308)
    canonical = f"{PUBLIC_ORIGIN}{event.event_path}"
    poster = next((image for image in event.images if _public_link(image, local=True)), None)
    city_timezone = ZoneInfo(event.timezone)
    explicit_dates = []
    if (
        event.schedule
        and event.schedule["kind"] == "occurrences"
        and event.relevant_from is not None
        and event.relevant_to is not None
    ):
        occurrences = expand_schedule(
            event.schedule,
            window_start=event.relevant_from,
            window_end=event.relevant_to,
            key_prefix=event.event_id,
        )
        explicit_dates = [
            _format_occurrence(occurrence, city_timezone, _event_date)
            for occurrence in sorted(occurrences, key=lambda item: item.starts_at)
        ]
    period = ""
    if event.relevant_from and not event.schedule:
        period = _format_occurrence(
            ProjectedOccurrence("", event.relevant_from, event.relevant_to),
            city_timezone,
            _event_date,
        )
    description = " ".join((event.text or event.summary or event.title).split())
    return HTMLResponse(
        templates.get_template("event_detail.html").render(
            event=event,
            app_version=request.app.version,
            canonical=canonical,
            poster=poster,
            poster_url=f"{PUBLIC_ORIGIN}{poster}" if poster and poster.startswith("/") else poster,
            source_url=event.url if event.url and _public_link(event.url) else None,
            description=description,
            explicit_dates=explicit_dates,
            period=period,
            plausible=_plausible_enabled(request),
        ),
        headers={"Content-Language": "en"},
    )


@router.get("/{language}/vilnius", response_class=HTMLResponse, include_in_schema=False)
def city_listing(
    language: str, request: Request, service: Annotated[EventService, Depends(get_event_service)]
) -> Response:
    edition = EDITIONS.get(language)
    city = resolve_city(VILNIUS_CITY_ID)
    if edition is None or city is None:
        raise HTTPException(status_code=404, detail="City listing not found")
    if language == "lt" and LEGACY_FILTER_KEYS.intersection(request.query_params):
        return RedirectResponse(f"/app?{request.url.query}", status_code=307)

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
                    "href": event.event_path,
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
            app_version=request.app.version,
            edition=edition,
            editions=EDITIONS,
            public_origin=PUBLIC_ORIGIN,
            first_day=format_date(first_day),
            last_day=format_date(last_day),
            days=days,
            plausible=_plausible_enabled(request),
        ),
        headers={"Content-Language": language},
    )


def _plausible_enabled(request: Request) -> bool:
    return str(request.base_url).rstrip("/") == PUBLIC_ORIGIN


def _day_link(day: date, city_timezone: ZoneInfo) -> str:
    day_end = datetime.combine(day, time(23, 59, 59, 999000), tzinfo=city_timezone)
    params = urlencode({"date_from": day.isoformat(), "date_to": day_end.isoformat()})
    return f"/app?{params}"


def _event_date(day: date) -> str:
    return f"{day.day} {EDITIONS['en']['months'][day.month - 1]} {day.year}"


def _public_link(url: str, *, local: bool = False) -> bool:
    if url != url.strip() or "\\" in url or any(ord(char) < 32 for char in url):
        return False
    if local and url.startswith("/") and not url.startswith("//"):
        return True
    try:
        parsed = urlsplit(url)
        return parsed.scheme in {"http", "https"} and bool(parsed.hostname) and not parsed.username
    except ValueError:
        return False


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
