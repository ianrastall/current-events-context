"""Pinned D+7 recapture of a day's portal page (settle window, AGENTS.md).

Writes a second capture beside the D+1 capture and never touches it. There is
no monthly-page or rendered-HTML fallback: a day that cannot be read from its
own wikitext page stays provisional.

    python -m seed.recapture            # settle days 7-10 days old
    python -m seed.recapture 2026-12-01 # one day
"""
from __future__ import annotations

import calendar
import copy
import datetime as dt
import json
import sys
import time

from seed import replay, source
from seed.layout import extract_current

SETTLE_DAYS = 7
CATCH_UP_DAYS = 4


def title_for(day):
    return f"Portal:Current events/{day.year} {calendar.month_name[day.month]} {day.day}"


def paths(day, root=None):
    """(capture pointer, archive) paths for one settled capture."""
    text = day.isoformat()
    cache = source.CACHE if root is None else root / "reference/sources/wikipedia"
    base = replay.REPO_ROOT if root is None else root
    return (cache / "captures" / f"{text}.d7.json",
            base / "provisional/captures" / text[:4] / text[5:7] / f"{text}.d7.yaml")


def recapture(day, fetch=None, root=None):
    """Return written file paths, or [] when this day needs no work."""
    from seed.annual_access import published_path
    pointer, archive = paths(day, root)
    if archive.exists() or published_path(day.isoformat(), root or replay.REPO_ROOT) is not None:
        return []
    if fetch is None:
        from seed.cli import USER_AGENT
        from seed.wikipedia import fetch_wikitext
        fetch = lambda title: fetch_wikitext(title, USER_AGENT)
    title = title_for(day)
    fetched = fetch(title)
    if fetched is None or fetched.source_meta is None:
        raise ValueError(f"{day}: could not acquire {title}")
    meta = fetched.source_meta
    if meta["page"] != title:
        raise ValueError(f"{day}: acquired page {meta['page']!r} instead of {title!r}")
    identity = {k: meta[k] for k in ("page", "revision_id", "revision_timestamp", "source_mode", "source_sha256")}
    doc = extract_current(fetched.content, date=day.isoformat(), source=identity)
    if not any(e["role"] == "event" for c in doc["categories"] for e in c["entries"]):
        raise ValueError(f"{day}: no events in revision {meta['revision_id']}")
    replay.extraction_validator().validate(doc)
    pointer.parent.mkdir(parents=True, exist_ok=True)
    pointer.write_text(json.dumps(copy.deepcopy(meta), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_text(replay.dump(doc), encoding="utf-8", newline="\n")
    warnings = archive.with_suffix(".warnings.jsonl")
    warnings.write_text("".join(json.dumps(w, ensure_ascii=False) + "\n" for w in doc["warnings"]), encoding="utf-8", newline="\n")
    written = [pointer, archive, warnings]
    if root is None:
        payload = source.CACHE / meta["source_mode"] / meta["payload"]
        written += [p for p in (payload, payload.with_suffix(".json"), payload.with_suffix(".provenance.json")) if p.exists()]
    return written


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    today = dt.datetime.now(dt.timezone.utc).date()
    if args:
        days = [dt.date.fromisoformat(a) for a in args]
        if any((today - d).days < SETTLE_DAYS for d in days):
            raise SystemExit(f"A day settles only {SETTLE_DAYS} days after it happened")
    else:
        days = [today - dt.timedelta(days=n) for n in range(SETTLE_DAYS + CATCH_UP_DAYS - 1, SETTLE_DAYS - 1, -1)]
    failed = 0
    for day in days:
        try:
            written = recapture(day)
        except ValueError as error:
            print(f"error: {error}", file=sys.stderr)
            failed += 1
            continue
        for path in written:
            print(path.relative_to(source.ROOT).as_posix())
        if written:
            time.sleep(1.5)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
