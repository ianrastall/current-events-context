import datetime as dt
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from seed import annual_access
from seed.catchup import target_dates


def touch(root, day):
    path = root / day[:4] / day[5:7] / (day + ".yaml")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x", encoding="utf-8")


def days(*values):
    return [dt.date.fromisoformat(v) for v in values]


class CatchupTests(unittest.TestCase):
    def test_late_run_collects_the_skipped_day_as_well_as_yesterday(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for n in (25, 26, 27, 28, 29, 30):
                touch(root, f"2026-11-{n}")
            # The run due December 2 started after midnight, on December 3.
            self.assertEqual(days("2026-12-01", "2026-12-02"), target_dates(dt.date(2026, 12, 3), root))

    def test_complete_week_collects_only_yesterday_and_refreshes_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for n in range(1, 9):
                touch(root, f"2026-12-0{n}")
            self.assertEqual(days("2026-12-08"), target_dates(dt.date(2026, 12, 9), root))

    def test_window_is_limited_to_seven_days_oldest_first(self):
        with tempfile.TemporaryDirectory() as directory:
            found = target_dates(dt.date(2026, 12, 9), Path(directory))
        self.assertEqual(days(*[f"2026-12-0{n}" for n in range(2, 9)]), found)

    def test_published_years_are_never_recollected(self):
        published = lambda day, root: Path("edition") if day.startswith("2026") else None
        with tempfile.TemporaryDirectory() as directory, patch.object(annual_access, "published_path", side_effect=published):
            found = target_dates(dt.date(2027, 1, 3), Path(directory))
        self.assertEqual(days("2027-01-01", "2027-01-02"), found)


if __name__ == "__main__":
    unittest.main()
