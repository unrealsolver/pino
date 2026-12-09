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

export const changelog: ChangelogRelease[] = [
  {
    version: "Unreleased",
    entries: [
      { category: "Feature", description: "See the running Pino version on the Data status page." }
    ]
  },
  {
    version: "v0.3.14",
    date: "2026-12-09",
    url: "https://github.com/unrealsolver/pino/releases/tag/v0.3.14",
    entries: [
      { category: "Fix", description: "Event titles open in the app, and Back returns you to the same spot in the feed." },
      { category: "Maintenance", description: "Added browser tests for event navigation, reload, and the public event link." }
    ]
  }
];
