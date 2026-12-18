# HANDOFF

Current state and next work. Durable rules are in `AGENTS.md`; the plan is in
`ROADMAP.md`. Earlier inspection and publication history is in
`reference/history/HANDOFF-2026-H2.md`.

## Corpus state (2026-12-18)

| Years | Form |
|---|---|
| 2009-2025 | Published annual preservation editions (`<YYYY>/<YYYY>.sqlite` + `.md`) |
| 2002-2008 | Daily legacy seeds; exact wikitext cached for every dated revision |
| 2026 | Daily seeds, written by the daily workflow; see Phase 1 |
| 2000 | Parked per-day SQLite experiment (10 days) |

## Maintainer decisions (2026-12-18)

- D1 approved: add a pinned D+7 recapture; a day is `settled` after it.
- D2 approved: publish the distribution site with GitHub Pages (Actions).
- D3, D4: roadmap defaults apply.
- Run the roadmap phases without further check-ins.

## Progress

- Phase 0: done.

## Last verified

- CI run 39821916529: 92 tests and full replay of all 17 annual editions.
- 2026-12-18 local: `python -m unittest discover -s tests`, 92 tests OK.
