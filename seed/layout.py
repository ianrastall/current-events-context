"""Successor handling for portal pages the pinned extractor reads as empty.

Some daily pages leave `{{Current events|...|content=}}` empty and put the day
below the template. `seed.extract` is pinned by the published annual editions,
so this wraps it for unpublished days instead of changing it.
"""
from __future__ import annotations

import re

import mwparserfromhell as mw

from seed.extract import extract, fingerprint

WARNING = "CONTENT_OUTSIDE_TEMPLATE"


def _empty_template(raw):
    """The sole Current events template, if it is empty and bullets follow it."""
    found = [t for t in mw.parse(raw).filter_templates()
             if re.fullmatch(r"\s*current\s+events\s*", str(t.name), re.I) and t.has("content")]
    if len(found) != 1 or re.sub(r"<!--.*?-->", "", str(found[0].get("content").value), flags=re.S).strip():
        return None
    markup = str(found[0])
    start = raw.find(markup)
    if start < 0 or not re.search(r"^\s*[*:]+", raw[start + len(markup):], re.M):
        return None
    return markup


def view(raw):
    """The text the extractor reads: an empty wrapper template blanked."""
    markup = _empty_template(raw)
    return raw if markup is None else raw.replace(markup, "\n" * markup.count("\n"), 1)


def extract_current(raw, *, date, source, overrides=None):
    markup = _empty_template(raw)
    if markup is None:
        return extract(raw, date=date, source=source, overrides=overrides)
    if fingerprint(raw) != source["source_sha256"]:
        raise ValueError("Extraction payload does not match pinned source hash")
    if overrides:
        raise ValueError("Overrides are not supported for this page layout")
    # Blank the template but keep its line count, so source line numbers hold.
    body_text = view(raw)
    doc = extract(body_text, date=date, source=dict(source, source_sha256=fingerprint(body_text)))
    doc["source_page"]["source_sha256"] = source["source_sha256"]
    for warning in doc["warnings"]:
        warning["source_sha256"] = source["source_sha256"]
    doc["warnings"].append({"code": WARNING, "date": date, "source_page": source["page"],
                            "revision_id": source["revision_id"], "source_sha256": source["source_sha256"],
                            "category": None, "source_path": None, "line": 1, "raw": markup,
                            "interpretation": None, "resolution": "deterministic_source_rule",
                            "message": "Day content follows an empty Current events template; read from the page body"})
    return doc


def recover_daily_page(day, fallback, fetch):
    """Prefer the day's own page when the pinned fetcher skipped over it.

    `fallback` is the fetcher's result; `fetch` maps a title to a WikiFetch.
    Returns a replacement result, or `fallback` unchanged.
    """
    import calendar

    from seed.extract import legacy_view
    from seed.wikipedia import WikiDayResult

    if day.year < 2004 or (fallback is not None and fallback.revision_id is not None):
        return fallback
    title = f"Portal:Current events/{day.year} {calendar.month_name[day.month]} {day.day}"
    fetched = fetch(title)
    if fetched is None or fetched.source_meta is None or _empty_template(fetched.content) is None:
        return fallback
    meta = fetched.source_meta
    identity = {k: meta[k] for k in ("page", "revision_id", "revision_timestamp", "source_mode", "source_sha256")}
    doc = extract_current(fetched.content, date=day.isoformat(), source=identity)
    events = legacy_view(doc)
    if not any(events.values()):
        return fallback
    return WikiDayResult(categories=events, source_title=title, revision_id=fetched.revision_id,
                         source_meta=meta, archive=doc)
