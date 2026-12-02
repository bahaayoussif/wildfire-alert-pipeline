"""Download the latest active-fire detections from NASA FIRMS into data/detections.csv.

Request a free MAP_KEY from the NASA FIRMS website, then:

    FIRMS_MAP_KEY=your_key python scripts/fetch_firms.py --source VIIRS_SNPP_NRT --days 1

Run it on a schedule (cron, or a loop with sleep) to keep the alerts current.
The URL pattern follows the FIRMS "area" API as documented at the time of
writing and has not been called from this project's test suite, so check the
FIRMS API page if the request fails.
"""
import argparse
import os
import sys
from pathlib import Path

import httpx

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="VIIRS_SNPP_NRT")
    parser.add_argument("--area", default="world", help="'world' or west,south,east,north")
    parser.add_argument("--days", type=int, default=1, help="1 to 10")
    args = parser.parse_args()
    key = os.getenv("FIRMS_MAP_KEY")
    if not key:
        sys.exit("Set FIRMS_MAP_KEY to your NASA FIRMS map key.")
    url = f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/{args.source}/{args.area}/{args.days}"
    res = httpx.get(url, timeout=120)
    res.raise_for_status()
    if "latitude" not in res.text[:200]:
        sys.exit(f"Unexpected response: {res.text[:200]}")
    out = Path(__file__).resolve().parents[1] / "data" / "detections.csv"
    out.write_text(res.text)
    print(f"Wrote {res.text.count(chr(10)) - 1:,} detections to {out}")
