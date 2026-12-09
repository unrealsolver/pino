# Public event routes and city listings

**Drafted 2026-11-30. City rendering decision accepted 2026-12-01.** Python serves the monthly listing at `/lt/vilnius` and `/en/vilnius` for readers and crawlers alike. The URL selects the language. Each event appears once at its next relevant date, with its remaining dates available from that entry. At `/app`, the React SPA renders individual occurrences and manages its UI language client-side. See the [multilingual SEO proposal](multilingual-event-seo-proposal.md) and [routing roadmap](web-routing-plan.md).

## Naming

Use **city listings** in project discussions and **Events in Vilnius** or **Renginiai Vilniuje** as the page title. Make the listing the public city page at `/{language}/{city}`.

## Proposed public routes

| Pattern | Example | Purpose and timing |
| --- | --- | --- |
| `/` | `/?category=music` | Redirect with HTTP 308 to `/app`, preserving the query. |
| `/vilnius` | `/vilnius?category=music` | Deprecated alias for `/app`. Preserve the query on redirect. |
| `/app` | `/app` | Canonical interactive city browser. |
| `/{language}` | `/lt`, `/en` | Temporarily redirect to Vilnius in that language. Revisit the city chooser when more cities are published. |
| `/{language}/{city}` | `/lt/vilnius`, `/en/vilnius` | First slice. Upcoming city listings with chronological sections, including both weekends and the weekdays between them. |
| `/{language}/event/{title-slug}-{short-id}` | `/en/event/open-synth-jam-k7m4q9`, `/lt/event/open-synth-jam-k7m4q9` | Later. A localized detail page using the previously accepted single-segment event key. Keep the slug and ID shared across languages and stable through corrections. |
| `/event/{title-slug}-{short-id}` | `/event/open-synth-jam-k7m4q9` | Current language-neutral share link for events with a short title. Earlier suffixes redirect to this format. |
| `/event/{event_id}` | `/event/{uuid}` | Existing UUID link. Direct visits redirect to the readable page when one exists. |
| `/app/event/{key}` | `/app/event/open-synth-jam-k7m4q9` | React event inspector for schedule and record diagnostics. Event titles link to the public HTML page. |
| `/sitemap.xml` | `/sitemap.xml` | Lists both published city editions. Individual detail pages are linked from the listings. |
| `/robots.txt` | `/robots.txt` | Advertises the sitemap. |

In the public tree, `lt` means Lithuanian. Geography comes from the registered city slug. For example, `vilnius` maps to internal city ID `lt/vilnius`, where `lt` means Lithuania. The city chooser follows the listings published in that language and could include cities in several countries. Use unique public city slugs and reserve system segments such as `event`. Match public routes explicitly before the SPA fallback.

## Browser entry and discovery

The 2026-12-09 decision makes `/app` the browser entry. Its initial HTML includes
ordinary links to both monthly editions. The sitemap lists those editions, which link
to individual event pages. Event titles in both the browser and the monthly listings
open the same Python-rendered `/event/{key}` page.

Production Caddy forwards `/` to Python and serves `/app` through the SPA fallback.
The existing fallback serves `/vilnius` too, so React replaces that URL with
`/app`. Environments that forward `/vilnius` to Python get an HTTP 308.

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
| `/`, `/lt` | Home and Lithuanian entry points | Home redirects to `/app`. The Lithuanian entry opens `/lt/vilnius` and sends legacy browser filters to `/app`. Both preserve the query. |
| `/event/` | Legacy SPA browser entry | Continue to send readers to `/app`, preserving filters. |
| `/vilnius` | Former SPA city browser | Redirect to `/app`, preserving filters. |
| `/lt/vilnius` | Former country-qualified alias for the SPA city browser | Render the Lithuanian public listing. Requests containing an existing browser filter receive a temporary redirect to `/app` with the entire query intact. |
| `/app?date_from=…&date_to=…` | Shareable browser filters. The browser also supports `category`, `min_score`, and `q`. | Use these links for browsing a period. Reserve indexable URLs for published listing pages. |
| `/event/{event_id}`, `/event/{title-slug}-{short-id}` | Stable event detail URLs | Both resolve to the same event. Listings use the readable URL when available, and direct UUID visits redirect to it. |
| `/status` | SPA status page | Keep as an operational page. |
| `/api/events`, `/api/events/{event_id}`, `/api/cities`, `/api/stats`, `/api/health` | Backend JSON and health endpoints | The list and detail include the public event ID and the current refinement ID. Public HTML uses the same event and schedule logic. |
| `/assets/{path}`, `/media/{path}` | Static frontend files and event media under the configured media prefix | Keep the existing asset and media routing. |

## Event identity before durable detail URLs

Reuse the existing public ID for a clear match on re-refinement. The usual case is one source item with one previously published event and one valid candidate. When the match is uncertain, retain the last published revision and ask the user managing the event to approve replacement, publish separately, or reject. Record a failed refinement attempt with its own status and reason. A failed attempt leaves the last successful publication in place. A confirmed cancellation or withdrawal can still change publication independently. These rules can be specified in the identity work before permanent redirects or localized detail URLs are introduced.

## Decisions for review

1. **Language entry with several cities.** Prefer showing all cities available in that language. A configured default city with a prominent city switch is an alternative if most people using that language are looking for one city.
2. **Geographic entry.** Consider an explicit country route only when browsing by country becomes useful. Keep country and language independently selectable if that route is introduced.
