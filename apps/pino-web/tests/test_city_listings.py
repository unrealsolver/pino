from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from pino_core.config import PinoConfig
from pino_core.models import Record, RecordImage, Refinement
from pino_core.storage import SQLiteStore
from pino_web.app import create_app


def test_release_version_is_shared_by_the_api_and_ssr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = tmp_path / "release"
    release.mkdir()
    monkeypatch.setattr("pino_web.version.__file__", str(release / "pino_web" / "version.py"))
    store = SQLiteStore(tmp_path / "pino.sqlite")

    with TestClient(create_app(config=PinoConfig(), store=store)) as client:
        assert client.get("/api/version").json() == {"version": "dev"}

    manifest = release / "release.json"
    manifest.write_text('{"version":"v1.2.3","commit":"private-to-the-manifest"}', encoding="utf-8")
    with TestClient(create_app(config=PinoConfig(), store=store)) as client:
        assert client.get("/api/version").json() == {"version": "v1.2.3"}
        for path in ("/en/vilnius", "/event/missing"):
            page = BeautifulSoup(client.get(path).text, "html.parser")
            assert page.select_one('meta[name="pino-version"]')["content"] == "v1.2.3"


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
        short_title="Muzika Vilniuje",
        location="A & B",
        schedule={
            "version": 1,
            "timezone": "Europe/Vilnius",
            "kind": "occurrences",
            "occurrences": [
                {"start": "2026-10-25T18:00", "end": "2026-10-25T02:00"},
                {"start": "2026-11-07T19:00"},
            ],
        },
        refiner="test",
    )
    store.replace_refinements(record.id, [event])
    publication = store.get_event(event.id, by_refinement=True)
    assert publication is not None
    assert publication.url_key is not None
    event_path = f"/event/{publication.url_key}"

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
            assert page.select_one('a[href="/app"]') is not None
            assert page.select_one("link[rel=canonical]")["href"] == (
                f"https://pino.based.lt/{language}/vilnius"
            )
            assert {link["hreflang"] for link in page.select("link[rel=alternate]")} == {"lt", "en"}
            assert page.find("script") is None
            event_links = page.select(f'a[href="{event_path}"]')
            assert len(event_links) == 1
            assert event_links[0].get_text() == title
            assert "A & B" in page.get_text()
            assert next_date in page.select_one("details").get_text()
            day_link = page.select_one('a[href^="/app?"]')["href"]
            assert parse_qs(urlsplit(day_link).query) == {
                "date_from": ["2026-10-25"],
                "date_to": ["2026-10-25T23:59:59.999000+02:00"],
            }
        assert client.get("/fr/vilnius").status_code == 404
        detail = client.get(event_path)
        assert detail.status_code == 200
        detail_page = BeautifulSoup(detail.text, "html.parser")
        assert detail_page.select_one('meta[name="pino-version"]')["content"] == (
            client.get("/api/version").json()["version"]
        )
        assert "25 October 2026 · 18:00 – 26 October 2026 · 02:00" in detail.text
        assert "7 November 2026" in detail.text
        assert BeautifulSoup(detail.text, "html.parser").find("script") is None

        for path in ("/lt/vilnius", "/en/vilnius", event_path):
            production = client.get(f"https://pino.based.lt{path}")
            scripts = BeautifulSoup(production.text, "html.parser").select("head script")
            assert len(scripts) == 1
            assert scripts[0]["src"] == "https://analytics.based.lt/js/script.js"
            assert scripts[0]["data-domain"] == "pino.based.lt"
            assert scripts[0]["data-api"] == "https://analytics.based.lt/api/event"
            assert scripts[0].has_attr("defer")
        missing = client.get("https://pino.based.lt/event/unknown")
        assert missing.status_code == 404
        assert BeautifulSoup(missing.text, "html.parser").find("script") is None


