# Public event routes and city listings

**Drafted 2026-11-30. City rendering decision accepted 2026-12-01.** Python serves the monthly listing at `/lt/vilnius` and `/en/vilnius` for readers and crawlers alike. The URL selects the language. Each event appears once at its next relevant date, with its remaining dates available from that entry. At `/vilnius`, the React SPA renders individual occurrences and manages its UI language client-side. Entry defaults and legacy filtered-link handling remain open. See the [multilingual SEO proposal](multilingual-event-seo-proposal.md) and [routing roadmap](web-routing-plan.md).

## Naming

Use **city listings** in project discussions and **Events in Vilnius** or **Renginiai Vilniuje** as the page title. Make the listing the public city page at `/{language}/{city}`.

## Proposed public routes

| Pattern | Example | Purpose and timing |
| --- | --- | --- |
| `/` | `/` | Entry point. Temporarily redirect to the configured default language entry. Lithuanian is the proposed launch default. |
| `/{language}` | `/lt`, `/en` | Language entry. With one published city in that language, temporarily redirect to its city page. With multiple, serve a localized city chooser linking to those cities. |
| `/{language}/{city}` | `/lt/vilnius`, `/en/vilnius` | First slice. Upcoming city listings with chronological sections, including both weekends and the weekdays between them. |
| `/{language}/event/{title-slug}-{short-id}` | `/en/event/open-synth-jam-k7m4q9`, `/lt/event/open-synth-jam-k7m4q9` | Later. A localized detail page using the previously accepted single-segment event key. Keep the slug and ID shared across languages and stable through corrections. |
| `/event/{title-slug}-{short-id}` | `/event/open-synth-jam-k7m4q9` | Later. Language-neutral share link. Once localized pages exist, the proposed behavior is to redirect temporarily to a published default language so the link can survive changes in language availability. |
| `/sitemap.xml` | `/sitemap.xml` | Proposed discovery endpoint for published canonical URLs. Start with city listings and add other page types as they launch. |
| `/robots.txt` | `/robots.txt` | Proposed host-level crawler policy and sitemap location. Review any existing deployment rules before changing this endpoint. |

In the public tree, `lt` means Lithuanian. Geography comes from the registered city slug. For example, `vilnius` maps to internal city ID `lt/vilnius`, where `lt` means Lithuania. The city chooser follows the listings published in that language and could include cities in several countries. Use unique public city slugs and reserve system segments such as `event`. Match public routes explicitly before the SPA fallback.

## Language availability and server-rendered links

Publish translations per page. Vilnius can be available in Lithuanian and English while another city is available only in its local language. Derive links in the server-rendered city chooser, language switch, `hreflang`, and sitemap from the same published routes. Each published variant has its own canonical URL. A missing translation can return 404 with links to available editions on direct visits. Inside a published listing, show an event's original title when its translation is missing and link to an existing detail page.

A published city with temporarily empty listings can still show the requested date range and a link into browsing. A temporary data outage returns 503. Weekend sections can use anchors such as `#next-weekend` for navigation within the page. A shareable exact date range goes to the SPA with date filters.

## Proposed first release

1. **Select the month’s events.** Reuse the city-local schedule logic. Select distinct refinements across the rolling month before applying display limits. Check a daily exhibition alongside a one-off late in the month and a performance with irregular dates.
2. **Render the published editions.** Add a compact Python HTML template with linked titles, dates, and venues. Link into the SPA for the full listing or a specific day using its existing query filters. Carry the edition language as a UI default where the reader has no saved preference.
3. **Wire and verify direct visits.** Route published language and city paths to Python ahead of the SPA fallback. Verify localized HTML without JavaScript, alternate links only to published editions, and expanded occurrences on a date-filtered visit to the SPA. Check the agreed handling of legacy filtered links before release.

- **Rendering.** Serve a usable month of listings as Python-rendered HTML for every visitor to the public city URL. Link to the React browser for filtering and other interactive features. The path language sets the public edition and the default UI language. A personal UI override can apply in the browser independently of the edition. Derive canonical and alternate links from the URL and published editions. Keep category filters in the browser query string.
- **Recurring events.** Group occurrences by event before applying listing limits. Give ongoing exhibitions and regular sessions one entry each for the month, with a compact schedule summary or the next relevant date. Keep the dated sections useful for one-offs and special sessions. Ordinary opening hours are venue information. Distinct advertised sessions can still appear separately where the source supports that distinction.
- **Search appearance.** Start with localized titles, descriptions, and useful visible text. Defer event rich-result markup to eligible detail pages. Google's event experience currently excludes Lithuania from its published availability list and targets individual event pages. [Google's event documentation](https://developers.google.com/search/docs/appearance/structured-data/event)

## Current routes and compatibility

| Pattern | Current role | Proposed handling |
| --- | --- | --- |
| `/`, `/lt` | SPA entry paths that send readers to `/vilnius` | Proposed public entry behavior above. Preserve existing requests with browser filters by sending them to the SPA with the query intact. |
| `/event/` | Legacy SPA browser entry | Continue to send readers to `/vilnius`, preserving filters. |
| `/vilnius` | SPA city browser | Keep it as the interactive Vilnius route and link to it from the public listing. |
| `/lt/vilnius` | Country-qualified alias for the SPA city browser | This URL overlaps the proposed Lithuanian listing. Render the public listing for a plain visit and forward requests with existing browser filters to `/vilnius` with the query intact. Verify the handling of shared links before approval. |
| `/vilnius?date_from=…&date_to=…` | Shareable browser filters. The browser also supports `category`, `min_score`, and `q`. | Use these links for browsing a period. Reserve indexable URLs for published listing pages. |
| `/event/{refinement_id}` | Current SPA detail page. Its link may break on re-refinement. | Use these links in the first city listings. When durable URLs launch, redirect known legacy IDs to their corresponding public event only when the mapping is established. |
| `/status` | SPA status page | Keep as an operational page. |
| `/api/events`, `/api/events/{refinement_id}`, `/api/cities`, `/api/stats`, `/api/health` | Backend JSON and health endpoints | Retain the current contracts. Public HTML uses the same event and schedule logic. |
| `/assets/{path}`, `/media/{path}` | Static frontend files and event media under the configured media prefix | Keep the existing asset and media routing. |

## Event identity before durable detail URLs

Reuse the existing public ID for a clear match on re-refinement. The usual case is one source item with one previously published event and one valid candidate. When the match is uncertain, retain the last published revision and ask the user managing the event to approve replacement, publish separately, or reject. Record a failed refinement attempt with its own status and reason. A failed attempt leaves the last successful publication in place. A confirmed cancellation or withdrawal can still change publication independently. These rules can be specified in the identity work before permanent redirects or localized detail URLs are introduced.

## Decisions for review

1. **Root default.** Prefer a predictable launch default of Lithuanian. A city and language chooser at `/` is an alternative if English-speaking or multi-city traffic merits an extra choice before the listings.
2. **Language entry with several cities.** Prefer showing all cities available in that language. A configured default city with a prominent city switch is an alternative if most people using that language are looking for one city.
3. **Existing filtered links.** Confirm the proposed forwarding of legacy browser filters on `/lt/vilnius` to `/vilnius`.
4. **Geographic entry.** Consider an explicit country route only when browsing by country becomes useful. Keep country and language independently selectable if that route is introduced.
