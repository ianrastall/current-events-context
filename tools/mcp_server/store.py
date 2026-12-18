"""Read access for the MCP server: the release SQLite bundle plus newer day files.

Standard library only, so it can be tested without the MCP SDK.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sqlite3
import time
import urllib.error
import urllib.request
from pathlib import Path

SITE = "https://ianrastall.github.io/current-events-context/"
RELEASE = "https://github.com/ianrastall/current-events-context/releases/download/consumer-latest/"
MAX_RANGE_DAYS = 31
MAX_AGE = 24 * 3600
ATTRIBUTION = "Source: Wikipedia, Portal:Current events (CC BY-SA 4.0). Not independently verified."


def _download(url):
    request = urllib.request.Request(url, headers={"User-Agent": "current-events-context-mcp/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


class Store:
    def __init__(self, cache=None, fetch=_download):
        self.cache = Path(cache or os.environ.get("CURRENT_EVENTS_CACHE")
                          or Path.home() / ".cache" / "current-events-context")
        self.fetch = fetch

    # -- bundle -----------------------------------------------------------

    def database(self):
        """Path of a verified local bundle, refreshed at most once a day."""
        path = self.cache / "events.sqlite"
        if path.exists() and time.time() - path.stat().st_mtime < MAX_AGE:
            return path
        try:
            sums = dict(reversed(line.split()) for line in self.fetch(RELEASE + "SHA256SUMS").decode().splitlines())
            wanted = sums["events.sqlite"]
            if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != wanted:
                payload = self.fetch(RELEASE + "events.sqlite")
                if hashlib.sha256(payload).hexdigest() != wanted:
                    raise ValueError("Downloaded bundle does not match its checksum")
                self.cache.mkdir(parents=True, exist_ok=True)
                partial = path.with_suffix(".part")
                partial.write_bytes(payload)
                partial.replace(path)
            os.utime(path)
        except (OSError, KeyError):
            if not path.exists():
                raise
        return path

    def _query(self, sql, args=()):
        conn = sqlite3.connect(self.database().resolve().as_uri() + "?mode=ro", uri=True)
        try:
            return conn.execute(sql, args).fetchall()
        finally:
            conn.close()

    def bundle_end(self):
        return self._query("SELECT max(date) FROM days")[0][0]

    # -- days -------------------------------------------------------------

    def day(self, date):
        """Return (date, [events]) or (date, None) when not covered."""
        date = dt.date.fromisoformat(date).isoformat()
        end = self.bundle_end()
        if date > end:
            try:
                data = json.loads(self.fetch(f"{SITE}days/{date[:4]}/{date[5:7]}/{date}.json"))
            except urllib.error.HTTPError as error:
                if error.code == 404:
                    return date, None
                raise
            return date, [(e["category"], " / ".join(e["context"]), e["text"],
                           ", ".join(c["publisher"] or "source" for c in e["citations"])) for e in data["events"]]
        if not self._query("SELECT 1 FROM days WHERE date=?", (date,)):
            return date, None
        return date, self._query(
            "SELECT category, context, text, (SELECT group_concat(coalesce(publisher,'source'), ', ') "
            "FROM citations c WHERE c.event_id=e.id) FROM events e WHERE date=? ORDER BY rowid", (date,))

    def latest_date(self, today=None):
        end = dt.date.fromisoformat(self.bundle_end())
        day = today or dt.datetime.now(dt.timezone.utc).date()
        while day > end:
            if self.day(day.isoformat())[1] is not None:
                return day
            day -= dt.timedelta(days=1)
        return end

    def range_text(self, start, end):
        first, last = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
        if last < first:
            raise ValueError("end precedes start")
        if (last - first).days >= MAX_RANGE_DAYS:
            raise ValueError(f"At most {MAX_RANGE_DAYS} days per call; split the range or use search_events")
        parts = [ATTRIBUTION]
        for offset in range((last - first).days + 1):
            date, events = self.day((first + dt.timedelta(days=offset)).isoformat())
            parts.append(render(date, events))
        return "\n\n".join(parts)

    # -- search -----------------------------------------------------------

    def search(self, query, start=None, end=None, limit=50):
        terms = " ".join('"' + word.replace('"', '""') + '"' for word in query.split())
        if not terms:
            raise ValueError("Empty query")
        rows = self._query(
            "SELECT e.date, e.context, e.text FROM events_fts f JOIN events e ON e.rowid=f.rowid "
            "WHERE events_fts MATCH ? AND e.date >= ? AND e.date <= ? ORDER BY e.date DESC LIMIT ?",
            (terms, start or "0000", end or "9999", max(1, min(int(limit), 200))))
        lines = [f"- {date}: {context + ': ' if context else ''}{text}" for date, context, text in rows]
        return "\n".join([ATTRIBUTION, f"Search covers days through {self.bundle_end()}; newest first."]
                         + (lines or ["No matches."]))


def render(date, events):
    if events is None:
        return f"## {date}\nNot covered."
    lines, category, context = [f"## {date}"], object(), None
    for name, path, text, publishers in events:
        if name != category:
            category, context = name, None
            lines.append(f"### {name or 'Uncategorized'}")
        if path != context:
            context = path
            if path:
                lines.append(f"- {path}")
        lines.append(("  " if path else "") + f"- {text}" + (f" ({publishers})" if publishers else ""))
    return "\n".join(lines)
