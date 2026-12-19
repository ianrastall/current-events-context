"""Consumer distribution layer: deterministic, offline, derived only.

See ROADMAP.md section 3 and reference/schema/DISTRIBUTION.md.

    python -m seed.distribute build --out dist/site
    python -m seed.distribute check dist/site
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import yaml

from seed import annual_access, annual_edition2
from seed.linktext import entry_text
from seed.plaintext import plain

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://ianrastall.github.io/current-events-context/"
REPO_URL = "https://github.com/ianrastall/current-events-context"
CONTRACT = "ce-event-1.0"
CURRENT_FROM = 2026  # earlier unpublished years are excluded (roadmap D3)
LICENSE_NAME = "CC BY-SA 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
FEED_DAYS = 30
_Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


# ---------------------------------------------------------------------------
# Input resolution (contract 3.1)
# ---------------------------------------------------------------------------

def years(root=ROOT):
    published = {int(p.stem) for p in annual_access.annual_paths(root)}
    current = {int(p.name) for p in root.glob("[0-9][0-9][0-9][0-9]")
               if int(p.name) >= CURRENT_FROM}
    return sorted(published | current)


def _capture_path(root, day, settled=False):
    name = day + (".d7.yaml" if settled else ".yaml")
    return root / "provisional/captures" / day[:4] / day[5:7] / name


def last_known_date(root, year):
    stems = [p.name[:10] for pattern in (f"{year}/*/*.yaml", f"provisional/captures/{year}/*/*.yaml")
             for p in root.glob(pattern)]
    return max(stems, default=None)


def resolve_year(year, root=ROOT, start=None, end=None):
    """Yield (day, doc, status, edition); doc is None for a gap."""
    path = root / str(year) / f"{year}.sqlite"
    if path.exists() and annual_access.published_path(f"{year}-01-01", root) is not None:
        yield from _resolve_published(year, path, start, end)
        return
    last = last_known_date(root, year)
    if last is None:
        return
    day = dt.date(year, 1, 1)
    while day.isoformat() <= last:
        text = day.isoformat()
        day += dt.timedelta(days=1)
        if (start and text < start) or (end and text > end):
            continue
        yield _resolve_current(text, root)


def _resolve_current(day, root):
    for settled in (True, False):
        path = _capture_path(root, day, settled)
        if path.exists():
            doc = yaml.load(path.read_bytes(), Loader=_Loader)
            return day, doc, "settled" if settled else "provisional", None
    from seed import replay
    if root != ROOT or not replay.seed_path(day).exists():
        return day, None, None, None
    try:
        return day, replay.candidate(day), "provisional", None
    except FileNotFoundError:
        return day, None, None, None


def _resolve_published(year, path, start, end):
    from seed import annual_archive as annual, sqlite_archive
    conn = annual.connect(path, readonly=True)
    try:
        edition = f"archive-{year}-v{annual_edition2.edition(conn)}"
        for (day,) in conn.execute("SELECT date FROM day_ingestions ORDER BY date").fetchall():
            if (start and day < start) or (end and day > end):
                continue
            yield day, sqlite_archive.export_extraction_doc(conn, day), "settled", edition
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Records (contract 3.2)
# ---------------------------------------------------------------------------

def records(doc, status, edition):
    day = doc["date"]
    page = doc["source_page"]
    source = {"page": page["page"], "revision_id": page["revision_id"], "sha256": page["source_sha256"]}
    wikitext = page.get("source_mode", "wikitext") == "wikitext"
    out = []
    for ci, category in enumerate(doc["categories"]):
        by_path = {tuple(e["source_path"]): (i, e) for i, e in enumerate(category["entries"])}
        for ei, entry in enumerate(category["entries"]):
            if entry["role"] != "event":
                continue
            context, parent_id = [], None
            parent = entry["parent_path"]
            while parent is not None:
                index, node = by_path[tuple(parent)]
                if node["role"] == "topic":
                    context.insert(0, entry_text(node, wikitext=wikitext)[0].rstrip(":"))
                elif node["role"] == "event" and parent_id is None:
                    parent_id = f"{day}-{ci}-{index}"
                parent = node["parent_path"]
            text, links = entry_text(entry, wikitext=wikitext)
            if not text:
                continue  # a bullet holding only a comment or maintenance tag
            out.append({
                "id": f"{day}-{ci}-{ei}", "date": day, "category": plain(category["name"]),
                "context": context, "text": text, "parent_id": parent_id,
                "citations": [{"publisher": plain(c.get("publisher")) or None, "url": c["url"]}
                              for c in entry["citations"] if c.get("url")],
                "links": links,
                "source": source, "status": status, "edition": edition})
    return out


def omitted_counts(doc):
    entries = [e for c in doc["categories"] for e in c["entries"]]
    parents = {(i, tuple(e["parent_path"])) for i, c in enumerate(doc["categories"])
               for e in c["entries"] if e["parent_path"] is not None}
    orphans = sum(e["role"] == "topic" and (i, tuple(e["source_path"])) not in parents
                  for i, c in enumerate(doc["categories"]) for e in c["entries"])
    return {"unclassified": sum(e["role"] == "unknown" for e in entries),
            "orphan_topics": orphans, "warnings": len(doc.get("warnings", []))}


# ---------------------------------------------------------------------------
# Renderers (contract 3.4)
# ---------------------------------------------------------------------------

def source_url(page, revision_id):
    query = {"title": page}
    if revision_id:
        query["oldid"] = revision_id
    return "https://en.wikipedia.org/w/index.php?" + urllib.parse.urlencode(query)


def _one_line(text):
    return " ".join(text.split())


def _citations(record, urls):
    if not record["citations"]:
        return ""
    parts = []
    for c in record["citations"]:
        name = c["publisher"] or "source"
        parts.append(f"[{name}](<{c['url']}>)" if urls else name)
    return " (" + ("; " if not urls else ", ").join(parts) + ")"


def body_markdown(recs, omitted, *, urls, level=2):
    """Category headings and nested bullets mirroring the source hierarchy."""
    lines, category, path = [], object(), []
    depth_of = {}
    for r in recs:
        if r["category"] != category:
            category, path = r["category"], []
            lines += ["", "#" * level + " " + (category or "Uncategorized")]
        context = r["context"]
        shared = 0
        while shared < min(len(path), len(context)) and path[shared] == context[shared]:
            shared += 1
        for i in range(shared, len(context)):
            lines.append("  " * i + "- " + _one_line(context[i]))
        path = context
        depth = len(context)
        if r["parent_id"] in depth_of:
            depth = max(depth, depth_of[r["parent_id"]] + 1)
        depth_of[r["id"]] = depth
        lines.append("  " * depth + "- " + _one_line(r["text"]) + _citations(r, urls))
    if omitted and omitted["unclassified"]:
        lines += ["", f"_{omitted['unclassified']} unclassified source item(s) omitted._"]
    return "\n".join(lines).strip() + "\n"


def day_markdown(day, recs, meta, omitted):
    head = (f"# Current events: {day}\n\n"
            f"Source: Wikipedia, [{meta['page']}](<{source_url(meta['page'], meta['revision_id'])}>), "
            f"revision {meta['revision_id']} ({LICENSE_NAME}). Status: {meta['status']}.\n\n")
    return head + body_markdown(recs, omitted, urls=True)


def preamble(title, first, last):
    return (f"# {title}\n\n"
            f"Daily world events from {first} to {last}, from Wikipedia's Current events portal "
            f"({LICENSE_NAME}). Entries keep Wikipedia's wording and are not independently verified. "
            f"Each day with citation links and its pinned revision: {BASE_URL}days/\n")


def rollup_markdown(title, days):
    """days: list of (day, records, omitted) in date order."""
    if not days:
        return preamble(title, "-", "-")
    parts = [preamble(title, days[0][0], days[-1][0])]
    for day, recs, omitted in days:
        parts.append(f"\n## {day}\n\n" + body_markdown(recs, omitted, urls=False, level=3))
    return "".join(parts)


def dumps(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def atom(entries, base_url):
    ns = "http://www.w3.org/2005/Atom"
    ET.register_namespace("", ns)
    feed = ET.Element(f"{{{ns}}}feed")

    def add(parent, tag, text=None, **attrs):
        node = ET.SubElement(parent, f"{{{ns}}}{tag}", attrs)
        node.text = text
        return node

    add(feed, "title", "current-events-context daily digest")
    add(feed, "id", base_url + "feed.xml")
    add(feed, "link", href=base_url + "feed.xml", rel="self")
    add(feed, "updated", max((e["updated"] for e in entries), default="1970-01-01T00:00:00Z"))
    add(add(feed, "author"), "name", "Wikipedia contributors")
    add(feed, "rights", f"{LICENSE_NAME} {LICENSE_URL}")
    for e in entries:
        item = add(feed, "entry")
        add(item, "title", e["title"])
        add(item, "id", e["url"])
        add(item, "link", href=e["url"])
        add(item, "updated", e["updated"])
        add(item, "content", e["content"], type="text")
    return '<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(feed, encoding="unicode") + "\n"


def json_feed(entries, base_url):
    return json.dumps({
        "version": "https://jsonfeed.org/version/1.1",
        "title": "current-events-context daily digest",
        "home_page_url": base_url,
        "feed_url": base_url + "feed.json",
        "authors": [{"name": "Wikipedia contributors"}],
        "items": [{"id": e["url"], "url": e["url"], "title": e["title"],
                   "date_modified": e["updated"], "content_text": e["content"]} for e in entries],
    }, ensure_ascii=False, indent=2) + "\n"


def llms_txt(base_url, day_range, year_list, month_list):
    u = base_url
    lines = [
        "# current-events-context", "",
        "> Day-by-day world events from Wikipedia's Current events portal, for use as LLM context. "
        "Wording is Wikipedia's and not independently verified. " + LICENSE_NAME + ".", "",
        f"Coverage: {day_range[0]} to {day_range[1]}. One day: {u}days/YYYY/MM/YYYY-MM-DD.md (or .json).", "",
        "## Recent",
        f"- [Latest day]({u}latest.md): most recent day, with citation links",
        f"- [Last 7 days]({u}latest-7d.md): publisher names only",
        f"- [Last 30 days]({u}latest-30d.md): publisher names only",
        f"- [Manifest]({u}manifest.json): coverage, gaps and input hashes", "",
        "## Months",
    ]
    lines += [f"- [{m}]({u}months/{m}.md)" for m in month_list]
    lines += ["", "## Years"]
    lines += [f"- [{y}]({u}years/{y}.md): full year, large" for y in year_list]
    lines += ["", "## Data"]
    lines += [f"- [Events {y} (JSON Lines)]({u}data/events-{y}.jsonl): {CONTRACT} records" for y in year_list]
    return "\n".join(lines) + "\n"


def index_html(base_url, day_range, latest_day, latest_markdown):
    dataset = {
        "@context": "https://schema.org", "@type": "Dataset",
        "name": "current-events-context",
        "description": "Day-by-day world events from Wikipedia's Current events portal, packaged for LLM context.",
        "url": base_url, "license": LICENSE_URL,
        "temporalCoverage": f"{day_range[0]}/{day_range[1]}",
        "isBasedOn": "https://en.wikipedia.org/wiki/Portal:Current_events",
        "creator": {"@type": "Organization", "name": "Wikipedia contributors"},
        "distribution": [{"@type": "DataDownload", "encodingFormat": "text/markdown",
                          "contentUrl": base_url + "latest-30d.md"}],
    }
    links = "".join(f'<li><a href="{name}">{name}</a></li>' for name in
                    ("llms.txt", "latest.md", "latest-7d.md", "latest-30d.md", "feed.xml", "feed.json", "manifest.json", "LICENSE.txt"))
    return (
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<title>current-events-context</title>"
        "<link rel=\"alternate\" type=\"application/atom+xml\" href=\"feed.xml\">"
        "<style>body{font:16px/1.5 system-ui,sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem}"
        "pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>"
        "<script type=\"application/ld+json\">" + dumps(dataset).replace("<", "\\u003c") + "</script></head><body>"
        "<h1>current-events-context</h1>"
        "<p>World events, day by day, from Wikipedia's Current events portal. Give your AI model one of these "
        f"addresses, or read the digest below. Coverage {day_range[0]} to {day_range[1]}. "
        f"Text is {LICENSE_NAME}; <a href=\"{REPO_URL}\">source and preservation archive</a>.</p>"
        f"<ul>{links}</ul><h2>Latest: {latest_day}</h2><pre>{html.escape(latest_markdown)}</pre></body></html>\n")


LICENSE_TEXT = f"""The event text on this site is from Wikipedia's Current events portal and is
licensed under Creative Commons Attribution-ShareAlike 4.0 International
({LICENSE_URL}).

