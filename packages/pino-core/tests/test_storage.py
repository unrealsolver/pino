from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError

from pino_llm import LLMUsage

from pino_core import ChatMessage, DatabaseStore, MemoryEntry, Record, Refinement, SQLiteStore
from pino_core.storage import EventIdentityConflict


def test_database_store_normalizes_postgresql_url_to_psycopg(monkeypatch) -> None:
    created: list[tuple[object, bool, bool]] = []

    def fake_create_engine(url: object, *, future: bool, pool_pre_ping: bool) -> SimpleNamespace:
        created.append((url, future, pool_pre_ping))
        return SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))

    monkeypatch.setattr("pino_core.storage.create_engine", fake_create_engine)

    store = DatabaseStore("postgresql://pino:secret@example.test/pino")

    assert store.database_url.drivername == "postgresql+psycopg"
    assert created == [(store.database_url, True, True)]


def test_database_store_init_schema_uses_migrations_on_existing_engine(monkeypatch) -> None:
    engine = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    migration_calls: list[tuple[str, object]] = []
    monkeypatch.setattr(
        "pino_core.storage.create_engine",
        lambda url, *, future, pool_pre_ping: engine,
    )
    monkeypatch.setattr(
        "pino_core.db.upgrade_database",
        lambda database_url, *, engine: migration_calls.append((database_url, engine)),
    )
    store = DatabaseStore("postgresql://pino@example.test/pino")

    store.init_schema()

    assert migration_calls == [("postgresql+psycopg://pino@example.test/pino", engine)]


def test_in_memory_database_init_schema_migrates_same_engine() -> None:
    store = DatabaseStore("sqlite:///:memory:")

    store.init_schema()
    store.add_memory(MemoryEntry(content="Available after migration."))

    assert [item.content for item in store.list_memory()] == ["Available after migration."]


def test_postgresql_refinement_replacement_maintains_schedule_index(
    monkeypatch,
) -> None:
    executed: list[tuple[object, object]] = []
    commits: list[bool] = []

    class FakeSession:
        def __init__(self, engine: object) -> None:
            self.engine = engine
            self.bind = engine

        def __enter__(self) -> FakeSession:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def execute(self, statement: object, parameters: object = None):
            executed.append((statement, parameters))
            return SimpleNamespace(all=list)

        def scalar(self, statement: object) -> str:
            self.execute(statement)
            return "public-event"

        def commit(self) -> None:
            commits.append(True)

    monkeypatch.setattr("pino_core.storage.Session", FakeSession)
    store = object.__new__(DatabaseStore)
    store.engine = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    refinement = Refinement(
        record_id="record-1",
        content_kind="event",
        schedule={
            "version": 1,
            "timezone": "Europe/Vilnius",
            "kind": "recurrence",
            "frequency": "weekly",
            "from": "2026-06-01",
            "until": None,
            "rules": [{"weekdays": ["monday"], "start": "19:00", "end": "21:00"}],
        },
        refiner="test",
    )

    store.replace_refinements("record-1", [refinement])

    statements = [
        str(statement.compile(dialect=postgresql.dialect())) for statement, _parameters in executed
    ]
    assert len(statements) == 6
    assert statements[0].startswith("UPDATE records SET")
    assert executed[0][0].compile(dialect=postgresql.dialect()).params == {
        "refinement_ignored_at": None,
        "refinement_ignored_reason": None,
        "id_1": "record-1",
    }
    assert "FOR UPDATE OF refinements" in statements[1]
    assert statements[2].startswith("DELETE FROM refinements")
    assert statements[3].startswith("INSERT INTO refinements")
    assert statements[4].startswith("INSERT INTO refinement_schedule_index")
    assert "CAST(%(schedule_weekly_pattern)s AS INT4MULTIRANGE)" in statements[4]
    assert executed[4][1] == {
        "schedule_refinement_id": refinement.id,
        "schedule_timezone": "Europe/Vilnius",
        "schedule_weekly_pattern": "{[1140,1261)}",
    }
    assert statements[5].startswith("INSERT INTO public_events")
    assert commits == [True]


