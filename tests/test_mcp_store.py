import datetime as dt
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from seed import distribute
from tools.mcp_server import store as mcp_store


class StoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        folder = Path(cls.temp.name)
        distribute.build(folder / "site", start="2025-03-01", end="2025-03-05",
                         commit="test", sqlite_path=folder / "events.sqlite")
        bundle = (folder / "events.sqlite").read_bytes()
        newer = json.dumps({"events": [{"category": "Sports", "context": [], "text": "Newer thing.",
                                        "citations": [{"publisher": "AP", "url": "https://example.org"}]}]})

        def fetch(url):
            if url.endswith("SHA256SUMS"):
                return f"{hashlib.sha256(bundle).hexdigest()}  events.sqlite\n".encode()
            if url.endswith("events.sqlite"):
                return bundle
            if url.endswith("2025-03-06.json"):
                return newer.encode()
            raise AssertionError(url)

        cls.store = mcp_store.Store(cache=folder / "cache", fetch=fetch)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_range_spans_bundle_and_newer_days(self):
        text = self.store.range_text("2025-03-04", "2025-03-06")
        self.assertIn("Haidar Hashem", text)
        self.assertIn("- Newer thing. (AP)", text)
        self.assertIn("CC BY-SA", text)

    def test_search_and_limits(self):
        self.assertIn("2025-03-04", self.store.search('Ukrainian "pipeline'))
        with self.assertRaises(ValueError):
            self.store.range_text("2025-01-01", "2025-03-01")
        with self.assertRaises(ValueError):
            self.store.search("   ")

    def test_latest_date_without_newer_days(self):
        self.assertEqual(self.store.latest_date(today=dt.date(2025, 3, 5)), dt.date(2025, 3, 5))

    def test_bad_download_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            broken = mcp_store.Store(cache=folder, fetch=lambda url:
                                     b"0" * 64 + b"  events.sqlite\n" if url.endswith("SHA256SUMS") else b"x")
            with self.assertRaises(ValueError):
                broken.database()


if __name__ == "__main__":
    unittest.main()