Attribution: "Wikipedia contributors, Portal:Current events", with a link to
the pinned revision recorded in each day file and record. Changes made: markup
removed and reformatted; wording is unchanged.
"""


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def git_commit(root):
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def build(out, *, root=ROOT, start=None, end=None, base_url=BASE_URL, commit=None, sqlite_path=None, quiet=True):
    out = Path(out).resolve()
    if out == root or (out.exists() and any(out.iterdir()) and not (out / "manifest.json").exists()):
        raise ValueError("Refusing to replace a directory that is not a previous build")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    days_meta, gaps, year_counts = {}, [], {}
    recent, month_list, year_list = [], [], []
    database = _open_database(sqlite_path) if sqlite_path else None
    for year in years(root):
        year_days, lines = [], []
        for day, doc, status, edition in resolve_year(year, root, start, end):
            if doc is None:
                gaps.append(day)
                continue
            recs = records(doc, status, edition)
            omitted = omitted_counts(doc)
            page = doc["source_page"]
            meta = {"page": page["page"], "revision_id": page["revision_id"], "status": status}
            markdown = day_markdown(day, recs, meta, omitted)
            folder = out / "days" / day[:4] / day[5:7]
            _write(folder / f"{day}.md", markdown)
            _write(folder / f"{day}.json", dumps({
                "date": day, "source": {"page": page["page"], "revision_id": page["revision_id"],
                                        "sha256": page["source_sha256"]},
                "status": status, "events": recs}) + "\n")
            lines += [dumps(r) + "\n" for r in recs]
            year_days.append((day, recs, omitted))
            days_meta[day] = {"sha256": page["source_sha256"], "revision_id": page["revision_id"],
                              "status": status, "edition": edition, "events": len(recs), **omitted}
            updated = page.get("revision_timestamp") or f"{day}T00:00:00Z"
            recent.append((day, recs, omitted, markdown, updated))
            recent = recent[-FEED_DAYS:]
            if database is not None:
                _insert(database, day, meta, recs, edition)
        if not year_days:
            continue
        year_list.append(str(year))
        year_counts[str(year)] = len(lines)
        _write(out / "data" / f"events-{year}.jsonl", "".join(lines))
        _write(out / "years" / f"{year}.md", rollup_markdown(f"Current events: {year}", year_days))
        by_month = defaultdict(list)
        for item in year_days:
            by_month[item[0][:7]].append(item)
        for month, items in by_month.items():
            month_list.append(month)
            _write(out / "months" / f"{month}.md", rollup_markdown(f"Current events: {month}", items))
        if not quiet:
            print(f"{year}: {len(year_days)} days, {len(lines)} events", flush=True)
    if not days_meta:
        raise ValueError("No days resolved; nothing to publish")

    all_days = sorted(days_meta)
    day_range = (all_days[0], all_days[-1])
    latest = recent[-1]
    _write(out / "latest.md", latest[3])
    for count in (7, 30):
        cutoff = (dt.date.fromisoformat(latest[0]) - dt.timedelta(days=count - 1)).isoformat()
        window = [item[:3] for item in recent if item[0] >= cutoff]
        _write(out / f"latest-{count}d.md", rollup_markdown(f"Current events: last {count} days", window))
    entries = [{"title": f"Current events: {item[0]}", "url": f"{base_url}days/{item[0][:4]}/{item[0][5:7]}/{item[0]}.md",
                "updated": item[4], "content": item[3]} for item in reversed(recent)]
    _write(out / "feed.xml", atom(entries, base_url))
    _write(out / "feed.json", json_feed(entries, base_url))
    _write(out / "LICENSE.txt", LICENSE_TEXT)
    _write(out / "llms.txt", llms_txt(base_url, day_range, year_list, month_list))
    _write(out / "index.html", index_html(base_url, day_range, latest[0], latest[3]))
    build_id = hashlib.sha256(dumps([CONTRACT, sorted((d, v["sha256"], v["status"]) for d, v in days_meta.items())]).encode()).hexdigest()
    _write(out / "manifest.json", json.dumps({
        "contract": CONTRACT, "build_id": build_id, "generator_commit": commit or git_commit(root),
        "license": LICENSE_NAME, "license_url": LICENSE_URL, "coverage": list(day_range),
        "gaps": gaps, "years": year_counts, "days": days_meta}, ensure_ascii=False, indent=1) + "\n")
    if database is not None:
        _close_database(database)
    return {"days": len(days_meta), "events": sum(year_counts.values()), "gaps": gaps}


# ---------------------------------------------------------------------------
# Lean SQLite
# ---------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE days(date TEXT PRIMARY KEY, page TEXT NOT NULL, revision_id INTEGER, status TEXT NOT NULL, edition TEXT);
CREATE TABLE events(rowid INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, date TEXT NOT NULL REFERENCES days(date),
  category TEXT, context TEXT NOT NULL, text TEXT NOT NULL, parent_id TEXT);
CREATE INDEX events_date ON events(date);
CREATE TABLE citations(event_id TEXT NOT NULL, ord INTEGER NOT NULL, publisher TEXT, url TEXT NOT NULL, PRIMARY KEY(event_id, ord));
CREATE TABLE links(event_id TEXT NOT NULL, ord INTEGER NOT NULL, text TEXT NOT NULL, target TEXT NOT NULL, PRIMARY KEY(event_id, ord));
CREATE VIRTUAL TABLE events_fts USING fts5(text, context, category, content='events', content_rowid='rowid');
PRAGMA user_version = 1;
"""


