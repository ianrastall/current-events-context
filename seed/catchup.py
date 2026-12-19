"""Choose the dates a scheduled daily run must collect.

A scheduled run can start a day or more late, so "yesterday" alone skips days.
Print yesterday (UTC) plus any earlier day in the past week that has no daily
file and does not belong to a published annual edition. One date per line,
oldest first.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from seed import annual_access

ROOT = Path(__file__).resolve().parents[1]
LOOKBACK_DAYS = 7


def target_dates(today: dt.date, root: Path = ROOT, lookback: int = LOOKBACK_DAYS) -> list[dt.date]:
    yesterday = today - dt.timedelta(days=1)
    earlier = (yesterday - dt.timedelta(days=n) for n in range(lookback - 1, 0, -1))
    missing = [
        day for day in earlier
        if not (root / f"{day:%Y}" / f"{day:%m}" / f"{day}.yaml").is_file()
        and annual_access.published_path(day.isoformat(), root) is None
    ]
    return [*missing, yesterday]


def main() -> int:
    for day in target_dates(dt.datetime.now(dt.timezone.utc).date()):
        print(day.isoformat())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
