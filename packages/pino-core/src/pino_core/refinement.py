from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal
from zoneinfo import ZoneInfo

from pino_llm import LLMClient, LLMConfig, LLMMessage

from pino_core.cities import list_cities, normalize_city_id
from pino_core.config import RefinementConfig
from pino_core.dates import DEFAULT_SOURCE_TIMEZONE
from pino_core.models import QC_REJECTED_REFINER as QC_REJECTED_REFINER
from pino_core.models import Record, Refinement, RefinementIgnoreReason
from pino_core.quality import QCReport, RefinementQC, no_refinement_qc
from pino_core.storage import DatabaseStore


@dataclass(frozen=True)
class RefinementRunResult:
    requested: int
    refined: int
    items: int
    skipped: int
    ignored: int = 0


@dataclass(frozen=True)
class RefinementDebugResult:
    record: Record
    messages: list[LLMMessage]
    raw_response: str
    reasoning: str | None
    parsed_response: dict[str, Any]
    refinements: list[Refinement]
    qc: QCReport = QCReport()
    error: str | None = None
    model_declined: bool = False


@dataclass(frozen=True)
class RefinementProgress:
    status: Literal["selected", "refining", "refined", "skipped", "ignored"]
    total: int
    index: int | None = None
    record: Record | None = None
    refinements: list[Refinement] | None = None
    qc: QCReport | None = None
    reason: str | None = None


class RefinementResponseError(RuntimeError):
    """Raised when the model does not return a usable refinement item."""


class TextReprocessRejected(RefinementResponseError):
    """The candidate is ineligible for this text refresh."""


_CONTENT_KINDS = {"event", "advertisement", "announcement", "non_event", "unknown"}


