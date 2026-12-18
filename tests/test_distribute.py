import datetime as dt
import json
import socket
import sqlite3
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from jsonschema import Draft202012Validator

from seed import distribute, layout, recapture
from seed.extract import extract, fingerprint
from seed.plaintext import entry_text, plain

ROOT = Path(__file__).resolve().parents[1]
RAW = """'''Conflicts'''
*[[War]]
**[[Battle of X|Battle]]
***[[Army]] takes [[Town]]. [https://example.org/a (Reuters)]
*A standalone event. [https://example.org/b (AP)]
"""
URL_A = "https://example.org/a"


def sample():
    source = {"page": "Portal:Current events/2030 January 1", "revision_id": 7,
              "revision_timestamp": "2030-01-02T00:00:00Z", "source_mode": "wikitext",
              "source_sha256": fingerprint(RAW)}
    return extract(RAW, date="2030-01-01", source=source)


class Records(unittest.TestCase):
    def test_golden_records_and_markdown(self):
        recs = distribute.records(sample(), "provisional", None)
        self.assertEqual([r["id"] for r in recs], ["2030-01-01-0-2", "2030-01-01-0-3"])
        self.assertEqual(recs[0]["context"], ["War", "Battle"])
        self.assertIsNone(recs[0]["parent_id"])
        self.assertEqual(recs[0]["citations"], [{"publisher": "Reuters", "url": URL_A}])
        self.assertEqual(recs[1]["context"], [])
        body = distribute.body_markdown(recs, {"unclassified": 0}, urls=True)
        self.assertEqual(body, (
            "## Conflicts\n- War\n  - Battle\n"
            f"    - Army takes Town. ([Reuters](<{URL_A}>))\n"
            "- A standalone event. ([AP](<https://example.org/b>))\n"))
        self.assertIn("(Reuters)", distribute.body_markdown(recs, None, urls=False))

    def test_records_match_schema_and_event_entries(self):
        schema = json.loads((ROOT / "reference/schema/consumer-event.schema.json").read_text(encoding="utf-8"))
        doc = sample()
        recs = distribute.records(doc, "settled", "archive-2030-v1")
        for record in recs:
            Draft202012Validator(schema).validate(record)
        events = sum(e["role"] == "event" for c in doc["categories"] for e in c["entries"])
        self.assertEqual(len(recs), events)


class Build(unittest.TestCase):
    START, END = "2025-03-01", "2025-03-07"

    def build(self, folder):
        with mock.patch.object(socket, "socket", side_effect=AssertionError("network")):
            distribute.build(folder / "site", start=self.START, end=self.END,
                             commit="test", sqlite_path=folder / "events.sqlite")

    def test_offline_build_is_consistent_and_idempotent(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            one, two = Path(a), Path(b)
            self.build(one)
            self.build(two)
            files = sorted(p.relative_to(one / "site") for p in (one / "site").rglob("*") if p.is_file())
            self.assertEqual(files, sorted(p.relative_to(two / "site") for p in (two / "site").rglob("*") if p.is_file()))
            for name in files:
                self.assertEqual((one / "site" / name).read_bytes(), (two / "site" / name).read_bytes(), name)
            self.assertEqual(distribute.check(one / "site"), [])
            # Same anchors as the annual Markdown edition.
            anchors = (ROOT / "2025/2025.md").read_text(encoding="utf-8")
            day = json.loads((one / "site/days/2025/03/2025-03-04.json").read_text(encoding="utf-8"))
            self.assertTrue(day["events"])
            for record in day["events"]:
                self.assertIn(f'<a id="event-{record["id"]}"></a>', anchors)
            conn = sqlite3.connect(one / "events.sqlite")
            try:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 1)
                hits = conn.execute("SELECT count(*) FROM events_fts WHERE events_fts MATCH 'Ukrainian'").fetchone()[0]
                self.assertGreater(hits, 0)
            finally:
                conn.close()