def test_postgresql_relevant_query_uses_weekly_candidate_filter(monkeypatch) -> None:
    executed: list[object] = []

    class TimezoneResult:
        def scalars(self) -> TimezoneResult:
            return self

        def __iter__(self):
            return iter(["Europe/Vilnius"])

    class FakeSession:
        def __init__(self, engine: object) -> None:
            self.engine = engine

        def __enter__(self) -> FakeSession:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def execute(self, statement: object):
            executed.append(statement)
            return TimezoneResult() if len(executed) == 1 else []

    monkeypatch.setattr("pino_core.storage.Session", FakeSession)
    store = object.__new__(DatabaseStore)
    store.engine = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    timezone_info = ZoneInfo("Europe/Vilnius")

    rows = store.list_relevant_refinements(
        window_start=datetime(2026, 6, 7, 23, 30, tzinfo=timezone_info),
        window_end=datetime(2026, 6, 8, 0, 30, tzinfo=timezone_info),
    )

    assert rows == []
    assert len(executed) == 2
    compiled = executed[1].compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert executed[1].get_execution_options()["yield_per"] == 200
    assert "LEFT OUTER JOIN refinement_schedule_index" in sql
    assert "refinement_schedule_index.refinement_id IS NULL" in sql
    assert "weekly_pattern && CAST(%(schedule_query_pattern_0)s AS INT4MULTIRANGE)" in sql
    assert compiled.params["schedule_query_timezone_0"] == "Europe/Vilnius"
    assert compiled.params["schedule_query_pattern_0"] == "{[0,31),[10050,10080)}"


def test_postgresql_event_query_compiles_city_filter(monkeypatch) -> None:
    executed: list[object] = []

    class TimezoneResult:
        def scalars(self) -> TimezoneResult:
            return self

        def __iter__(self):
            return iter(["Europe/Vilnius"])

    class FakeSession:
        def __init__(self, engine: object) -> None:
            self.engine = engine

        def __enter__(self) -> FakeSession:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def execute(self, statement: object):
            executed.append(statement)
            return TimezoneResult() if len(executed) == 1 else []

    monkeypatch.setattr("pino_core.storage.Session", FakeSession)
    store = object.__new__(DatabaseStore)
    store.engine = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
    timezone_info = ZoneInfo("Europe/Vilnius")

    rows = store.query_events(
        window_start=datetime(2026, 6, 7, 0, 0, tzinfo=timezone_info),
        window_end=datetime(2026, 6, 8, 0, 0, tzinfo=timezone_info),
        city_id="lt/vilnius",
        limit=1,
    )

    assert rows == []
    compiled = executed[1].compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert "refinements.city_id" in sql
    assert "lt/vilnius" in compiled.params.values()



def test_exact_schedule_filter_fills_pages_after_many_misses(monkeypatch) -> None:
    store = object.__new__(DatabaseStore)
    record = Record(kind="event", source="test", title="Weekly event", text="Weekly event")

    def refinement(weekday: str) -> Refinement:
        return Refinement(
            record_id=record.id,
            content_kind="event",
            schedule={
                "version": 1,
                "timezone": "Europe/Vilnius",
                "kind": "recurrence",
                "frequency": "weekly",
                "from": "2026-06-01",
                "until": "2026-06-30",
                "rules": [{"weekdays": [weekday], "start": "19:00", "end": None}],
            },
            refiner="test",
        )

    missed = refinement("wednesday")
    matching = refinement("tuesday")
    consumed = 0

    def candidates(**_kwargs: object):
        nonlocal consumed
        for candidate in [missed] * 225 + [matching]:
            consumed += 1
            yield record, candidate, candidate.id, None

    monkeypatch.setattr(store, "_iter_relevant_candidates", candidates)
    timezone_info = ZoneInfo("Europe/Vilnius")
    window_start = datetime(2026, 6, 9, 0, 0, tzinfo=timezone_info)
    window_end = datetime(2026, 6, 9, 23, 59, tzinfo=timezone_info)

    listed = store.list_relevant_refinements(
        window_start=window_start,
        window_end=window_end,
        limit=1,
        scan_limit=500,
    )

    result = store.query_events(
        window_start=window_start,
        window_end=window_end,
        limit=1,
        scan_limit=500,
    )

    assert [item.id for _record, item in listed] == [matching.id]
    assert [item.refinement.id for item in result] == [matching.id]
    assert consumed == 452


