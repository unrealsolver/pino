from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from pino_core.config import PinoConfig
from pino_core.models import Record, Refinement
from pino_core.storage import SQLiteStore
from pino_web.app import create_app


def test_published_city_listings_render_localized_html_and_group_occurrences(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 10, 23, 8, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr("pino_web.routes.listings.datetime", FixedDateTime)
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    title = "<script>Muzika Vilniuje</script>"
    record = store.add_record(Record(kind="event", source="test", title=title, text=title)).record
    event = Refinement(
        record_id=record.id,
        content_kind="event",
        city_id="lt/vilnius",
        location="A & B",
        schedule={
            "version": 1,
            "timezone": "Europe/Vilnius",
            "kind": "occurrences",
            "occurrences": [{"start": "2026-10-25T18:00"}, {"start": "2026-11-07T19:00"}],
        },
        refiner="test",
    )
    store.replace_refinements(record.id, [event])

    with TestClient(create_app(config=PinoConfig(), store=store)) as client:
        for language, heading, next_date in [
            ("en", "Events in Vilnius", "7 November"),
            ("lt", "Renginiai Vilniuje", "lapkričio 7 d."),
        ]:
            response = client.get(f"/{language}/vilnius")
            assert response.status_code == 200
            assert response.headers["content-language"] == language
            page = BeautifulSoup(response.text, "html.parser")
            assert page.html["lang"] == language
            assert page.h1.get_text() == heading
            assert page.select_one("link[rel=canonical]")["href"] == (
                f"https://pino.based.lt/{language}/vilnius"
            )
            assert {link["hreflang"] for link in page.select("link[rel=alternate]")} == {"lt", "en"}
            assert page.find("script") is None
            event_links = page.select(f'a[href="/event/{event.id}"]')
            assert len(event_links) == 1
            assert event_links[0].get_text() == title
            assert "A & B" in page.get_text()
            assert next_date in page.select_one("details").get_text()
            day_link = page.select_one('a[href^="/vilnius?"]')["href"]
            assert parse_qs(urlsplit(day_link).query) == {
                "date_from": ["2026-10-25"],
                "date_to": ["2026-10-25T23:59:59.999000+02:00"],
            }
        assert client.get("/fr/vilnius").status_code == 404


def test_legacy_filtered_lithuanian_city_links_redirect_to_browser(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    with TestClient(create_app(config=PinoConfig(), store=store)) as client:
        query = "category=music&category=art&q=gyva%20muzika&utm_source=share"
        redirect = client.get(f"/lt/vilnius?{query}", follow_redirects=False)
        assert redirect.status_code == 307
        assert redirect.headers["location"] == f"/vilnius?{query}"
        assert client.get("/lt/vilnius?utm_source=share").status_code == 200
        assert client.get(f"/en/vilnius?{query}", follow_redirects=False).status_code == 200
