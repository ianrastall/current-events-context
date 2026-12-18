# ROADMAP: consumer distribution layer

Status: Phases 0-5 implemented 2026-12-18; see `HANDOFF.md` for what has been
verified. Phase 6 waits for 2026 to close.

This file is the working plan for making the archive usable by people and
their LLMs. It is written so a fresh session can pick up any phase without
re-deriving the design. Durable rules stay in `AGENTS.md`; progress notes go
in `HANDOFF.md`. When a phase is finished, mark it done here and record the
checks that actually ran in `HANDOFF.md`.

## 1. Problem

The repository has a strong preservation layer and no consumer layer.

- Annual editions (2009-2025) are excellent archival containers, but they are
  hard to hand to an LLM. `2025.sqlite` is 39 MB, mostly embedded source
  bytes. `2025.md` is about 664k tokens, and roughly half of that is
  per-event boilerplate ("Archived source account.", anchors, disclaimers).
- 2026, the most valuable year for "events after the model's cutoff", lives in
  daily legacy-shape YAML seeds. These flatten hierarchy and drop citations.
  Only 57 of 348 days also have a structured `extraction-1.0` capture.
- There is no stable URL, feed, index or query interface. "Point them at the
  repo" is the only mechanism.

## 2. Decision summary

Keep the preservation layer exactly as it is. Add one new derived layer,
**distribution**, built offline and deterministically from `extraction-1.0`
documents. Deploy it as a static site on GitHub Pages; do not commit it to `main`.

| Format | Role | Why |
|---|---|---|
| Markdown | What LLMs and people read | LLMs parse Markdown best per token; nested bullets mirror the portal's own hierarchy |
| JSON Lines (`ce-event-1.0`) | Canonical machine record, one event per line | Streamable, append-friendly, readable from any language, loads straight into SQLite/DuckDB/pandas |
| SQLite (lean, FTS5) | Query bundle and MCP backend | One file, full-text search, Datasette-compatible; no embedded source blobs |
| `llms.txt` | Entry point for LLM tools | The emerging convention for "here is what to read" |
| Atom + JSON Feed | Daily digest subscription | Works in every feed reader and many automation tools |
| JSON-LD | Only as `schema.org/Dataset` markup on the landing page | Makes the dataset findable by search engines. Not used for event records: schema.org `Event` models scheduled events, not news, and `@context` wastes tokens |
| YAML | Not a distribution format | Slower, ambiguous typing, worse for machines than JSON and worse for LLMs than Markdown. Remains internal (seeds, captures) only |

Measured costs (2025, `chars / 4` approximation):

| Rendering | Day (median) | 30 days | Year |
|---|---:|---:|---:|
| Existing annual Markdown | - | - | ~664k |
| Lean, publisher names only | ~880 | ~22k | ~328k |
| Lean, with citation URLs | ~1,330 | ~34k | ~496k |

2021 is the heaviest year measured: about 547k tokens for the lean year. Every
rolling window fits comfortably in a current context window.

## 3. Distribution contract (to be frozen in Phase 2)

### 3.1 Input resolution (per date, first match wins)

1. Published annual edition: `seed.annual_access.extraction(day)`.
   Status `settled`. Edition id from the annual publication manifest.
2. Structured capture: `provisional/captures/<YYYY>/<MM>/<YYYY-MM-DD>.yaml`.
   Status `provisional`.
3. Offline reparse candidate from the source cache (`python -m seed reparse`
   output). Status `provisional`.
4. Otherwise the date is a gap. Record it in `manifest.json`. Never fall back
   to legacy flat seeds, and never fetch from the network inside the build.

### 3.2 Event record `ce-event-1.0` (one JSON object per line)

```json
{"id":"2025-03-04-0-2","date":"2025-03-04","category":"Armed conflicts and attacks",
 "context":["Hezbollah–Israel conflict","Israeli invasion of Lebanon"],
 "text":"An Israeli drone strike in Tyre, Lebanon, kills ...",
 "parent_id":null,
 "citations":[{"publisher":"Times of Israel","url":"https://..."}],
 "links":[{"text":"Tyre","target":"Tyre, Lebanon"}],
 "source":{"page":"Portal:Current events/2025 March 4","revision_id":1279149783,"sha256":"..."},
 "status":"settled","edition":"archive-2025-v1"}
```

Rules:

- Only `role: event` entries become records. Topics become `context` (ancestor
  topic texts, outermost first). `parent_id` is set only when an event is
  nested under another event.
- `id` is `<date>-<category_ord>-<entry_ord>`. This deliberately matches the
  existing anchors in the annual Markdown (`event-2025-03-04-0-2`), so every
  record links back to its preservation edition.
