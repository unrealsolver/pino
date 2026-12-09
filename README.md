# Pino

Production deployment: [Ansible/nginx integration and release checks](docs/production.md).

### Cover images

```yaml
media:
  directory: .pino/media
  public_url: /media
```

`pino check` (including the chat source-check tool) caches source `payload.image_url`
or ordered `payload.image_urls` covers as WebP, quality 80, fitting within 1200×1200
without upscaling. The first image is the cover. Files are named by normalized content
hash, and the database stores only relative filenames and original source URLs.
Existing files are reused; missing or failed covers are retried when a record is fetched
again, including duplicates. Images are best-effort and never reject a source record.
Remote image URLs must resolve to public addresses; downloads are limited to 10 MiB,
25 million decoded pixels, and a 15-second download budget (DNS uses system timeouts).
Animated images use the first frame. Originals and metadata are not retained.

For local development:

```sh
uv run pino-web --serve-media
cd web && bun run dev
```

For the opt-in browser test, run these commands from `web/` after installing dependencies.

```sh
bunx playwright install chromium
bun run test:e2e
```

Playwright starts the local frontend on port 5174. It reads event data and public
event pages from `https://pino.based.lt` by default. Set `PINO_DEV_BACKEND_URL` to
use a different backend. The test needs enough upcoming Vilnius events for the
feed to scroll and runs separately from `bun run test`.

The development server mounts the media directory at the path in `public_url`
(`/media` by default); Vite proxies `/media` to it. For a custom local prefix, update
the Vite proxy too. Use a relative public URL in development. Production may use
`https://media.example.com` or another URL prefix. Ansible/nginx owns the production
directory, permissions, static serving and `Cache-Control: public, max-age=31536000,
immutable`; do not enable `--serve-media` there. Relative filesystem paths resolve
from the process working directory; use an absolute directory in deployment.
Back up the media directory with the database. No automatic cleanup is performed.

Migration `0002` adds the ordered `records.images` JSON field; run
`uv run pino db upgrade` for an existing PostgreSQL database before ingestion.
SQLite upgrades through normal initialization. Existing rows start with no covers
and acquire them only when fetched again or explicitly backfilled. Web/static sources provide image
URLs. Telegram downloads photos and image documents through the configured Telethon
session, including album covers associated with a caption. Photo-only posts are retained.
Normal checks process media only for records fetched in that run; they do not scan
stored history or automatically retry Telegram photos after the cursor has advanced.
Downloads retain the same byte/pixel limits and per-photo timeout.
For an explicit backfill/repair script, pass selected stored records to
`source.enrich_media(records, MediaStore(config.media))` and persist each returned record
with `store.set_record_media(record)`. The hook reuses cached files and retries missing
covers without resetting the ingestion cursor. To run it explicitly from the CLI:

```sh
uv run pino sources backfill-media
uv run pino sources backfill-media afisha-vilnius
```

The command processes stored records in batches of 100 and reports progress; no new
posts are fetched and no refinements or cursors change. Existing cached covers are
reused. Rerun to retry failures. The optional argument is the configured source name;
without it, all enabled sources are processed. Normal checks never run this backfill.

Source integrations that need authenticated downloads implement `MediaSourceAdapter`;
the shared check pipeline persists their best-effort results after saving records. Both
CLI and chat checks use this path, and all sources share the same media storage and API.

Pino is a local-only personal agentic assistant for Ruslan. Her job is to monitor selected text sources, remember useful context, and surface only the information that is worth acting on.

This project is intentionally not a general-purpose assistant. The first useful version should be a small, inspectable system that can run scheduled checks and produce concise digests.

## Product Intent

Pino should help with emotionally or intellectually draining recurring tasks, especially discovering relevant events and occasions in Vilnius.

Current goals:

- Find places and occasions to meet women, including indirect options such as volunteering, social gatherings, and community events.
- Find metal music events.
- Find electronic music events, especially Open Synth Jam-like events where Ruslan can participate.
- Check selected internet sources daily and report actionable matches.
- Deduplicate events that appear in multiple sources.
- Keep persistent memory that can be reviewed and used by the agent on demand.

Non-goals:

- Do-anything autonomous agent.
- Image generation or image understanding.
- Generic question answering.
- Being broadly pleasant or chatty for its own sake.