def test_legacy_filtered_lithuanian_city_links_redirect_to_browser(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    with TestClient(create_app(config=PinoConfig(), store=store)) as client:
        query = "category=music&category=art&q=gyva%20muzika&utm_source=share"
        redirect = client.get(f"/lt/vilnius?{query}", follow_redirects=False)
        assert redirect.status_code == 307
        assert redirect.headers["location"] == f"/app?{query}"
        assert client.get("/lt/vilnius?utm_source=share").status_code == 200
        assert client.get(f"/en/vilnius?{query}", follow_redirects=False).status_code == 200


def test_city_entry_redirects_and_sitemap(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    with TestClient(create_app(config=PinoConfig(), store=store)) as client:
        for path, target in [
            ("/", "/app"),
            ("/?utm_source=share", "/app?utm_source=share"),
            ("/vilnius?utm_source=share", "/app?utm_source=share"),
            ("/vilnius/", "/app"),
            ("/lt?utm_source=share", "/lt/vilnius?utm_source=share"),
            ("/en", "/en/vilnius"),
            ("/?category=music&category=art", "/app?category=music&category=art"),
        ]:
            response = client.get(path, follow_redirects=False)
            assert response.status_code == (308 if target.startswith("/app") else 307)
            assert response.headers["location"] == target
        assert client.head("/", follow_redirects=False).headers["location"] == "/app"

        sitemap = client.get("/sitemap.xml")
        assert sitemap.headers["content-type"] == "application/xml"
        assert [node.text for node in ElementTree.fromstring(sitemap.content).findall(".//{*}loc")] == [
            "https://pino.based.lt/lt/vilnius",
            "https://pino.based.lt/en/vilnius",
        ]
        assert "Sitemap: https://pino.based.lt/sitemap.xml" in client.get("/robots.txt").text


def test_public_detail_renders_past_schedule_and_poster(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    poster = "a" * 64 + ".webp"
    record = store.add_record(
        Record(
            kind="event",
            title="Exhibition",
            text="<script>original listing</script>",
            source="museum",
            url="javascript:alert(1)",
            images=[RecordImage(path=poster, source_url="https://example.com/cover.jpg")],
        )
    ).record
    event = Refinement(
        record_id=record.id,
        content_kind="event",
        location="Gallery",
        summary="Exhibition",
        short_title="Gallery Exhibition",
        schedule={
            "version": 1,
            "timezone": "Europe/Vilnius",
            "kind": "recurrence",
            "frequency": "weekly",
            "from": "2025-01-01",
            "until": "2025-01-31",
            "rules": [{"weekdays": ["saturday"], "start": "12:00", "end": "16:00"}],
        },
        refiner="test",
    )
    store.replace_refinements(record.id, [event])
    publication = store.get_event(event.id, by_refinement=True)
    assert publication is not None
    assert publication.url_key and publication.url_key.startswith("gallery-exhibition-")
    event_path = f"/event/{publication.url_key}"

    with TestClient(create_app(config=PinoConfig(), store=store)) as client:
        legacy = client.get(f"/event/{publication.event_id}?utm_source=share", follow_redirects=False)
        assert legacy.status_code == 308
        assert legacy.headers["location"] == f"{event_path}?utm_source=share"
        response = client.get(event_path, headers={"host": "other.example"})
        assert response.status_code == 200
        page = BeautifulSoup(response.text, "html.parser")
        assert page.h1.get_text() == "Exhibition"
        short_id = publication.url_key.rsplit("-", 1)[-1]
        assert [code.get_text() for code in page.find_all("code")] == [short_id, publication.event_id]
        assert "Short title · Gallery Exhibition" in page.get_text()
        assert page.select_one('a[href="/app"]').get_text() == "Browse all events"
        assert "Saturday · 12:00–16:00" in page.get_text()
        assert "2025-01-31" in page.get_text()
        assert page.select_one("link[rel=canonical]")["href"] == (
            f"https://pino.based.lt{event_path}"
        )
        assert page.img["src"] == f"/media/{poster}"
        assert page.select_one('meta[property="og:image"]')["content"] == (
            f"https://pino.based.lt/media/{poster}"
        )
        assert page.select_one("p.original").get_text() == record.text
        assert page.find("script") is None
        assert "javascript:" not in response.text

        updated = Refinement.model_validate({
            **event.model_dump(exclude={"id"}), "category_scores": {"art": 0.9},
            "short_title": "Museum Gallery",
        })
        store.replace_refinements(record.id, [updated])
        assert client.get(event_path, follow_redirects=False).status_code == 200
        assert client.get(f"/api/events/{publication.url_key}").json()["event_path"] == event_path
        assert client.get(f"/event/wrong-{publication.url_key.rsplit('-', 1)[-1]}").status_code == 404
        detail = client.get(f"/api/events/{publication.event_id}").json()
        assert detail["short_id"] == short_id
        assert detail["event_id"] == publication.event_id
        assert detail["refinement_id"] == updated.id
        missing = client.get("/event/unknown")
        assert missing.status_code == 404
        assert "Event not found" in missing.text