def _open_database(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    return conn


def _insert(conn, day, meta, recs, edition):
    conn.execute("INSERT INTO days VALUES(?,?,?,?,?)", (day, meta["page"], meta["revision_id"], meta["status"], edition))
    for r in recs:
        conn.execute("INSERT INTO events(id,date,category,context,text,parent_id) VALUES(?,?,?,?,?,?)",
                     (r["id"], day, r["category"], " / ".join(r["context"]), r["text"], r["parent_id"]))
        conn.executemany("INSERT INTO citations VALUES(?,?,?,?)",
                         [(r["id"], i, c["publisher"], c["url"]) for i, c in enumerate(r["citations"])])
        conn.executemany("INSERT INTO links VALUES(?,?,?,?)",
                         [(r["id"], i, x["text"], x["target"]) for i, x in enumerate(r["links"])])


def _close_database(conn):
    conn.execute("INSERT INTO events_fts(events_fts) VALUES('rebuild')")
    conn.commit()
    conn.execute("VACUUM")
    conn.close()


# ---------------------------------------------------------------------------
# Check
# ---------------------------------------------------------------------------

def check(out, *, root=ROOT, base_url=BASE_URL):
    """Verify a built site: schema, counts, reconciliation and links."""
    from jsonschema import Draft202012Validator
    out = Path(out)
    validator = Draft202012Validator(json.loads((ROOT / "reference/schema/consumer-event.schema.json").read_text(encoding="utf-8")))
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    problems, ids = [], set()
    for year, expected in manifest["years"].items():
        count, per_day = 0, defaultdict(int)
        with open(out / "data" / f"events-{year}.jsonl", encoding="utf-8") as handle:
            for line in handle:
                record = json.loads(line)
                error = next(validator.iter_errors(record), None)
                if error:
                    problems.append(f"{record.get('id')}: {error.message}")
                if record["id"] in ids:
                    problems.append(f"duplicate id {record['id']}")
                ids.add(record["id"])
                if any(mark in part for part in [record["text"], *record["context"]] for mark in ("{{", "}}", "[[", "<!--")):
                    problems.append(f"{record['id']}: leftover markup")
                per_day[record["date"]] += 1
                count += 1
        if count != expected:
            problems.append(f"{year}: {count} records, manifest says {expected}")
        for day, meta in manifest["days"].items():
            if day.startswith(year) and per_day[day] != meta["events"]:
                problems.append(f"{day}: {per_day[day]} records, manifest says {meta['events']}")
        path = root / year / f"{year}.sqlite"
        if path.exists():
            conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
            try:
                low, high = min(per_day), max(per_day)
                source = conn.execute("SELECT count(*) FROM extraction_entries WHERE role='event' AND date BETWEEN ? AND ?", (low, high)).fetchone()[0]
            finally:
                conn.close()
            if source != count:
                problems.append(f"{year}: {count} records, annual edition has {source} events")
    for name in ("llms.txt", "index.html"):
        text = (out / name).read_text(encoding="utf-8")
        text = re.sub(r"<pre>.*?</pre>", "", text, flags=re.S)
        targets = re.findall(r"\]\((" + re.escape(base_url) + r"[^)]*)\)", text)
        targets += [base_url + t for t in re.findall(r'href="(?!https?:)([^"]+)"', text)]
        for target in targets:
            if not (out / target[len(base_url):]).is_file():
                problems.append(f"{name}: broken link {target}")
    ET.parse(out / "feed.xml")
    json.loads((out / "feed.json").read_text(encoding="utf-8"))
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m seed.distribute", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out", type=Path, default=ROOT / "dist/site")
    b.add_argument("--sqlite", type=Path, default=ROOT / "dist/events.sqlite")
    b.add_argument("--start")
    b.add_argument("--end")
    b.add_argument("--base-url", default=BASE_URL)
    c = sub.add_parser("check")
    c.add_argument("out", type=Path, nargs="?", default=ROOT / "dist/site")
    args = parser.parse_args(argv)
    if args.command == "build":
        summary = build(args.out, start=args.start, end=args.end, base_url=args.base_url,
                        sqlite_path=args.sqlite, quiet=False)
        print(f"Built {summary['days']} days, {summary['events']} events, {len(summary['gaps'])} gaps: {summary['gaps'][:10]}")
        return 0
    problems = check(args.out)
    for problem in problems[:50]:
        print(problem)
    print(f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