class RefinementService:
    """Extract reusable normalized items from captured records."""

    def __init__(
        self,
        store: DatabaseStore,
        client: LLMClient,
        config: RefinementConfig,
        quality_check: RefinementQC = no_refinement_qc,
        model: str = "echo:default",
    ) -> None:
        self.store = store
        self.client = client
        self.config = config
        self.quality_check = quality_check
        self.model = model
        self._static_system_prompt = render_refinement_system_prompt(config)

    def refine_pending(
        self,
        limit: int | None = None,
        *,
        on_progress: Callable[[RefinementProgress], None] | None = None,
    ) -> RefinementRunResult:
        self.store.init_schema()
        records = self.store.list_unrefined_records(limit=limit or self.config.batch_size)
        total = len(records)
        _emit_progress(on_progress, RefinementProgress(status="selected", total=total))
        refined = 0
        item_count = 0
        skipped = 0
        ignored = 0

        for index, record in enumerate(records, start=1):
            _emit_progress(
                on_progress,
                RefinementProgress(status="refining", total=total, index=index, record=record),
            )
            result = self.debug_refine_record(record)
            if result.error is not None:
                ignore_reason = _ignore_reason(result)
                if ignore_reason is not None and self.store.ignore_refinement(
                    record.id, ignore_reason
                ):
                    ignored += 1
                    _emit_progress(
                        on_progress,
                        RefinementProgress(
                            status="ignored",
                            total=total,
                            index=index,
                            record=record,
                            qc=result.qc,
                            reason=ignore_reason,
                        ),
                    )
                    continue
                skipped += 1
                _emit_progress(
                    on_progress,
                    RefinementProgress(
                        status="skipped",
                        total=total,
                        index=index,
                        record=record,
                        qc=result.qc,
                        reason=result.error,
                    ),
                )
                continue
            refinements = result.refinements
            if not self.store.replace_refinements(record.id, refinements, initial_only=True):
                skipped += 1
                _emit_progress(
                    on_progress,
                    RefinementProgress(
                        status="skipped", total=total, index=index,
                        record=record, reason="already refined",
                    ),
                )
                continue
            refined += 1
            item_count += len(refinements)
            _emit_progress(
                on_progress,
                RefinementProgress(
                    status="refined",
                    total=total,
                    index=index,
                    record=record,
                    refinements=refinements,
                    qc=result.qc,
                ),
            )

        return RefinementRunResult(
            requested=total,
            refined=refined,
            items=item_count,
            skipped=skipped,
            ignored=ignored,
        )

    def refine_record(self, record: Record) -> list[Refinement]:
        result = self.debug_refine_record(record)
        if result.error is not None:
            raise RefinementResponseError(result.error)
        return result.refinements

    def reprocess_event_text(
        self, record: Record, published: Refinement, *, fields: set[str]
    ) -> dict[str, str]:
        if not fields or not fields <= {"summary", "short_title"}:
            raise ValueError("choose summary, short_title, or both")
        siblings = self.store.list_refinements(record.id)
        if len(siblings) != 1 or siblings[0].id != published.id:
            raise TextReprocessRejected("source record does not resolve to one published item")

        result = self.debug_refine_record(record)
        title_only = fields == {"short_title"}
        if result.error and not (title_only and result.qc.has_errors):
            if _ignore_reason(result) is not None:
                raise TextReprocessRejected(result.error)
            raise RefinementResponseError(result.error)
        if len(result.refinements) != 1:
            raise TextReprocessRejected("expected one event candidate")
        candidate = result.refinements[0]
        if candidate.content_kind != "event":
            raise TextReprocessRejected(f"expected an event candidate, got {candidate.content_kind}")
        if not title_only:
            _check_published_event_facts(published, candidate)
        updates: dict[str, str] = {}
        for field in sorted(fields):
            value = getattr(candidate, field)
            if not value:
                raise TextReprocessRejected(f"candidate lacks a valid {field}")
            updates[field] = value
        if title_only:
            published_text = " ".join(filter(None, (published.summary, record.title)))
            if not _title_words(updates["short_title"]) & _title_words(published_text):
                raise TextReprocessRejected("short title shares no identifying words with the published event")
        if not self.store.update_event_text(published, fields=fields, updates=updates):
            raise RefinementResponseError("publication changed during refinement")
        return updates

    def debug_refine_record(self, record: Record) -> RefinementDebugResult:
        messages = self._record_messages(record)
        raw_response = self.client.complete(messages, operation="refinement.extract")
        data = _parse_json_object(raw_response)
        refinements: list[Refinement] = []
        qc = QCReport()
        error = _response_error(data)
        model_declined = error is not None and _explicit_model_decline(data)
        if error is None:
            if _is_refinement_item(data):
                refinements = [self._build_refinement(record, data)]
                qc = self.quality_check(record, refinements[0])
                if qc.has_errors:
                    message = qc.schedule.message if qc.schedule is not None else None
                    error = f"schedule QC error: {message or 'quality check failed'}"
            else:
                error = "refinement response is missing an item"
        return RefinementDebugResult(
            record=record,
            messages=messages,
            raw_response=raw_response,
            reasoning=_client_reasoning(self.client),
            parsed_response=data,
            refinements=refinements,
            qc=qc,
            error=error,
            model_declined=model_declined,
        )

    def _build_refinement(
        self,
        record: Record,
        raw_item: dict[str, Any],
    ) -> Refinement:
        content_kind = _content_kind(raw_item.get("content_kind"))
        short_title = _optional_string(raw_item.get("short_title"))
        words = short_title.split() if short_title and content_kind == "event" else []
        return Refinement(
            record_id=record.id,
            item_index=0,
            schema_version=self.config.schema_version,
            taxonomy_version=self.config.taxonomy_version,
            content_kind=content_kind,
            summary=_optional_string(raw_item.get("summary")),
            short_title=" ".join(words) if 2 <= len(words) <= 3 else None,
            schedule=_optional_schedule(raw_item.get("schedule")),
            location=_optional_string(raw_item.get("location")),
            city_id=normalize_city_id(raw_item.get("city_id")),
            category_scores=_category_scores(raw_item.get("category_scores"), self.config),
            refiner=f"llm:{self.model}",
            debug={"raw": raw_item},
        )

    def _system_prompt(self) -> str:
        return self._static_system_prompt

    def _record_prompt(self, record: Record) -> str:
        record_payload = {
            "publication_date": _publication_date(record),
            "kind": record.kind,
            "source": record.source,
            "title": record.title,
            "text": record.text,
            "url": record.url,
        }
        semantic_payload = _semantic_record_payload(record.payload)
        if semantic_payload:
            record_payload["payload"] = semantic_payload
        return json.dumps(_drop_empty_values(record_payload), ensure_ascii=False, indent=2)

    def _record_messages(self, record: Record) -> list[LLMMessage]:
        return [
            LLMMessage(role="system", content=self._system_prompt()),
            LLMMessage(role="user", content=self._record_prompt(record)),
        ]


