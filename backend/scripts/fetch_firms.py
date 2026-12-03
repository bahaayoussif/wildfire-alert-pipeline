"""Download the latest active-fire detections from NASA FIRMS into data/detections.csv.

Request a free MAP_KEY from the NASA FIRMS website, then:

    FIRMS_MAP_KEY=your_key python scripts/fetch_firms.py --days 7

Add --every 30 to keep running and refresh every 30 minutes (this is what the
Docker "fetcher" service does), or run it once from cron.

The FIRMS "area" API returns at most 5 days per request, so longer ranges are
downloaded in several requests and joined. Check which sources currently have
data at /api/data_availability on the FIRMS site: a satellite can stop
reporting, in which case its source returns only a header row.
"""
import argparse
import datetime as dt
import os
import sys
import time
from pathlib import Path

import httpx

API = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"
MAX_DAYS = 5  # per request, enforced by FIRMS
OUT = Path(__file__).resolve().parents[1] / "data" / "detections.csv"


def fetch(key: str, source: str, area: str, days: int) -> list[str]:
    """Header line followed by one line per detection for the last `days` days (UTC)."""
    start = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=days - 1)
    lines: list[str] = []
    for offset in range(0, days, MAX_DAYS):
        span = min(MAX_DAYS, days - offset)
        res = httpx.get(f"{API}/{key}/{source}/{area}/{span}/{start + dt.timedelta(days=offset)}", timeout=300)
        if res.status_code != 200 or not res.text.startswith("latitude"):
            raise RuntimeError(f"FIRMS answered {res.status_code}: {res.text[:200].strip()}")
        chunk = res.text.splitlines()
        lines += chunk if not lines else chunk[1:]
    return lines


def refresh(key: str, source: str, area: str, days: int) -> int:
    lines = fetch(key, source, area, days)
    if len(lines) < 2:
        raise RuntimeError(f"{source} returned no detections for {area} in the last {days} days")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")  # write then rename, so the API never reads a half-written file
    tmp.write_text("\n".join(lines) + "\n")
    tmp.replace(OUT)
    return len(lines) - 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="VIIRS_NOAA20_NRT")
    parser.add_argument("--area", default="world", help="'world' or west,south,east,north")
    parser.add_argument("--days", type=int, default=1, help="how many days back, including today (UTC)")
    parser.add_argument("--every", type=float, default=0, help="repeat every N minutes instead of running once")
    args = parser.parse_args()
    key = os.getenv("FIRMS_MAP_KEY")
    if not key:
        sys.exit("Set FIRMS_MAP_KEY to your NASA FIRMS map key.")
    if args.days < 1:
        sys.exit("--days must be at least 1.")
    while True:
        try:
            started = time.monotonic()
            count = refresh(key, args.source, args.area, args.days)
            print(f"{dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M}Z wrote {count:,} detections to {OUT} "
                  f"in {time.monotonic() - started:.0f} s", flush=True)
        except (RuntimeError, httpx.HTTPError) as err:  # keep the previous file and try again next round
            message = str(err).replace(key, "<key>")
            if not args.every:
                sys.exit(message)
            print(f"Refresh failed, keeping the previous file: {message}", flush=True)
        if not args.every:
            break
        time.sleep(args.every * 60)
