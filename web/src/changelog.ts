type ChangelogEntry = {
  category: "Feature" | "Fix" | "Maintenance";
  description: string;
};

export type ChangelogRelease = {
  version: string;
  date?: string;
  url?: string;
  entries: ChangelogEntry[];
};

// Dates are GitHub publication dates in Europe/Vilnius.
const publishedReleases: Array<ChangelogRelease & { date: string }> = [
  {
    version: "v0.3.15",
    date: "2026-12-10",
    entries: [
      { category: "Feature", description: "The feed header and current day stay visible while you scroll on desktop and mobile." },
      { category: "Feature", description: "Mobile filters start collapsed and show how many filters are active." },
      { category: "Feature", description: "Added a changelog with links to past releases. Data status shows the running Pino version." },
      { category: "Maintenance", description: "Exposed the build version to the app and public pages, and added browser coverage for the feed layout." }
    ]
  },
  {
    version: "v0.3.14",
    date: "2026-12-09",
    entries: [
      { category: "Fix", description: "Event titles open in the app again. The detail view also links to the public event page." },
      { category: "Maintenance", description: "Browser tests cover reloading an app event and following its public link." }
    ]
  },
  {
    version: "v0.3.13",
    date: "2026-12-09",
    entries: [
      { category: "Feature", description: "The homepage opens the interactive event feed at /app." },
      { category: "Fix", description: "Back returns you to the same spot in the event feed." },
      { category: "Maintenance", description: "Added an opt-in browser test for event navigation and scroll restoration." }
    ]
  },
  {
    version: "v0.3.12",
    date: "2026-12-07",
    entries: [
      { category: "Fix", description: "Restored events with open-ended schedules to the feed and corrected overnight dates on public event pages." }
    ]
  },
  {
    version: "v0.3.11",
    date: "2026-12-07",
    entries: [
      { category: "Feature", description: "Event links use shorter IDs. Earlier event links still redirect to the event." }
    ]
  },
  {
    version: "v0.3.10",
    date: "2026-12-07",
    entries: [
      { category: "Maintenance", description: "Republished the same code as v0.3.9." }
    ]
  },
  {
    version: "v0.3.9",
    date: "2026-12-06",
    entries: [
      { category: "Feature", description: "Event links use readable titles and stable IDs, so links survive changes to the event data." },
      { category: "Maintenance", description: "Combined publishing and deployment in one release workflow." }
    ]
  },
  {
    version: "v0.3.8",
    date: "2026-12-05",
    entries: [
      { category: "Maintenance", description: "Added Plausible analytics to public event pages and monthly listings." }
    ]
  },
  {
    version: "v0.3.7",
    date: "2026-12-04",
    entries: [
      { category: "Feature", description: "Added shorter event titles and plain-English summaries, with a way to update both for existing events." }
    ]
  },
  {
    version: "v0.3.6",
    date: "2026-12-04",
    entries: [
      { category: "Maintenance", description: "Republished the same code as v0.3.5." }
    ]
  },
  {
    version: "v0.3.5",
    date: "2026-12-02",
    entries: [
      { category: "Maintenance", description: "Added Google Search Console verification." }
    ]
  },
  {
    version: "v0.3.4",
    date: "2026-12-02",
    entries: [
      { category: "Feature", description: "Published shareable event pages with dates and source links. The homepage opens the interactive feed." }
    ]
  },
  {
    version: "v0.3.3",
    date: "2026-12-02",
    entries: [
      { category: "Fix", description: "Legacy Lithuanian links with filters open the interactive feed with those filters intact." }
    ]
  },
  {
    version: "v0.3.2",
    date: "2026-12-02",
    entries: [
      { category: "Feature", description: "Published monthly Vilnius listings in Lithuanian and English, with recurring dates grouped under one event." },
      { category: "Fix", description: "Corrected cover-image upload permissions." }
    ]
  },
  {
    version: "v0.3.1",
    date: "2026-11-26",
    entries: [
      { category: "Feature", description: "Added standalone event details and full-size poster previews." },
      { category: "Fix", description: "Fixed date filtering across daylight-saving changes and repaired the KaVeikti and Vilnius Events imports." }
    ]
  },
  {
    version: "v0.3.0",
    date: "2026-11-15",
    entries: [
      { category: "Feature", description: "Added Data status with ingestion totals, processing progress, and recent source syncs." },
      { category: "Fix", description: "Stopped retrying items rejected during event processing." }
    ]
  },
  {
    version: "v0.2.1",
    date: "2026-10-27",
    entries: [
      { category: "Feature", description: "Added city-specific browsing and shareable filters, with date ranges interpreted in each city's time zone." }
    ]
  },
  {
    version: "v0.1.4",
    date: "2026-09-15",
    entries: [
      { category: "Fix", description: "Corrected the Plausible analytics URL." }
    ]
  },
  {
    version: "v0.1.3",
    date: "2026-09-15",
    entries: [
      { category: "Maintenance", description: "Added Plausible analytics to the event feed." }
    ]
  },
  {
    version: "v0.1.1",
    date: "2026-09-14",
    entries: [
      { category: "Fix", description: "Event rows show the original title and a short excerpt from the source listing." }
    ]
  },
  {
    version: "v0.1.0",
    date: "2026-09-13",
    entries: [
      { category: "Feature", description: "First public release of the event feed, with date and category filters and poster images." }
    ]
  }
];

export const changelog: ChangelogRelease[] = [
  ...publishedReleases.map((release) => ({
    ...release,
    url: `https://github.com/unrealsolver/pino/releases/tag/${release.version}`
  }))
];