def render_refinement_system_prompt(config: RefinementConfig) -> str:
    categories = "\n".join(
        f"- {category.name}: {category.description}" for category in config.categories
    )
    supported_cities = "\n".join(
        f"- {city.id}: {city.name} ({city.country_code}, {city.timezone})"
        for city in list_cities()
    )
    return (
        "You refine captured source records into reusable normalized items.\n"
        "Do not personalize output for one user's goals. Evaluate multilingual text.\n"
        "Write the summary in concise, plain English regardless of the source language. "
        "Keep proper names in their original form unless they have an established English name. "
        "Summarize only facts supported by the source.\n"
        "For events, write a short_title of two or three words suitable for a readable URL slug. "
        "Use the most distinctive name or activity. Omit dates and promotional wording. "
        "For other items, use null.\n"
        "Return strict JSON only. No markdown, no prose outside JSON.\n"
        'Return exactly one normalized item object. If one reliable item cannot be produced, return only {"error": "short reason"}. A non-event is still a valid item, not an error.\n'
        "Event and schedule rules; apply them in order:\n"
        "1. The input must describe one coherent item. If it contains genuinely different events that require splitting, return the error object. If the source is not an event, use the appropriate non-event content_kind and schedule null. An event is one coherent activity or program that occurs at one or more times. Prefer one item with a recurrence schedule for repeated instances of the same event. A single program may have several explicitly timed sessions; represent each session separately within its schedule.\n"
        "2. schedule is the only output field for event timing. Do not turn a publication timestamp, a bare time, a contextual date, or a non-event validity or availability period into an event occurrence. If the source provides enough evidence to determine event dates or a repeated pattern, schedule MUST be non-null.\n"
        "3. Use schedule kind occurrences for one or more explicitly stated finite dates without a recurring pattern, and recurrence for a stated weekly pattern. Each explicitly stated session start is a separate occurrence. A later session start is not an end time for an earlier session.\n"
        "4. Recurrence requires an explicitly repeated weekly pattern. A weekday attached to one explicit date is descriptive and does not imply recurrence. Do not approximate a non-weekly pattern, such as a monthly or irregular pattern, as weekly recurrence; use its explicit occurrences when available, otherwise use schedule null.\n"
        "5. When a weekly pattern and explicit dates are both stated, use recurrence; the earliest and latest listed dates establish from and until unless the source explicitly states a broader active period. Recurrence from and until are inclusive boundaries of that stated period, not necessarily occurrence dates. Derive duration-based boundaries by calendar addition from the stated start. Treat a named period as a boundary only when the source explicitly names it; never infer one from the activity, venue, or seasonality.\n"
        "6. A time without a date or recurring pattern is insufficient for a schedule. Never use publication_date itself as the event occurrence date. When publication_date is present, it is the authoritative date anchor: an omitted year equals publication_date's year unless an explicit year or relative expression necessarily crosses a year boundary. Never choose a year from the model's current date, external knowledge, the URL, or weekday/date agreement, and never change a year merely to make a weekday match.\n"
        "7. Preserve every explicitly stated day, month, start time, and schedule claim. Copy only the weekdays explicitly belonging to a recurring pattern. Never invent an end time; derive one only from an explicit end or duration. Do not calculate, verify, or correct weekdays from date lists; preserve source dates, weekdays, and recurrence claims as written.\n"
        "8. Use only the fields for the selected schedule kind; do not mix occurrences and recurrence fields. Schedule occurrence datetimes and recurrence times are local to the schedule timezone and do not include UTC offsets.\n"
        "Before returning, verify event grouping; that every schedule is supported by event timing rather than contextual availability; that each explicit session start was preserved; that recurrence is explicit, weekly, and uses only stated weekdays and boundaries; that omitted years follow publication_date; that no date or end time was invented; and that the response is valid JSON with escaped strings and no duplicate keys.\n"
        "Use only configured category keys with positive evidence and scores from 0 to 1; omit zero-score categories.\n\n"
        "Categories:\n"
        f"{categories}\n\n"
        "City assignment:\n"
        "- Select city_id only from the supported cities list when the event itself is clearly located in that city.\n"
        "- Input payload location_scopes is the configured source geography context. Use it as guidance, not a fixed assignment; you may choose a different supported city when the event warrants it.\n"
        "- Use null when no supported city clearly applies, including online, country-wide, worldwide, or unknown locations. Never invent a city id.\n"
        "Supported cities:\n"
        f"{supported_cities}\n\n"
        "Normalized item JSON object shape:\n"
        "{\n"
        '  "content_kind": "event|advertisement|announcement|non_event|unknown",\n'
        '  "summary": "concise plain-English summary",\n'
        '  "short_title": "two or three words, or null",\n'
        '  "schedule": null | {\n'
        '    "version": 1,\n'
        '    "timezone": "IANA timezone, e.g. Europe/Vilnius",\n'
        '    "kind": "occurrences",\n'
        '    "occurrences": [{"start": "local YYYY-MM-DDTHH:MM", "end": "local YYYY-MM-DDTHH:MM or null"}]\n'
        "  } | {\n"
        '    "version": 1,\n'
        '    "timezone": "IANA timezone, e.g. Europe/Vilnius",\n'
        '    "kind": "recurrence",\n'
        '    "frequency": "weekly",\n'
        '    "from": "inclusive local YYYY-MM-DD",\n'
        '    "until": "inclusive local YYYY-MM-DD or null",\n'
        '    "rules": [{"weekdays": ["monday|tuesday|wednesday|thursday|friday|saturday|sunday"], "start": "HH:MM", "end": "HH:MM or null"}]\n'
        "  },\n"
        '  "location": "venue or useful human-readable place, or null",\n'
        '  "city_id": "supported city id or null",\n'
        '  "category_scores": {"category_name": 0.0}\n'
        "}\n"
        "Error JSON object shape:\n"
        '{"error": "short reason"}'
    )