def test_active_memory_round_trip(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()

    store.add_memory(MemoryEntry(content="Boss prefers concise digests.", tags=["preference"]))

    memories = store.list_memory()
    assert len(memories) == 1
    assert memories[0].content == "Boss prefers concise digests."
    assert memories[0].tags == ["preference"]


def test_clear_chat_messages(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    store.add_chat_message(ChatMessage(role="user", content="hello"))
    store.add_chat_message(ChatMessage(role="assistant", content="hi"))

    deleted = store.clear_chat_messages()

    assert deleted == 2
    assert store.list_chat_messages() == []


def test_llm_usage_events_round_trip_and_summary(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()

    store.add_llm_usage_event(
        LLMUsage(
            provider="minimax",
            model="MiniMax-M3",
            operation="refinement.extract",
            input_tokens=1000,
            output_tokens=120,
            cached_input_tokens=700,
            duration_ms=1500,
        )
    )
    store.add_llm_usage_event(
        LLMUsage(
            provider="minimax",
            model="MiniMax-M3",
            operation="chat",
            input_tokens=300,
            output_tokens=80,
            cached_input_tokens=30,
            duration_ms=500,
        )
    )

    rows = store.list_llm_usage_events()
    assert [row.operation for row in rows] == ["chat", "refinement.extract"]
    assert rows[0].input_tokens == 300

    total = store.summarize_llm_usage()["total"]
    assert total.calls == 2
    assert total.input_tokens == 1300
    assert total.cached_input_tokens == 730
    assert total.uncached_input_tokens == 570
    assert total.output_tokens == 200
    assert total.duration_ms == 2000
    assert total.average_duration_ms == 1000

    by_operation = store.summarize_llm_usage(group_by="operation")
    assert by_operation["chat"].calls == 1
    assert by_operation["refinement.extract"].cached_input_tokens == 700


def test_add_record_skips_duplicate_fingerprint(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    record = Record(kind="note", source="test", title="Same", text="Same text")

    first = store.add_record(record)
    second = store.add_record(record.model_copy(update={"id": "different-id"}))

    assert first.inserted is True
    assert second.inserted is False
    assert len(store.list_records()) == 1


def test_duplicate_record_hydrates_missing_publication_time(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    record = Record(kind="note", source="test", title="Same", text="Same text")
    first = store.add_record(record)
    published_at = datetime(2026, 8, 17, 9, 30, tzinfo=timezone.utc)

    second = store.add_record(
        record.model_copy(update={"id": "different-id", "published_at": published_at})
    )

    assert second.inserted is False
    assert second.record.id == first.record.id
    assert store.get_record(first.record.id).published_at == published_at


def test_summarize_source_publications_uses_local_monday_weeks(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    for index, published_at in enumerate(
        [
            datetime(2026, 8, 16, 22, 30, tzinfo=timezone.utc),
            datetime(2026, 8, 23, 21, 30, tzinfo=timezone.utc),
        ]
    ):
        store.add_record(
            Record(
                kind="note",
                source="afisha",
                external_id=str(index),
                text=f"Post {index}",
                published_at=published_at,
            )
        )
    store.add_record(Record(kind="note", source="web", text="Unknown publication"))

    counts, unknown = store.summarize_source_publications(
        window_start=datetime(2026, 8, 16, 21, tzinfo=timezone.utc),
        window_end=datetime(2026, 8, 31, 21, tzinfo=timezone.utc),
        timezone_name="Europe/Vilnius",
    )

    assert counts == {
        ("afisha", date(2026, 8, 17)): 1,
        ("afisha", date(2026, 8, 24)): 1,
    }
    assert unknown == {"web": 1}


def test_refinement_round_trip_and_unrefined_records(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    inserted = store.add_record(Record(kind="event", source="test", title="A", text="A"))
    relevant_from = datetime(2026, 5, 23, 12, 0, tzinfo=timezone.utc)
    relevant_to = datetime(2026, 5, 23, 14, 0, tzinfo=timezone.utc)
    schedule = {
        "timezone": "Europe/Vilnius",
        "kind": "recurrence",
        "rules": [{"days": ["TU"], "start": "19:00", "end": None}],
        "exceptions": [],
    }

    assert [record.id for record in store.list_unrefined_records()] == [inserted.record.id]

    store.replace_refinements(
        inserted.record.id,
        [
            Refinement(
                record_id=inserted.record.id,
                content_kind="event",
                summary="A refined",
                relevant_from=relevant_from,
                relevant_to=relevant_to,
                schedule=schedule,
                location="Loftas",
                category_scores={"metal_music": 0.75},
                refiner="test",
            ),
        ],
    )

    assert store.list_unrefined_records() == []
    refinement = store.list_refinements(inserted.record.id)[0]
    assert refinement.summary == "A refined"
    assert refinement.relevant_from == datetime(2026, 5, 22, 21, 0, tzinfo=timezone.utc)
    assert refinement.relevant_to == datetime(2026, 5, 23, 20, 59, 59, 999999, tzinfo=timezone.utc)
    assert refinement.schedule == {
        "version": 1,
        "timezone": "Europe/Vilnius",
        "kind": "recurrence",
        "frequency": "weekly",
        "from": "2026-05-23",
        "until": "2026-05-23",
        "rules": [{"weekdays": ["tuesday"], "start": "19:00", "end": None}],
    }
    assert refinement.category_scores == {"metal_music": 0.75}
    assert store.get_record(inserted.record.id) == inserted.record
    assert store.get_record("missing") is None
    assert store.get_refinement(refinement.id) == refinement
    assert store.get_refinement("missing") is None


def test_refinement_datetimes_are_normalized_to_utc(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    inserted = store.add_record(Record(kind="event", source="test", title="A", text="A"))
    local_timezone = ZoneInfo("Europe/Vilnius")

    store.replace_refinements(
        inserted.record.id,
        [
            Refinement(
                record_id=inserted.record.id,
                content_kind="event",
                relevant_from=datetime(2026, 6, 10, 10, 0, tzinfo=local_timezone),
                relevant_to=datetime(2026, 6, 10, 12, 0, tzinfo=local_timezone),
                refiner="test",
            ),
        ],
    )

    refinement = store.list_refinements(inserted.record.id)[0]
    assert refinement.relevant_from == datetime(2026, 6, 10, 7, 0, tzinfo=timezone.utc)
    assert refinement.relevant_to == datetime(2026, 6, 10, 9, 0, tzinfo=timezone.utc)


def test_refinement_status_is_derived_from_left_join(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    refined = store.add_record(Record(kind="event", source="test", title="Refined", text="A"))
    unrefined = store.add_record(Record(kind="event", source="test", title="Unrefined", text="B"))
    store.replace_refinements(
        refined.record.id,
        [Refinement(record_id=refined.record.id, content_kind="event", refiner="test")],
    )

    rows = store.list_records_with_refinement_status()

    by_id = {row.record.id: row for row in rows}
    assert by_id[refined.record.id].is_refined is True
    assert len(by_id[refined.record.id].refinements) == 1
    assert by_id[unrefined.record.id].is_refined is False
    assert by_id[unrefined.record.id].refinements == []
    assert store.count_unrefined_records() == 1
    assert store.count_unrefined_records(record_ids=[refined.record.id, unrefined.record.id]) == 1
    assert store.count_unrefined_records(record_ids=[refined.record.id]) == 0
    assert store.count_unrefined_records(record_ids=[]) == 0


def test_list_relevant_refinements_filters_by_overlap_and_kind(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    window_start = datetime(2026, 5, 21, 0, 0, tzinfo=timezone.utc)
    window_end = datetime(2026, 5, 28, 0, 0, tzinfo=timezone.utc)

    past = store.add_record(Record(kind="event", source="test", title="Past", text="Past event"))
    current = store.add_record(
        Record(kind="event", source="test", title="Current", text="Current event")
    )
    future = store.add_record(
        Record(kind="event", source="test", title="Future", text="Future event")
    )
    past_point = store.add_record(
        Record(kind="event", source="test", title="Past point", text="Past point event")
    )
    future_point = store.add_record(
        Record(kind="event", source="test", title="Future point", text="Future point event")
    )
    ad = store.add_record(Record(kind="note", source="test", title="Ad", text="Advertisement"))
    undated = store.add_record(Record(kind="note", source="test", title="Undated", text="Note"))
    store.replace_refinements(
        past.record.id,
        [
            Refinement(
                record_id=past.record.id,
                content_kind="event",
                relevant_from=datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc),
                relevant_to=datetime(2026, 5, 1, 13, 0, tzinfo=timezone.utc),
                refiner="test",
            ),
        ],
    )
    store.replace_refinements(
        current.record.id,
        [
            Refinement(
                record_id=current.record.id,
                content_kind="event",
                relevant_from=datetime(2026, 5, 20, 12, 0, tzinfo=timezone.utc),
                relevant_to=datetime(2026, 5, 21, 13, 0, tzinfo=timezone.utc),
                refiner="test",
            ),
        ],
    )
    store.replace_refinements(
        future.record.id,
        [
            Refinement(
                record_id=future.record.id,
                content_kind="event",
                relevant_from=datetime(2026, 5, 22, 12, 0, tzinfo=timezone.utc),
                relevant_to=datetime(2026, 5, 22, 13, 0, tzinfo=timezone.utc),
                refiner="test",
            ),
        ],
    )
    store.replace_refinements(
        past_point.record.id,
        [
            Refinement(
                record_id=past_point.record.id,
                content_kind="event",
                relevant_from=datetime(2026, 3, 13, 17, 0, tzinfo=timezone.utc),
                relevant_to=None,
                refiner="test",
            ),
        ],
    )
    store.replace_refinements(
        future_point.record.id,
        [
            Refinement(
                record_id=future_point.record.id,
                content_kind="event",
                relevant_from=datetime(2026, 5, 23, 17, 0, tzinfo=timezone.utc),
                relevant_to=None,
                refiner="test",
            ),
        ],
    )
    store.replace_refinements(
        ad.record.id,
        [
            Refinement(
                record_id=ad.record.id,
                content_kind="advertisement",
                relevant_from=datetime(2026, 5, 22, 12, 0, tzinfo=timezone.utc),
                refiner="test",
            ),
        ],
    )
    store.replace_refinements(
        undated.record.id,
        [Refinement(record_id=undated.record.id, content_kind="event", refiner="test")],
    )

    rows = store.list_relevant_refinements(window_start=window_start, window_end=window_end)

    assert [record.id for record, _refinement in rows] == [
        current.record.id,
        future.record.id,
        future_point.record.id,
    ]


def test_query_events_filters_by_category_score_and_text(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    matching = store.add_record(
        Record(kind="event", source="test", title="Synth workshop", text="Hands-on synth jam")
    )
    wrong_category = store.add_record(
        Record(kind="event", source="test", title="Metal show", text="Concert")
    )
    weak_score = store.add_record(
        Record(kind="event", source="test", title="Synth lecture", text="Lecture")
    )
    store.replace_refinements(
        matching.record.id,
        [
            Refinement(
                record_id=matching.record.id,
                content_kind="event",
                summary="Open synth jam",
                relevant_from=datetime(2026, 5, 23, 12, 0, tzinfo=timezone.utc),
                category_scores={"electronic_music": 0.9, "workshop": 0.4},
                refiner="test",
            ),
        ],
    )
    store.replace_refinements(
        wrong_category.record.id,
        [
            Refinement(
                record_id=wrong_category.record.id,
                content_kind="event",
                summary="Metal concert",
                relevant_from=datetime(2026, 5, 23, 13, 0, tzinfo=timezone.utc),
                category_scores={"metal_music": 0.9},
                refiner="test",
            ),
        ],
    )
    store.replace_refinements(
        weak_score.record.id,
        [
            Refinement(
                record_id=weak_score.record.id,
                content_kind="event",
                summary="Synth talk",
                relevant_from=datetime(2026, 5, 23, 14, 0, tzinfo=timezone.utc),
                category_scores={"electronic_music": 0.2},
                refiner="test",
            ),
        ],
    )

    rows = store.query_events(
        window_start=datetime(2026, 5, 23, 0, 0, tzinfo=timezone.utc),
        window_end=datetime(2026, 5, 24, 0, 0, tzinfo=timezone.utc),
        categories=["electronic_music"],
        min_score=0.8,
        text_query="jam",
    )

    assert [(row.record.id, row.score) for row in rows] == [(matching.record.id, 0.9)]


def test_source_cursor_round_trip(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()

    assert store.get_source_cursor("telegram") is None

    store.set_source_cursor("telegram", "42")
    assert store.get_source_cursor("telegram") == "42"

    store.set_source_cursor("telegram", "43")
    assert store.get_source_cursor("telegram") == "43"


def test_refinement_city_round_trip_change_and_clear(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    inserted = store.add_record(Record(kind="event", source="test", title="A", text="A"))

    store.replace_refinements(
        inserted.record.id,
        [Refinement(record_id=inserted.record.id, city_id="lt/vilnius", refiner="test")],
    )
    assert store.list_refinements(inserted.record.id)[0].city_id == "lt/vilnius"

    store.replace_refinements(
        inserted.record.id,
        [Refinement(record_id=inserted.record.id, city_id=None, refiner="test")],
    )
    assert store.list_refinements(inserted.record.id)[0].city_id is None

    store.replace_refinements(
        inserted.record.id,
        [Refinement(record_id=inserted.record.id, city_id="lt/vilnius", refiner="test")],
    )
    store.replace_refinements(
        inserted.record.id,
        [Refinement(record_id=inserted.record.id, city_id="fixture/other", refiner="test")],
    )
    assert store.list_refinements(inserted.record.id)[0].city_id == "fixture/other"


def test_refinement_replacement_is_atomic_when_city_rows_fail(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    inserted = store.add_record(Record(kind="event", source="test", title="A", text="A"))
    store.replace_refinements(
        inserted.record.id,
        [
            Refinement(
                record_id=inserted.record.id,
                summary="Original",
                city_id="lt/vilnius",
                refiner="test",
            )
        ],
    )

    with pytest.raises(IntegrityError):
        store.replace_refinements(
            inserted.record.id,
            [
                Refinement(
                    record_id=inserted.record.id,
                    item_index=0,
                    summary="Replacement",
                    city_id="fixture/other",
                    refiner="test",
                ),
                Refinement(
                    record_id=inserted.record.id,
                    item_index=0,
                    summary="Duplicate",
                    city_id="fixture/other",
                    refiner="test",
                ),
            ],
        )

    refinement = store.list_refinements(inserted.record.id)[0]
    assert refinement.summary == "Original"
    assert refinement.city_id == "lt/vilnius"


def test_readable_event_urls_survive_short_id_collision(tmp_path: Path, monkeypatch) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    ids = ("69d64fef-b399-4936-80c9-e6a600b42450", "69d64fef-b300-4000-8000-000000000001")
    generated = iter(ids)
    monkeypatch.setattr("pino_core.storage.new_id", lambda: next(generated))
    suffixes = iter(("ab12cd", "ab12cd", "ab12cd", "ef34gh"))
    monkeypatch.setattr("pino_core.storage._new_short_event_id", lambda: next(suffixes))
    for text in ("First listing", "Second listing"):
        record = store.add_record(Record(kind="event", source="test", text=text)).record
        store.replace_refinements(
            record.id,
            [Refinement(record_id=record.id, content_kind="event", short_title="Energy exhibition", refiner="test")],
        )

    assert store.get_event("energy-exhibition-ab12cd").event_id == ids[0]
    assert store.get_event("energy-exhibition-ef34gh").event_id == ids[1]


def test_public_ids_follow_matches_across_reordered_replacements(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    record = store.add_record(Record(kind="event", source="test", text="Two gigs")).record
    occurrences = [{"start": "2026-06-10T18:00"}, {"start": "2026-06-11T18:00"}]
    schedule = {
        "version": 1, "kind": "occurrences", "timezone": "Europe/Vilnius",
        "occurrences": occurrences,
    }

    def candidate(summary, index, dates=schedule):
        return Refinement(
            record_id=record.id, item_index=index, content_kind="event", summary=summary,
            schedule=dates, refiner="test",
        )

    first, second = candidate("Synth jam", 0), candidate("Choir", 1)
    store.replace_refinements(record.id, [first, second])
    first_public = store.get_event(first.id, by_refinement=True)
    second_public = store.get_event(second.id, by_refinement=True)
    assert first_public and second_public
    assert len({first_public.event_id, second_public.event_id, first.id, second.id}) == 4

    refreshed_first = candidate(" SYNTH  jam ", 1, {**schedule, "occurrences": occurrences[::-1]})
    refreshed_second = candidate("Choir", 0)
    assert not store.replace_refinements(record.id, [refreshed_second], initial_only=True)
    store.replace_refinements(record.id, [refreshed_second, refreshed_first])
    assert store.get_event(first_public.event_id).refinement == refreshed_first
    assert store.get_event(second_public.event_id).refinement == refreshed_second
    assert store.get_refinement(first.id) is None

    for rejected in ([], [candidate("Synth jam", 0), candidate("Synth jam", 1)]):
        with pytest.raises(EventIdentityConflict, match="requires event identity approval"):
            store.replace_refinements(record.id, rejected)
        assert store.get_event(first_public.event_id).refinement == refreshed_first
        assert store.get_event(second_public.event_id).refinement == refreshed_second


def test_query_events_filters_city_before_scan_limit(tmp_path: Path) -> None:
    store = SQLiteStore(tmp_path / "pino.sqlite")
    store.init_schema()
    other = store.add_record(Record(kind="event", source="test", title="Other", text="Other"))
    selected = store.add_record(Record(kind="event", source="test", title="Selected", text="Selected"))
    store.replace_refinements(
        other.record.id,
        [
            Refinement(
                record_id=other.record.id,
                content_kind="event",
                relevant_from=datetime(2026, 6, 10, 9, 0, tzinfo=timezone.utc),
                city_id="fixture/other",
                refiner="test",
            )
        ],
    )
    store.replace_refinements(
        selected.record.id,
        [
            Refinement(
                record_id=selected.record.id,
                content_kind="event",
                relevant_from=datetime(2026, 6, 10, 10, 0, tzinfo=timezone.utc),
                city_id="lt/vilnius",
                refiner="test",
            )
        ],
    )
    window_start = datetime(2026, 6, 10, 0, 0, tzinfo=timezone.utc)
    window_end = datetime(2026, 6, 11, 0, 0, tzinfo=timezone.utc)

    unscoped = store.query_events(
        window_start=window_start,
        window_end=window_end,
        limit=1,
        scan_limit=1,
    )
    scoped = store.query_events(
        window_start=window_start,
        window_end=window_end,
        city_id="lt/vilnius",
        limit=1,
        scan_limit=1,
    )

    assert [row.record.id for row in unscoped] == [other.record.id]
    assert [row.record.id for row in scoped] == [selected.record.id]
    assert scoped[0].refinement.city_id == "lt/vilnius"
