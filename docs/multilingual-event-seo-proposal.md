# Multilingual search discovery for Pino events

**Proposed on 2026-11-26.** This is an architecture proposal for review. Route examples, launch order, and indexing policies are provisional.

## Recommendation

Make live city and category guides the primary search destinations, with individual event pages as a second way to discover Pino. Start with “Events in Vilnius” in Lithuanian and English. Add “Concerts in Vilnius” once the sources and category selection consistently meet that promise. Move the initial city guide ahead of the durable event identity milestone in the proposed delivery order. It can already help people find events while event URLs still use refinement IDs.

A guide has a stable subject and URL while its listings change. Someone who searches for concerts on Friday can land on a previously indexed guide and see an event Pino added that afternoon. A concert announced months ahead also has time to appear for searches by artist, venue, or title through its own event page. An indexed guide can serve the latest listings on arrival even when the search snippet lags. [Google’s recrawl guidance](https://developers.google.com/search/docs/crawling-indexing/ask-google-to-recrawl)

## Conditions for this recommendation

- **Events are time-sensitive and lead times vary.** The working scale is around 20 new events per day in Vilnius. Some arrive too close to their start to rely on individual pages being indexed in time. If publishable events commonly arrive weeks in advance and detail pages attract impressions before the event, invest earlier in durable IDs and translated detail pages.
- **City and category queries express recurring needs.** The guide should help someone decide what to attend, including next weekend and later dates. Launch a category when its coverage is sustained and its title accurately describes the listings. Sample several weeks of inclusions and omissions against the sources Pino follows. The current music scores cover categories that also include jams and meetups.
- **Translation can lag behind ingestion and corrections.** Each language needs enough usable content to stand on its own. Shared schedule and status updates must reach all published languages promptly. Confirm the initial language selection against audience demand and translation quality.
- **The existing Python service can serve bounded public queries.** Request-time rendering fits the current Python and SPA deployment if those queries stay cheap. Revisit caching or pre-rendered output if measured latency or load warrants it and there is a way to bound staleness for both data changes and the passage of time.

## Public pages and publication

- **Guides.** Render visible event titles, dates, venues, and links in the initial HTML. Show actual dates under “This weekend”, “Next weekend”, and “Later”. Reserve room for each period so a busy weekend or a densely recurring event cannot exhaust the result limit. Group repeat dates under one event where helpful. Use the city’s timezone for weekend boundaries and expiry. Keep arbitrary date ranges shareable as app filters, and keep the indexable guide set deliberate. [Google’s guidance on filter URLs](https://developers.google.com/crawling/docs/faceted-navigation)
- **Language variants.** Use explicit language URLs, self-canonicals, and reciprocal `hreflang` for published variants. Language-only prefixes are sufficient for this proposal. The existing `/lt/vilnius` uses `lt` as a country code, so decide on the route migration before giving `/lt/` a language meaning. Keep event identity and the frozen slug shared across variants. Key translated title and summary to the content revision they describe. Share schedule, venue, status, and attribution across locales. When a correction makes translated text misleading, suppress that text until it is refreshed and keep the corrected facts visible. Show the performance language separately when known. [Google’s localized-page guidance](https://developers.google.com/search/docs/specialty/international/localized-versions)
- **Event pages.** Show the date, venue, readable summary, poster where available, and source link. Preserve the public URL across unambiguous corrections once durable identity is available. For an ambiguous split, follow the routing plan’s identity policy. When an event ends, keep its page reachable where the identity is known, show the absolute date and ended status, and link back to upcoming events. Prioritize organic search. At the proposal date, Google’s published availability table omits Lithuania from its dedicated event search experience. [Google’s event search documentation](https://developers.google.com/search/docs/appearance/structured-data/event)
- **Rendering and freshness.** Serve the same useful public HTML to browsers and crawlers from Python. Reuse schedule and publication logic across HTML and JSON. Link into the SPA for interactive browsing. Start with request-time rendering. If caching is added, invalidate material changes and bound the cache by the next relevant schedule transition, including a weekend rollover or event expiry with no ingest write. Derive sitemap `lastmod` from significant public page changes. [Google’s JavaScript SEO guidance](https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics) · [Google’s sitemap guidance](https://developers.google.com/search/docs/crawling-indexing/sitemaps/build-sitemap)

## Alternatives and evidence

| Direction | When it makes sense |
| --- | --- |
| Venue or series guides | People search for a recurring venue or series and Pino can reconcile its identity and cover its listings reliably. This is the first alternative worth investigating. |
| Dated guides | People plan around a specific occasion, such as a named festival or New Year’s Eve, and Pino has enough coverage in advance to make the page useful. |
| Event-first discovery | A meaningful share of events are publishable weeks ahead and the detail pages attract timely artist, venue, and event-name searches. Accelerate durable IDs, translations, and source reconciliation if that pattern holds. |

Measure time from first publishable listing to the next occurrence by category and language. Distinguish newly announced events from the next occurrence of an established series. Compare that lead time with Search Console impressions before the event, grouped by guide and detail page. Use those results and category coverage to revisit the delivery order and decide which guides to add.

The [web routing plan](web-routing-plan.md) records the existing rendering and identity decisions.
