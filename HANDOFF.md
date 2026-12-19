# HANDOFF

Current state and next work. Durable rules are in `AGENTS.md`; the plan is in
`ROADMAP.md`. Earlier inspection and publication history is in
`reference/history/HANDOFF-2026-H2.md`.

## Corpus state (2026-12-18)

| Years | Form |
|---|---|
| 2006-2025 | Second annual preservation editions (`<YYYY>/<YYYY>.sqlite` + `.md`) |
| 2002-2005 | Daily legacy seeds; exact wikitext cached for every dated revision; 2002 lacks 142 days, 2003 lacks 10 |
| 2026 | Daily seeds, written by the daily workflow; see Phase 1 |
| 2000 | Parked per-day SQLite experiment (10 days) |

## Maintainer decisions (2026-12-18)

- D1 approved: add a pinned D+7 recapture; a day is `settled` after it.
- D2 approved: publish the distribution site with GitHub Pages (Actions).
- D3, D4: roadmap defaults apply.
- Run the roadmap phases without further check-ins.

## Progress

Roadmap Phases 0-5 are implemented. Phase 6 (2026 annual edition) waits for
the year to close.

- Phase 1: every 2026 day through 12-17 has an exact cached source. The 73
  unpinned days were captured at current revisions; their original capture
  cannot be recovered. 2026-10-11, 11-07 and 12-01 were collected.
  `reparse --verify`: 351 of 351 days, 7,125 events, 9 unclassified entries,
  520 warnings, no missing inputs, no zero-event days.
- Phase 2: `seed/distribute.py`; full build 6,560 days, 100,631 events, no
  gaps, `check` 0 problems (site about 281 MB, SQLite about 91 MB, under three
  minutes). 2009-2025 counts match the annual editions.
- Phase 3: GitHub Pages enabled (Actions), `.github/workflows/site.yaml`.
- Phase 4: daily workflow recaptures days 7-10 old (`seed/recapture.py`) and
  then starts the site workflow.
- Phase 5: `tools/mcp_server/`.

## Second editions and PDFs (2026-12-18)

- Maintainer chose second editions for all 17 years. 1,502 entries corrected;
  `seed/annual_edition2.py`, `reference/schema/ANNUAL_EDITION2.md`.
  First editions: git history and the existing `-v1` releases.
- `book/2025` is repinned to the second edition (one excluded entry changed).
- All 17 `archive-<year>-v2` releases are published with verified asset hashes.
  CI run 50414059862 (cc9eb020) passed, including full annual replay.
- A push that rewrites the annual databases exceeds GitHub's upload timeout.
  Upload the blobs in batches to temporary `refs/uploads/*` first.
- `seed.yearbook` commands reject 2013, 2015 and 2019 on the second edition
  (reviews hash first-edition wording); the module is pinned.
- PDFs for 2009-2025 (`reference/yearbook/typeset`, edition date 2026-12-18)
  are attached to the `-v2` releases; all pass `verify.py`. Fonts are in
  `~/.cache/current-events-context/fonts` (not committed). 2026 waits for the
  annual edition.

## 2008 edition (2026-12-18)

- Published with the `annual-series-1.5` profile
  (`reference/overrides/2008-series.json`), then upgraded to a second edition:
  366 days, 2,987 assertions, 51 uncited disclosed as unverified, 235 text
  corrections. Releases `archive-2008-v1` and `archive-2008-v2`.
- 1,830 duplicate files retired after exact-byte and Git checkpoint checks
  (checkpoint 7de0f83b).
- Next in this line is 2005: use `seed.annual_linktext` with config version
  `annual-series-1.6`, one edition with no `annual_edition2` upgrade. 2002 and 2003 need a policy for their missing
  days before any complete-calendar edition.

## 2007 edition (2026-12-18)

- Same process as 2008 (`reference/overrides/2007-series.json`, checkpoint
  29fc9f52): 365 days, 4,098 assertions, 211 uncited disclosed as unverified,
  252 text corrections, 1,825 files retired. Releases `archive-2007-v1`/`-v2`.
- Known source gap: unbalanced brackets on April 18 keep two entries (steel
  works deaths; Euro 2012 hosts) as unclassified evidence, absent from event
  counts and the site. A repair needs a successor extraction profile.
- March 31 and April 1 entries are truncated to the words outside their
  external links (pinned extractor behavior).

## 2006 edition (2026-12-18)

- Same process (`reference/overrides/2006-series.json`, checkpoint fac1c22e):
  365 days, 3,002 assertions, 144 uncited disclosed as unverified, 285 text
  corrections, 1,825 files retired. Releases `archive-2006-v1`/`-v2`.

## Daily catch-up (2026-12-18)

- GitHub starts the scheduled job hours late; a start after midnight UTC used
  to skip a day. `python -m seed.catchup` now selects yesterday plus any day in
  the past week with no file, skipping published years. One failed date no
  longer blocks the others; the job still reports it as failed.

## Known issues

- The pinned extractor drops link words written as part of a sentence. Fixed
  for new editions (annual-series-1.6) and for the site and downloads. The
  published 2006-2025 SQLite, Markdown and PDFs still lack them: 43 entries
  match the rule, in 2006-2012, 2014, 2017, 2024 and 2025. Changing those files
  needs successor editions.
- The rule misses a capitalized title ending a sentence (2012-09-07).
- `seed/wikipedia.py` is pinned by the published editions and, for modern
  dates, falls back to the monthly page when the daily page fetch fails or
  parses empty, which yields flat unpinned output. `seed/layout.py` recovers
  the known case (content below an empty template, seen on 2026-10-11).
  A transient fetch failure can still trigger the fallback.
- GDELT returned 429 during the 10-11 collection; that day has no GDELT block.
- The settle step has not yet run on GitHub; days before its first run stay
  `provisional` until the 2026 annual edition.

## Last verified

- 2026-12-18 local: 108 tests OK; all 17 upgrades verified their first and
  second editions; recovery exports built; distribution build/check 0 problems.
- 2026-12-18 local: 103 tests OK.
- CI run 50392661008 (38d3d12a): verify passed.
- Site run 50392660912: deployed; llms.txt, latest-7d.md and a day file returned 200.
- Run 50393098428: published `consumer-latest`; the MCP store downloaded it and
  searched through 2026-12-17. Not yet tried from an MCP client.