_REFINEMENT_PAYLOAD_KEYS = {
    "date",
    "display_time",
    "location",
    "location_scopes",
    "source_date",
    "source_time",
    "timezone",
}


def _publication_date(record: Record) -> str | None:
    if record.published_at is None:
        return None
    return record.published_at.astimezone(ZoneInfo(DEFAULT_SOURCE_TIMEZONE)).date().isoformat()


def _semantic_record_payload(value: dict[str, Any]) -> dict[str, Any]:
    return _drop_empty_values(
        {key: item for key, item in value.items() if key in _REFINEMENT_PAYLOAD_KEYS}
    )


def _drop_empty_values(value: dict[str, Any]) -> dict[str, Any]:
    return {
        key: item
        for key, item in value.items()
        if item is not None and item != "" and item != [] and item != {}
    }


def build_refinement_llm_config(config: LLMConfig) -> LLMConfig:
    return config.for_role("refine")


def _parse_json_object(raw_response: str) -> dict[str, Any]:
    stripped = raw_response.strip()
    parsed_objects: list[dict[str, Any]] = []
    for candidate in (stripped, *_json_object_candidates(stripped)):
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            parsed_objects.append(parsed)
    for parsed in parsed_objects:
        if _is_refinement_item(parsed) or _response_error(parsed) is not None:
            return parsed
    if parsed_objects:
        return parsed_objects[0]
    return {}


