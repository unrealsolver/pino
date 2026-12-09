---
name: pino-changelog
description: Maintain Pino's in-app changelog when asked to draft Unreleased notes, record a published release, or backfill release history. Use the published GitHub release checkpoints and Git history to update web/src/changelog.ts.
---

# Maintain Pino’s changelog

Work from the Pino repository root. Edit `web/src/changelog.ts` and use the existing release-note categories `Feature`, `Fix`, and `Maintenance`. The app renders release cards from this data.

## Find the release boundaries

Use the GitHub releases from `unrealsolver/pino`. The release workflow records a full SHA in each release's `Tested commit:` line. The release tag is the fallback source for the SHA if the note is missing. Local tags and the release's target branch can point at different commits.

```sh
gh api --paginate 'repos/unrealsolver/pino/releases?per_page=100' \
  --jq '.[] | select(.draft == false and .prerelease == false) |
  [.tag_name, .published_at, .body] | @tsv'
```

For each missing published release, review the commits from the preceding published SHA through that release's SHA. For `Unreleased`, compare the latest published SHA with `HEAD`.

```sh
git log --reverse --format='%h %s' PREVIOUS_SHA..END_SHA
git show COMMIT_SHA
```

Inspect the diff when a commit title leaves the user-visible effect unclear. When two consecutive releases point to the same SHA, put the changes under the first release and mark the later one as republished. For the earliest release, summarize the shipped baseline.

## Write and verify the notes

- Keep releases newest first and preserve unrelated entries. Use `published_at` converted to `Europe/Vilnius` as a date-only value for published releases. The page derives GitHub release links from the version tag.
- Write short entries in terms of what users see or can do. Use `Feature` for capabilities, `Fix` for corrected behavior, and `Maintenance` for meaningful operational, workflow, and test changes. Combine related commits into one entry when they deliver the same change.
- Use the `Unreleased` entries as drafting material. After recording a release, review the commits after its SHA so only changes still awaiting release remain under `Unreleased`. Omit that section when it has no entries.
- Run `git diff --check` and `bun run build` from `web/`, then summarize which release notes changed. Updating the local changelog and publishing a release are separate requests.