## User Context

Pino's runtime persona:

- Name: Pino.
- Address the user as: Boss.
- User name: Ruslan.
- Age: 33.
- Background: migrant from Belarus living in Vilnius, Lithuania.
- Neighborhood: Naujamiestis.
- Lithuanian level: around A2.
- Work: senior-level software engineer.
- Hobbies: synths; metal guitar as a secondary hobby.
- Assumption: the user can handle technical detail and technical problems.

## MVP Scope

The first coherent version should do the following:

1. Load configuration from local YAML files.
2. Read from a small set of configured sources.
3. Normalize discovered items into a shared event/item model.
4. Deduplicate similar events.
5. Rank items against the current goals.
6. Produce a concise CLI digest.
7. Store raw observations, processed items, chat history, and active memory in persistent local storage.
8. Support MiniMax as the primary LLM provider and Ollama as a local fallback/test provider.

The MVP does not need a web admin panel, Logseq integration, or a large autonomy framework. Those can be added after the ingestion, memory, and digest loop is useful.

## Architecture Direction

Keep the app split into an abstract core and replaceable interfaces.

Suggested boundaries:

- `core`: scheduling-independent business logic, item models, memory APIs, ranking, deduplication, digest generation.
- `providers`: LLM provider adapters, currently MiniMax, Infercom, and Ollama.
- `integrations`: source-specific adapters in `pino-integration`, kept out of `pino-core`.
- `storage`: persistent memory and event/item storage.
- `cli`: user-facing commands for running checks, viewing digests, and inspecting memory.
- `config`: typed configuration loading and validation.

Prefer small explicit interfaces over a large autonomous-agent abstraction. LangGraph may be used if it clearly simplifies orchestration, but it is not required for the MVP.

## Tech Stack

- Python.
- `uv` for dependency and environment management.
- Local Linux deployment.
- Optional later: LangGraph, Qdrant, Docker Compose.

See [docs/tech-stack.md](docs/tech-stack.md) for the current stack direction and runtime design notes.

Target machine:

- Fedora Linux.
- AMD GPU with 16 GB VRAM.
- 64 GB RAM.
- 16-core / 32-thread CPU.

## LLM Models and Providers

Pino accepts fully qualified model profile references, not provider model identifiers,
at its entry points. Provider-neutral `llm.roles.chat` and `llm.roles.refine` select
ordinary profiles, and `pino eval schedules --model` accepts one or more evaluation
profiles. Every reference must resolve through the `llm.models` registry; there is no
implicit provider or raw-model fallback.

```yaml
llm:
  roles:
    chat: ollama:qwen-3-5-9b
    refine: ollama:schedule-fast
  models:
    ollama:
      qwen-3-5-9b:
        model: qwen3.5:9b
      schedule-fast:
        model: gemma4:e4b
        temperature: 0
        top_p: 0.1
        think: false
        num_ctx: 4096
        num_predict: 768
  providers:
    ollama:
      base_url: http://localhost:11434
```

Definitions use plain names inside a provider namespace, such as
`llm.models.ollama.schedule-fast`. References elsewhere use the fully qualified
`provider:name` form, such as `ollama:schedule-fast`. Role names live only under
`llm.roles`; provider namespaces contain no special `chat` or `refine` entries.
`model`, `temperature`, and `top_p` are typed profile fields. `think`, `num_ctx`, and
`num_predict` are optional Ollama-only fields; unknown fields and Ollama-only fields
on other providers are configuration errors. Provider blocks hold connections and
credentials only. See `config.example.yaml` for all supported providers and
representative profiles.

### MiniMax

Pino calls MiniMax through its OpenAI-compatible API.

The API key should be referenced from local config with `api_key: env:MINIMAX_API_KEY`
and stored in `.env` or the process environment.

### Infercom

Infercom remains a supported OpenAI-compatible provider.

Example client usage:

```python
from sambanova import SambaNova

client = SambaNova(
    api_key="<YOUR API KEY>",
    base_url="https://api.infercom.ai/v1",
)

response = client.chat.completions.create(
    model="DeepSeek-V3.1",
    messages=[
        {"role": "system", "content": "You are a helpful assistant"},
        {"role": "user", "content": "Hello!"},
    ],
    temperature=0.1,
    top_p=0.1,
)

print(response.choices[0].message.content)
```