class Settle(unittest.TestCase):
    def test_recapture_writes_beside_and_settles(self):
        day = dt.date(2030, 1, 1)
        meta = {"page": recapture.title_for(day), "revision_id": 9,
                "revision_timestamp": "2030-01-08T00:00:00Z", "source_mode": "wikitext",
                "source_sha256": fingerprint(RAW), "payload": "9.wiki"}
        fetched = types.SimpleNamespace(content=RAW, source_meta=meta)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            written = recapture.recapture(day, fetch=lambda title: fetched, root=root)
            self.assertTrue(written)
            self.assertEqual(recapture.recapture(day, fetch=lambda title: self.fail("refetch"), root=root), [])
            _, doc, status, _ = distribute._resolve_current(day.isoformat(), root)
            self.assertEqual((status, doc["source_page"]["revision_id"]), ("settled", 9))

    def test_recapture_rejects_redirected_page(self):
        meta = {"page": "Portal:Current events/January 2030"}
        fetched = types.SimpleNamespace(content=RAW, source_meta=meta)
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                recapture.recapture(dt.date(2030, 1, 1), fetch=lambda title: fetched, root=Path(folder))


class Layout(unittest.TestCase):
    def test_content_below_empty_template_is_read(self):
        raw = "{{Current events|year=2030|month=1|day=1|content=}}\n<!-- below -->\n" + RAW
        source = dict(sample()["source_page"], source_sha256=fingerprint(raw))
        doc = layout.extract_current(raw, date="2030-01-01", source=source)
        recs = distribute.records(doc, "provisional", None)
        self.assertEqual([r["text"] for r in recs], ["Army takes Town.", "A standalone event."])
        self.assertEqual(doc["source_page"]["source_sha256"], fingerprint(raw))
        self.assertEqual(doc["warnings"][-1]["code"], layout.WARNING)
        self.assertEqual(doc["categories"][0]["entries"][0]["line"], 4)

    def test_ordinary_pages_are_unchanged(self):
        source = sample()["source_page"]
        self.assertEqual(layout.extract_current(RAW, date="2030-01-01", source=source), sample())


class Plaintext(unittest.TestCase):
    CASES = {
        "The Guardian{{'}}s page": "The Guardian's page",
        "at {{conv|45.7|C|F}}.": "at 45.7 \u00b0C.",
        "over {{convert|1.91|e6km2|sqmi}}": "over 1.91 million km2",
        "the {{Interlanguage link|Kumamoto court|ja|\u718a\u672c}} orders": "the Kumamoto court orders",
        "of {{CNY|link=yes|18.2 billion}}": "of CN\u00a518.2 billion",
        "the {{HMS|Astute|S119|6}} sails": "the HMS Astute (S119) sails",
        "worth {{FXConvert|NZL|{{#expr:5000000}}|cursign=NZ$}}": "worth NZ$5000000",
        "A {{M|w|5.4}} quake": "A Mw 5.4 quake",
        "within {{convert|400|nmi|km|abbr=on}} of": "within 400 nmi of",
        "{{convert|4|to|6|ft|m}} waves": "4 to 6 ft waves",
        "Sinks {{ship|IRIS|Dena}} near {{USS|Spruance|DDG-111|6}}.": "Sinks IRIS Dena near USS Spruance (DDG-111).",
        "Reported. {{Dead link|date=July 2019|bot=X}}": "Reported.",
        "[[Era|{{Nihongo|[[Reiwa]]|x}}]] begins": "Reiwa (x) begins",
        "Early reports <!-- unterminated": "Early reports",
        "The [[Nobel Peace Prize]; awarded": "The Nobel Peace Prize]; awarded",
        "Costs {{\u20ac|12 billion}} and {{unheard of|kept words}}": "Costs \u20ac12 billion and kept words",
        "Plain text ( ) stays  as is": "Plain text ( ) stays  as is",
    }

    def test_cases(self):
        for source, expected in self.CASES.items():
            self.assertEqual(plain(source), expected, source)
        self.assertIsNone(plain(None))

    def test_templates_inside_link_labels_are_kept(self):
        raw = ("**China is a [[Currency manipulator|{{nowrap|currency manipulator}}]] with "
               "[[Pound sterling|{{GBP}}]]10 billion near ''{{USS|Spruance}}''. [https://example.org/a (AP)]")
        entry = {"raw": raw, "text": "China is a with 10 billion near.", "links": []}
        text, links = entry_text(entry)
        self.assertEqual(text, "China is a currency manipulator with \u00a310 billion near USS Spruance.")
        self.assertEqual([x["text"] for x in links], ["currency manipulator", "\u00a3"])


if __name__ == "__main__":
    unittest.main()