def _explicit_model_decline(value: dict[str, Any]) -> bool:
    """Whether the response is exactly the prompt's rejection envelope.

    Only ``{"error": "<non-empty text>"}`` qualifies: any item field or extra
    key makes it malformed and retryable. The reason text is never persisted
    or classified; it is English free text, not a machine field.
    """
    if set(value) != {"error"}:
        return False
    reason = value.get("error")
    return isinstance(reason, str) and bool(reason.strip())


def _ignore_reason(result: RefinementDebugResult) -> RefinementIgnoreReason | None:
    if result.qc.has_errors:
        return "qc_rejected"
    if result.model_declined:
        return "model_declined"
    return None


def _title_words(text: str) -> set[str]:
    words = re.findall(r"[^\W\d_]{3,}", text.casefold())
    return set(words) - {"and", "the", "event", "concert", "festival", "show", "live"}


def _check_published_event_facts(published: Refinement, candidate: Refinement) -> None:
    changed = {}
    for field in ("city_id", "location", "schedule", "relevant_from", "relevant_to"):
        before, after = getattr(published, field), getattr(candidate, field)
        if before != after:
            before_text = json.dumps(before, ensure_ascii=False, default=str)
            after_text = json.dumps(after, ensure_ascii=False, default=str)
            changed[field] = f"  {field}: {before_text} -> {after_text}"
    if changed:
        raise TextReprocessRejected(
            f"candidate changes the published event facts ({', '.join(changed)})\n"
            + "\n".join(changed.values())
        )


def _client_reasoning(client: LLMClient) -> str | None:
    value = getattr(client, "last_reasoning", None)
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _is_refinement_item(value: dict[str, Any]) -> bool:
    return value.get("content_kind") in _CONTENT_KINDS


def _response_error(value: dict[str, Any]) -> str | None:
    reason = _optional_string(value.get("error"))
    if reason is None:
        return None
    return f"model could not refine record: {reason}"


def _json_object_candidates(value: str) -> list[str]:
    candidates: list[str] = []
    start: int | None = None
    depth = 0
    in_string = False
    escaped = False

    for index, char in enumerate(value):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
            continue
        if char == "{":
            if depth == 0:
                start = index
            depth += 1
            continue
        if char != "}" or depth == 0:
            continue

        depth -= 1
        if depth == 0 and start is not None:
            candidates.append(value[start : index + 1])
            start = None

    return candidates


def _content_kind(value: Any) -> str:
    text = str(value or "unknown").strip()
    if text in _CONTENT_KINDS:
        return text
    return "unknown"


def _category_scores(value: Any, config: RefinementConfig) -> dict[str, float]:
    if not isinstance(value, dict):
        return {}
    allowed = {category.name for category in config.categories}
    scores: dict[str, float] = {}
    for key, raw_score in value.items():
        if key not in allowed:
            continue
        try:
            score = float(raw_score)
        except (TypeError, ValueError):
            continue
        scores[str(key)] = max(0.0, min(1.0, score))
    return scores


def _optional_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _optional_schedule(value: Any) -> dict[str, Any] | None:
    return value if isinstance(value, dict) else None


def _emit_progress(
    on_progress: Callable[[RefinementProgress], None] | None,
    progress: RefinementProgress,
) -> None:
    if on_progress is not None:
        on_progress(progress)