- IDs are permanent once `status` is `settled`. A provisional day can be
  recaptured at a later revision, so its IDs may change.
- `text` is the source wording unchanged. No correction, summarization or
  model output ever enters this layer.
- Key order is fixed as shown. Absent values are `null` or `[]`, never omitted.
  UTF-8, LF, one record per line, ordered by `date, category_ord, entry_ord`.
- Orphan topics, unclassified fragments and warnings are not records. Their
  counts per date go in `manifest.json` so consumers know they exist.
- Schema file: `reference/schema/consumer-event.schema.json`.

### 3.3 Site layout (build output, `dist/site/`, ignored by Git)

```
index.html                      landing page: latest digest + schema.org/Dataset JSON-LD
llms.txt                        index for LLM tools (llmstxt.org format)
latest.md                       most recent day
latest-7d.md, latest-30d.md     rolling windows, publisher names only
days/YYYY/MM/YYYY-MM-DD.md      one day, with citation URLs
days/YYYY/MM/YYYY-MM-DD.json    {"date", "source", "status", "events": [...]}
months/YYYY-MM.md               publisher names only
years/YYYY.md                   publisher names only
data/events-YYYY.jsonl          ce-event-1.0 records
feed.xml, feed.json             Atom 1.0 and JSON Feed 1.1, last 30 days
manifest.json                   build id, generator commit, per-date input sha256,
                                status, counts, gaps, license
LICENSE.txt                     CC BY-SA 4.0 notice and attribution rule
```

The all-years `events.sqlite` is a release asset, not a Pages file, because
it will exceed the 100 MB Pages file limit.

### 3.4 Markdown shape

```
# Current events: 2025-03-04

Source: Wikipedia, Portal:Current events/2025 March 4, revision 1279149783 (CC BY-SA 4.0). Status: settled.

## Armed conflicts and attacks
- Hezbollah–Israel conflict
  - Israeli invasion of Lebanon
    - An Israeli drone strike in Tyre, Lebanon, kills ... ([Times of Israel](https://...))
```

Rolling files and rollups begin with one short preamble: what this is, the
date range, that entries are Wikipedia's wording and not independently
verified, and the license. Keep it to a few sentences, not paragraphs.

### 3.5 Licensing

The repository is CC0, but the distributed text is Wikipedia content under
CC BY-SA 4.0. Every distribution file carries the license and attribution via
the pinned revision link. `manifest.json` and `LICENSE.txt` state this
explicitly. Do not label distribution output CC0.

## 4. Salvage map

| Asset | Decision |
|---|---|
| `seed` acquisition, `seed.extract`, source cache, `extraction-1.0` | Keep. This is the foundation of the distribution layer |
| Annual editions 2009-2025, `seed.annual_*`, preservation tooling | Keep, frozen. Distribution reads them through `seed.annual_access` only |
| `provisional/captures/` daily structured captures | Keep. Primary input for the current year |
| Legacy daily seeds `<YYYY>/<MM>/*.yaml` | Keep writing for now (existing schema contract). They are not a distribution input. Revisit after the 2026 annual edition |
| 2002-2008 seeds (all have cached wikitext) | Leave for the preservation pipeline. Join distribution when their editions publish (or by decision D3) |
| `expanded/` synthesis 2.2, `reference/deep-research/` (40 days) | Park. Valuable but manual and does not scale daily. Not a distribution input |
| `2000/` per-day SQLite multi-source experiment (10 days), `seed.multisource`, `seed.sqlite_archive` per-day mode | Park. Superseded by the annual model |
| `book/`, `reference/yearbook/`, print/PDF, physical inscription | Park. Optional derivatives |
| `diagnose_monthly_page.py`, `diagnostic_output.html`, `filepaths.txt` | Remove in Phase 0 (unreferenced outside history) |
| `HANDOFF.md` (3,051 lines) | Move verbatim to history in Phase 0; start a short current-state handoff |

"Park" means: no deletion, no new work, not loaded by default, and excluded
from distribution.

## 5. Decisions needed from the maintainer

D1 and D2 were approved on 2026-12-18; D3 and D4 follow their defaults.

- **D1, settle window (blocks Phase 4).** The daily run captures a day about
  two hours after it ends, while the portal page keeps changing for days.
  Proposal: keep the D+1 capture for freshness, add a pinned recapture at D+7,
  and mark a day `settled` after the D+7 capture. This changes the
  source/revision policy, so it needs explicit approval. Default without
  approval: every current-year day stays `provisional` until its annual edition.