The API key should be referenced from local config with `api_key: env:INFERCOM_API_KEY`
and stored in `.env` or the process environment.

### Ollama

Ollama is the local provider and integration-test provider.

## Integrations

Each integration should be isolated behind a small source interface. Integrations should return structured observations/items rather than directly deciding digest output.

Initial sources:

- Telegram public channels:
  - `t.me/afishavilnius`
  - `t.me/reforumspace`
  - `t.me/ksm_lt`
- `https://www.meetup.com`
- `https://www.vilnius-events.lt/`
- `https://www.kaveikti.lt/renginiai/vilniuje` via the current `kaveikti` source adapter.

Future or uncertain sources:

- Facebook groups. Useful event data may exist there, but the account is not verified.
- Telegram source discovery for additional public channels.
- Local Logseq files. Not part of the MVP, but useful later for writing notes or organizing memory.

Credentials may use the user's local API keys where needed.

## Memory

Pino needs persistent memory with two distinct layers:

- Full history: chat history, source observations, generated digests, decisions, and processed items.
- Active memory: facts or preferences explicitly remembered by the user or promoted by Pino because they are useful for future decisions.

Storage defaults to local SQLite. A single-tenant PostgreSQL database can be
configured when development state needs to persist on a VPS.

Memory must be user-reviewable. Avoid opaque storage that makes it hard to understand why Pino recommended something.

## Record Identity

Record idempotency is deterministic and belongs to the storage layer. It does not use LLM calls or vector search.

Storage computes a unique fingerprint for each record:

1. `source + kind + external_id` when available.
2. `source + kind + normalized_url` when a URL is available.
3. `source + kind + normalized_title + normalized_text` as fallback.

Repeated `pino check` runs should report duplicates instead of appending the same source item repeatedly.

`pino check` prints each source as it is fetched and stored, then reports success or
the fetch error immediately. The final report marks failed sources and repeats their
errors. Fetch failures do not stop other sources or cause a nonzero exit; database
failures still abort the command. An `OK` source with zero fetched items returned an
empty result successfully; this alone does not prove its extractor is healthy.

## Records And Refinements

Source adapters capture raw records cheaply and losslessly. Their payloads may preserve source-native fields for audit and future reprocessing, but query code must not depend on adapter-specific normalized metadata.

`pino refine` converts each atomic source record into one reusable normalized refinement item. Sources that contain genuinely different events must be split before refinement. Refinements own:

- content kind: `event`, `advertisement`, `announcement`, `non_event`, or `unknown`
- concise summary
- canonical schedule and its derived relevance window
- human-readable location
- versioned taxonomy scores

Pino applies private preferences when querying refinements. Personal goals are not stored in reusable refinement rows. Dense embeddings are intentionally deferred; [docs/refinements.md](docs/refinements.md) describes the later `bge-m3`-style experiment.

LLM-generated summaries, reasons, and chat responses should follow the user's language within a chat session. If the user writes English, use English labels such as `Tuesday`; if the user writes Lithuanian, use Lithuanian labels such as `antradienį`. Relative date wording like `today`, `tomorrow`, and weekdays should stay consistent for the session and should be grounded in the configured local timezone.

## Configuration

Start with YAML configuration and `.env`-backed local secrets.

Configuration should cover:

- Enabled integrations.
- Source URLs/channels.
- Schedule settings.
- LLM provider and model selection.
- Ranking goals and keywords.
- Storage path or database URL.
- Digest output preferences.

Avoid hard-coding user preferences that should be editable without code changes.

Secrets are referenced explicitly from YAML with `env:NAME`, for example
`llm.providers.infercom.api_key: env:INFERCOM_API_KEY`. Pino loads `.env`
from the config directory during startup, but real process environment variables
take priority over `.env` values. Only exact `env:NAME` strings are resolved;
ordinary strings are left unchanged. Missing referenced variables resolve to
`null` with a warning that names the missing variable and config path. Set the
config value to explicit `null` to silence the warning for an intentionally
unset secret. Inactive providers and disabled sources do not block startup; the
provider or source factory fails when that secret is actually required.

Storage defaults to the `local` SQLite backend. Configure a PostgreSQL backend
for shared VPS-backed development state and select it with `storage.use`:

```yaml
storage:
  use: pg_vps
  local:
    type: sqlite
    path: .pino/pino.sqlite
  pg_vps:
    type: postgres
    url: env:PINO_DATABASE_URL
```

Then set `PINO_DATABASE_URL` in `.env` or the process environment:

```dotenv
PINO_DATABASE_URL=postgresql://pino:secret@db.example.net/pino
```

Unselected backends are lazy, so `pg_vps.url` may remain unset while
`storage.use: local`. Plain `postgresql://` URLs use the Psycopg 3 driver.
SQLite and PostgreSQL use the same Alembic history. Runtime store initialization
upgrades the selected backend to the current revision; `pino db upgrade` applies
the same migration explicitly. Use `pino db url` first when you need to confirm
the selected target.

Current source types:

- `static_yaml`: reads local fixture/sample records.
- `kaveikti`: fetches and parses kaveikti.lt event listing pages into generic event records.
- `telegram_channel`: fetches Telegram channel messages through Telethon using configured API credentials and a durable per-source cursor.
- `vilnius_events`: fetches and parses vilnius-events.lt listing pages into generic event records.

For custom sources, use this repository as the integration point: add an adapter under `packages/pino-integration`, register it in `pino_integration.registry`, and configure it in YAML. See [docs/source-spec.md](docs/source-spec.md) for the source adapter contract and checklist.

Telegram sources should set `settings.api_id: env:TELEGRAM_API_ID` and
`settings.api_hash: env:TELEGRAM_API_HASH` in local config. The first enabled
run may prompt Telethon to create a local session file. That initial check
bootstraps the newest configured `settings.limit` messages. Later checks use the
stored source cursor as Telethon `min_id` and fetch all newer messages.

## Refinement

`pino refine` extracts reusable normalized items from unrefined records with a bounded LLM pass. It uses the opaque profile selected by `llm.roles.refine`.

Refinement prompts are arranged for MiniMax automatic prompt caching: the stable system prompt with schema and category definitions is sent first, and the per-record source payload is sent last. MiniMax reports cache reads in response usage as `prompt_tokens_details.cached_tokens`.

Refinements are cached by record ID. `pino evaluate` remains as a temporary alias for `pino refine`.

Expected failures stop retrying. A well-formed model rejection envelope (`{"error": "..."}` only, no item fields) or a schedule QC rejection marks the record ignored with a safe reason (`model_declined` or `qc_rejected`) instead of leaving it pending. Ignored records are excluded from refinement selection and from pending counts. Use `pino refine --requeue RECORD_ID` to clear the disposition later; it performs no LLM work and removes only legacy `qc:rejected` tombstone rows.

### Schedule model evaluation

Use the reviewed Afisha Vilnius fixtures to compare explicitly selected model profiles:

```bash
UV_CACHE_DIR=/tmp/uv-cache uv run pino eval schedules \
  --model ollama:schedule-fast \
  --model minimax:schedule-m3 \
  --timeout 15
```

Only fixtures marked `ok: true` are scored; `ok: false` fixtures are excluded and a
missing `ok` marker is an error. The evaluator reuses the production refinement
prompt and parser, compares canonical schedule meaning, and reports exact accuracy
by schedule kind, invalid responses, total/min/p50/mean/max latency, and generation
throughput when the provider reports generation duration. Ollama token/sec uses native
`eval_count` and `eval_duration`; the aggregate is weighted by generation duration.
Each request has a 15-second timeout by default; a timeout counts as an invalid case
and evaluation continues. Every invocation calls the model afresh; use `--limit N`
for a smoke test. Each run creates a live `summary.yaml` under
`.pino/evals/afisha_vilnius`; it exists before the first request and is updated after
every case. Raw responses for every case are written immediately as separate `.json`
or `.txt` files; when a provider returns separate reasoning, it is written under the run's
`reasoning/` directory. YAML case rows contain only the fixture name, error (or `null`),
and wall duration; aggregate scores, timing, throughput, alias, and resolved provider
settings remain in the summary. Failure details and artifact paths print immediately
in the CLI. Completed evaluation requests are also persisted in `llm_usage_events`
under operation `evaluation.schedule`, so benchmark usage remains distinguishable
from production refinement. No model is selected or run implicitly.

