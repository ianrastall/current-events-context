# Second annual editions (`annual-edition-2.0`)

Approved by the maintainer on 2026-12-18. A second edition corrects the
*projected text* of a published annual edition. Schema, sources, links,
citations, reviews, roles and structure are unchanged.

## Why

The pinned extractor keeps unsupported templates verbatim, and erases any
template inside a link label or italics, losing words and currency symbols.
`seed/plaintext.py` renders the retained source line deterministically and
offline: templates show their own arguments without unit conversion or live
expansion, and maintenance tags and comments are dropped.

## Contents of a second edition

- The first-edition database with corrected `extraction_entries.text` and a
  rebuilt `archive_events_fts`.
- Table `edition_corrections(date, category_ord, ord, previous_text, text)`.
- Input role `edition_correction`: `publication/<year>-edition-2.json`, with
  the first edition's database, Markdown and logical-content hashes.
- Snapshots of the renderer, the migration code and this contract.

Factual reviews and the publication manifest still describe the first
edition. Review hashes are checked against the recovered first edition.

## Verification

`python -m seed.annual_edition2 verify <year>/<year>.sqlite` removes the
additions from a temporary copy, requires its logical content to match the
recorded first edition, runs that edition's own frozen verifier on it,
recomputes the corrections and requires that nothing else differs. It blocks
network access as the first-edition verifiers do. `render` reproduces the
first-edition Markdown byte for byte before applying the same corrections.

The first editions remain available as `archive-<year>-v1` releases and in git
history. They are not byte-recoverable from a second-edition file; its logical
content is.