- **D2, GitHub Pages (blocks Phase 3 deployment).** Enable Pages with source
  "GitHub Actions". Public URL would be
  `https://ianrastall.github.io/current-events-context/`.
- **D3, pre-2009 years.** Default: excluded until their preservation editions
  publish. Alternative: include reparse candidates as `provisional`.
- **D4, parked layers.** Default: park as described. Alternative: archive them
  to a separate branch to shrink the working tree.

## 6. Phases

Each step lists files and an acceptance check. Do not start a phase before the
previous phase's checks pass. Never use `--commit` or `--push` collection
flags in this work.

### Phase 0: clean start (small)

1. Move `HANDOFF.md` verbatim to `reference/history/HANDOFF-2026-H2.md`. Write a
   new `HANDOFF.md` of at most about 80 lines: corpus state table (which years
   are annual editions, which are seeds, known 2026 gaps), pointer to this
   roadmap, last verified CI run.
   Check: `git diff --stat` shows a rename plus a new file; old content
   byte-identical (`git show HEAD:HANDOFF.md | sha256sum` equals the moved file).
   Check that no test or embedded contract reads `HANDOFF.md` by path; one
   fixture asserts a source hash, so run the test suite.
2. Remove `diagnose_monthly_page.py`, `diagnostic_output.html`, `filepaths.txt`.
   Check: `grep -r` finds no remaining references outside history files.
3. Add `dist/site/` to `.gitignore` if not already covered by `dist/`.
4. Check: `python -m unittest discover -s tests` passes. Commit and push.

### Phase 1: close 2026 input coverage (network, acquisition layer)

Facts as of 2026-12-18: 348 daily seeds; 275 have a cached pinned revision;
73 have `wikipedia_revision_id: null`; missing dates 2026-10-11, 2026-11-07,
2026-12-01 (`python -m seed plan 2026-01-01 2026-12-17`).

1. `python -m seed cache 2026-01-01 2026-12-17` to confirm all pinned revisions
   are cached (no-op where present).
2. Unpinned days: `python -m seed cache 2026-01-01 2026-12-17 --capture-unpinned`.
   This records current revisions as new inputs and does not change the daily
   files. This is the documented policy; note in HANDOFF that those days'
   original capture cannot be recovered.
3. Missing dates: `python -m seed date <day> --no-overwrite` for each of the
   three dates, without `--commit`.
4. `python -m seed reparse 2026-01-01 2026-12-17 --output-root provisional/extraction-v1`.
   Check: `report.json` lists zero skipped dates; warnings counted and
   summarized in HANDOFF.
5. Commit the new cached inputs and captures (inputs are immutable once
   committed). Do not commit regenerated legacy seeds.

### Phase 2: distribution builder (offline, the core work)

New module `seed/distribute.py`; CLI `python -m seed.distribute build --out dist/site`
and `python -m seed.distribute check dist/site`.

1. `resolve(day) -> (doc, status, edition)` implementing section 3.1.
2. `records(doc, status, edition) -> list[dict]` implementing section 3.2.
   Write `reference/schema/consumer-event.schema.json` (JSON Schema 2020-12,
   `additionalProperties: false`).
3. Renderers: day Markdown (with URLs), rollup Markdown (publisher only),
   day JSON, yearly JSONL, `llms.txt`, Atom, JSON Feed, `manifest.json`,
   `LICENSE.txt`, minimal static `index.html` with Dataset JSON-LD. Use the
   standard library only (no template engine); `json.dumps(..., ensure_ascii=False,
   separators=(",", ":"))` for JSONL.
4. `build_sqlite(out)` producing `events.sqlite`: tables `events`, `citations`,
   `links`, `days`; FTS5 over `text`, `context`, `category`; `PRAGMA
   user_version` set to the contract version. Built into `dist/`, not `dist/site/`.
5. Tests in `tests/test_distribute.py` using existing fixtures in
   `tests/fixtures/` plus one small annual-edition fixture:
   - golden output for one day (Markdown, JSON, JSONL lines);
   - every input `role: event` entry appears exactly once; record count per
     date equals event-entry count per date (leaf reconciliation);
   - all records validate against the schema;
   - IDs match the annual Markdown anchor scheme for a published day;
   - building twice gives byte-identical output (idempotence);
   - the build runs with sockets disabled (offline check);
   - every link in `llms.txt` and `index.html` resolves to a built file.
6. Full build over 2009-2026; `check` reports counts per year matching the
   annual README table (for example 2025: 5,453 records).
   Record build time and site size in HANDOFF.
7. Document the contract in `reference/schema/DISTRIBUTION.md` (copy section 3
   of this file, then keep it authoritative there) and add the distribution
   layer rules to `AGENTS.md`.

