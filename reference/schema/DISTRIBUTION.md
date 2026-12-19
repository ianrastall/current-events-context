# Distribution contract (`ce-event-1.0`)

The distribution layer is derived output for people and their models. It is
built offline by `python -m seed.distribute build`, never edited by hand, never
committed, and never written back to any input. Record schema:
`consumer-event.schema.json`.

## Input resolution, per date

1. Published annual edition (`seed.annual_access`): `settled`, edition
   `archive-<year>-v1`.
2. D+7 capture `provisional/captures/<y>/<m>/<date>.d7.yaml`: `settled`.
3. D+1 capture `provisional/captures/<y>/<m>/<date>.yaml`: `provisional`.
4. Offline reparse of the cached source: `provisional`.
5. Otherwise a gap, listed in `manifest.json`.

Unpublished years before 2026 are excluded. Flat legacy seed text is never
used; GDELT is not distributed.

## Records

- One record per `role: event` entry. Ancestor topics become `context`
  (outermost first). `parent_id` is the nearest ancestor event, else null.
- `id` is `<date>-<category index>-<entry index>`, matching the annual
  Markdown anchors. Permanent once `settled`; may change while `provisional`.
- `text` is the source wording. No correction or model output. Markup that
  extraction retains is rendered to plain text (`seed/plaintext.py`, frozen
  because second annual editions embed it):
  templates show their own arguments without unit conversion or live
  expansion, and maintenance tags and comments are dropped. Entries that use
  templates are projected again from the retained source line, because the
  pinned extractor erases templates inside link labels and italics. External
  link labels that are part of a sentence are kept (`seed/linktext.py`; see
  `ANNUAL_LINKTEXT.md`). A bullet with no text left is not a record.
- Fixed key order, absent values `null` or `[]`, UTF-8, LF, ordered by date
  then source position.
- Unclassified entries, orphan topics and warnings are not records; per-date
  counts are in `manifest.json`.

## Files

`index.html`, `llms.txt`, `latest.md`, `latest-7d.md`, `latest-30d.md`,
`days/<y>/<m>/<date>.md` and `.json`, `months/<y-m>.md`, `years/<y>.md`,
`data/events-<y>.jsonl`, `feed.xml` (Atom), `feed.json`, `manifest.json`,
`LICENSE.txt`. The lean SQLite bundle (`events`, `citations`, `links`, `days`,
FTS5 `events_fts`, `user_version` 1) is built to `dist/events.sqlite` and
published as a release asset.

Day files carry citation URLs; rollups carry publisher names only.

## License

The text is Wikipedia content under CC BY-SA 4.0, with attribution through the
pinned revision link. It is not CC0, unlike the repository code.