Current config entry point:

- `config.example.yaml` is the committed sample config.
- `config.yaml` is the normal local project config.
- `config.local.yaml` is an optional local override and should not be committed.
- `.env.example` is the committed list of supported secret variable names.
- `.env` stores local secret values and should not be committed.

Most CLI commands accept `--config/-c`. If omitted, Pino loads `config.local.yaml` when it exists, then `config.yaml`, then `config.example.yaml`.

## Interactive Mode

`pino chat` is the natural-language interface for bounded local tools. It is designed as LLM-to-tools, not as a broad autonomous agent.

Each LLM round may request up to `chat.max_tools_per_round` independent tools. Read-only tools are executed in parallel; state-changing or expensive tools remain sequential.

The initial tool set is intentionally small:

- `memory.add`
- `memory.list`
- `records.relevant`: preferred for upcoming/current event recommendations; returns refinement-backed records with taxonomy scores, time, location, URL, and summary. Arguments: `limit`, `days`, `min_score`, and `categories`.
- `records.list`: raw recent records for inspection/debug, not the primary recommendation path.
- `web.open`: opens one public HTTP(S) URL and returns compact readable text for checking event details.
- `digest.create`
- `sources.check`

For v1, `records.relevant` should return enough detail for conversational follow-up without a targeted record lookup tool. A later `records.get` by id can be added if users often ask for deeper detail about a specific result.

The committed example config selects `echo:default` so the chat loop can be tested
without network access. Select another profile in `llm.roles.chat` to use a real provider.

Chat controls:

- `pino chat --message "..."`: one-shot chat message.
- `pino chat`: interactive chat; prints the latest `chat.history_limit` stored messages before the prompt.
- `pino chat --debug --message "..."`: print provider/model/message/tool diagnostics.
- `pino chat --history-limit 0 --message "..."`: ignore stored history for this request.
- `pino chat reset`: clear stored chat history.

## Development Notes For Codex

When working on this repository:

- Preserve the local-only deployment assumption.
- Keep integrations isolated; do not let source-specific parsing leak into core ranking or digest logic.
- Prefer typed data models for records, refinements, memory entries, and digest results.
- Make CLI flows useful before adding an admin panel.
- Keep storage inspectable and migration-friendly.
- Add tests around deduplication, ranking, config loading, and provider adapters.
- Do not build a broad autonomous agent unless a narrow workflow already works.

## Current Scaffold

The repository is a `uv` workspace with:

- `packages/pino-core`: generic records, refinements, storage, source adapter protocol, memory, and batch pipeline.
- `packages/pino-integration`: third-party source adapters for external websites and services.
- `packages/pino-llm`: unified LLM client interface, provider adapters, request normalization, and provider diagnostics.
- `apps/pino-cli`: Typer CLI using `pino-core` and `pino-integration`.

Useful commands:

```bash
UV_CACHE_DIR=/tmp/uv-cache uv sync --all-packages
UV_CACHE_DIR=/tmp/uv-cache uv run prek install
UV_CACHE_DIR=/tmp/uv-cache uv run prek run --all-files
UV_CACHE_DIR=/tmp/uv-cache uv run pytest
UV_CACHE_DIR=/tmp/uv-cache uv run ruff check .
UV_CACHE_DIR=/tmp/uv-cache uv run pino check
UV_CACHE_DIR=/tmp/uv-cache uv run pino sources stats
UV_CACHE_DIR=/tmp/uv-cache uv run pino refine --limit 10 --debug
UV_CACHE_DIR=/tmp/uv-cache uv run pino chat --message "show memory"
UV_CACHE_DIR=/tmp/uv-cache uv run pino chat --debug --message "hello"
UV_CACHE_DIR=/tmp/uv-cache uv run pino chat reset
UV_CACHE_DIR=/tmp/uv-cache uv run pino usage summary --days 7 --group-by operation
UV_CACHE_DIR=/tmp/uv-cache uv run pino usage recent --limit 20
```

## Open Questions

- Which storage backend should be used for the first implementation?
- How much historical raw source data should be retained?
- What exact digest format is most useful: terminal output, markdown file, Logseq page, or all of these?
- What is the minimum acceptable Telegram access method for public channels?
- How should Pino decide that an event is important enough to interrupt the normal daily digest?