### Phase 3: publish (needs D2)

1. New workflow `.github/workflows/site.yaml`: on push to `main` and on
   `workflow_dispatch`; checkout, `python -m seed.distribute build`,
   `python -m seed.distribute check`, `actions/upload-pages-artifact`,
   `actions/deploy-pages`. Permissions: `pages: write`, `id-token: write`.
2. Release asset: a `consumer-latest` release carrying `events.sqlite` and
   `events-all.jsonl` with SHA-256 checksums, replaced monthly (separate
   workflow job on schedule). Keep the annual `archive-*` releases untouched.
3. README: add a short "Use with an LLM" section at the top with the three
   URLs most people need (`latest-7d.md`, `latest-30d.md`, `llms.txt`), a
   copy-paste prompt line, and the feed URL. Keep preservation detail below it.
4. Check: fetch the deployed `llms.txt`, `latest-7d.md` and one day JSON with
   `curl`; validate the feeds (Atom via a parser, JSON Feed against its spec
   fields); confirm content types.

### Phase 4: daily automation

1. Extend `daily_update.yaml` so the push it makes triggers `site.yaml`
   (it already pushes to `main`; confirm that a push from `GITHUB_TOKEN`
   does not trigger workflows; if not, call the site workflow with
   `workflow_call` or `gh workflow run` from the daily job).
2. If D1 is approved: add a D+7 recapture job that runs `seed date <day-7>`
   into a new pinned capture without overwriting the D+1 capture, and teach
   `resolve()` to prefer the newest capture and to mark it `settled`.
   Requires a capture-naming change in `seed.source`/`seed.replay`; write
   tests first.
3. Check: two consecutive scheduled runs update `latest.md` and the feed
   with no manual step.

### Phase 5: MCP server (optional, high value for LLM users)

`tools/mcp_server/server.py`, stdio transport, official `mcp` Python SDK, pinned
in a separate `tools/mcp_server/requirements.txt` so the core pipeline stays lean.

- Tools: `recent_events(days=7)`, `get_day(date)`, `get_range(start, end)`,
  `search_events(query, start=None, end=None, limit=50)`.
- Backend: downloads `events.sqlite` from the `consumer-latest` release on
  first use, verifies its SHA-256, caches it locally, and refreshes daily
  from the Pages day JSON for dates newer than the bundle.
- README snippet for adding it to Claude Desktop / Claude Code.
- Check: unit tests against a fixture database; one manual run with an MCP
  client.

### Phase 6: 2026 annual edition (early 2027)

Run the existing preservation pipeline for 2026 once the year closes and the
D+7 window has passed for December 31. After publication, 2026 days resolve
through `seed.annual_access` and become `settled` automatically. Then decide
whether to stop writing legacy daily seeds for 2027 (schema governance applies).

## 7. Work suitable for Gemini deep research

Only tasks that need the open web. Anything computable from the cached sources
stays with Claude, because it is faster and exact there. Save each report as
Markdown under `reference/distribution/research/` and note it in HANDOFF.
These are inputs to judgment, not specifications.

- **G1, LLM ingestion survey (informs Phase 3 sizes; non-blocking).** Prompt:
  "As of December 2026, how do ChatGPT, Claude, Gemini, Perplexity and common
  open-source agents fetch user-supplied URLs? For each: maximum fetched size
  or truncation behavior, whether raw Markdown/JSON/llms.txt files are
  fetched as-is, whether GitHub Pages and raw.githubusercontent.com are
  reachable, and adoption status of llms.txt and MCP server registries. Cite
  primary documentation for every claim and mark anything unverified."
  Output: `reference/distribution/research/G1-ingestion.md`.
- **G2, related datasets (non-blocking).** Prompt: "Survey existing structured
  datasets derived from Wikipedia's Current Events portal (for example the
  WCEP summarization dataset) and comparable open daily news-event datasets.
  For each: coverage dates, format, license, identifiers, maintenance status.
  Note any identifier schemes worth interoperating with." Output:
  `reference/distribution/research/G2-related.md`.
- **G3, editorial evidence for the 2026 edition (Phase 6, optional).** Use the
  existing `llm_prompt.txt` / `reference/expansion/inputs.py` workflow for
  uncited 2026 assertions once the year's extraction is frozen.

## 8. Out of scope

- Model-written summaries in the distribution layer. A future "monthly
  synthesis" product would be a separate, clearly labeled synthesis artifact
  with its own model and input provenance (see `AGENTS.md`, Synthesis).
- GDELT in distribution output. It is not revision-pinned; keep it in the
  archive layer only.
- Rewriting or re-rendering published annual editions.
