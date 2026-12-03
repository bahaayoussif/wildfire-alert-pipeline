# Wildfire Alert Pipeline

**Portfolio role:** AI Solution Architect (geospatial)

Takes satellite active-fire detections, groups nearby hot pixels into fire events, ranks them by intensity and shows alerts on a map.

Stack: Python, FastAPI, React (Vite).

## Run it

Backend (Python 3.10+):

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Frontend (Node 18+), in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The dev server forwards `/api` calls to the backend on port 8000.
Interactive API docs are at http://localhost:8000/docs.

Tests:

```bash
cd backend && pytest
```

## Run it with Docker

```bash
docker compose up --build
```

Open http://localhost:8080 (API docs at http://localhost:8000/docs).

Without a FIRMS key this serves the bundled sample. With `FIRMS_MAP_KEY` set in
the environment, or in a `.env` file next to `docker-compose.yml` (git-ignored),
the `fetcher` service downloads real detections at start-up and again every
30 minutes into a volume shared with the backend. Optional settings, with their
defaults: `FIRMS_SOURCE=VIIRS_NOAA20_NRT`, `FIRMS_AREA=world`, `FIRMS_DAYS=7`,
`FIRMS_EVERY_MIN=30`.

## Measured

Measured on an Apple M1 Pro with Docker 29.9 (8 CPUs and 8 GB given to Docker).

- Tests: 4 passed, on the host (Python 3.9.13, about 2 s once imports are cached) and inside the backend container (Python 3.12, 1 s).
- `docker compose up --build` from a cold cache: about 60 s, most of it installing the Python packages. Images: backend 556 MB, frontend 50 MB.
- Both containers start, and every endpoint answers with 200 both directly on port 8000 and through the nginx proxy on port 8080, in under 25 ms each on the bundled sample.
- Bundled sample with default settings (5 km, 24 hours, 3 detections): 165 detections, 6 events (2 high, 2 medium, 2 low), 4 alerts at medium or above, 3,961 MW total.
- Clustering time on synthetic points spread over the globe (half in dense groups of about 50, half scattered), inside the container:

| Detections | Cluster | Summarise | Events |
|-----------:|--------:|----------:|-------:|
| 10,000     | 0.09 s  | 0.02 s    | 100    |
| 50,000     | 0.48 s  | 0.08 s    | 499    |
| 100,000    | 1.14 s  | 0.16 s    | 999    |
| 300,000    | 4.51 s  | 0.45 s    | 3,055  |

The synthetic points are not real fire data; real detections are more tightly packed, which makes clustering slower, as the real run below shows.

Real data, fetched on 2026-12-03 (`VIIRS_NOAA20_NRT`, world, 7 days, 27 November 00:00 to 3 December 09:46 UTC):

- Download: 263,717 detections, 22 MB, in 7 to 26 s over two requests. One fetch used about 260 of the key's 5,000 transactions per 10 minutes.
- 29,258 low-confidence detections are dropped before clustering. With default settings (5 km, 24 hours) the remaining 234,459 form 16,144 events (1,681 high, 3,484 medium, 10,979 low) and 5,165 alerts at medium or above; 49,813 detections are left as isolated noise.
- The time window changes the picture: 12 hours gives 20,555 events, 48 hours 14,747, and ignoring time altogether 13,543.
- Through nginx in Docker: the first `/api/events` after a refresh took 6.8 s (3.7 MB response), repeats 0.25 s, `/api/alerts` 0.1 s. The backend container used about 370 MB of memory.
- The scheduled refresh ran in Docker, and the backend picked up the new file without a restart.

## How it works

- `app/pipeline.py`: FIRMS loading, DBSCAN clustering on great-circle distance and acquisition time, event summaries, severity and alerts. Two detections are neighbours when they are within the grouping distance (default 5 km) and were acquired within the time window (default 24 hours) of each other, so a place that burns on separate days gives separate events while a fire that keeps burning stays one.
- `app/main.py`: `GET /api/summary`, `/api/events`, `/api/alerts`, `/api/detections`. `eps_km`, `window_hours` and `min_samples` are query parameters. The data file is re-read when it changes, and clustered events are kept per setting until then.
- `scripts/fetch_firms.py`: downloads the latest detections, once or on a repeating interval.
- `app/geo.py`: finds the country and continent of each event from real country borders (Natural Earth 1:50m, public domain, stored trimmed in `app/countries.geojson`). The API returns them as `country` and `continent`. On the real run this took 0.1 s for 16,144 events.
- The page: filters for region (continent), country, severity, how recently the event was last seen, and minimum detections apply to both the map and the alerts table. "Visible map area" as the region lists only the alerts in the part of the map you are looking at. The table's rank can be based on total power, detections, radius or recency, and counts among the alerts that pass the filters; click a column heading to reorder, or a row to zoom the map to that event. The API also returns each event's overall `rank` by total radiative power.

## Use real data

The project runs immediately on a small bundled sample. To switch to real data:

Request a free map key from **NASA FIRMS**, then:

```bash
cd backend
FIRMS_MAP_KEY=your_key python scripts/fetch_firms.py --days 7
uvicorn app.main:app --reload
```

Add `--every 30` to keep the script running and refresh every 30 minutes, or run it from cron. With Docker the `fetcher` service does this for you. The API picks up the new file without a restart, and the page refreshes every minute. If a refresh fails, the previous file is kept.

The default source is `VIIRS_NOAA20_NRT`. FIRMS returns at most 5 days per request, so longer ranges are fetched in several requests. On 2026-12-03 `VIIRS_SNPP_NRT` had no data after 2026-11-02 and returned only a header row; the FIRMS data availability page shows which sources are current.

## What is real and what is not

- The bundled detections are **invented, not real fires**. Downloaded detections are real.
- Events still chain. Dense burning seen in a single satellite pass joins into one wide event, and a fire detected again within the time window stays one event for as long as it burns: with the defaults on the 7-day world run the largest event had 1,559 detections, the widest reached 67 km from its centre and the longest ran 145 hours. A shorter window or distance splits them further.
- The page was checked in headless Chrome on the real run, not by a person: it loads without errors, shows all 16,144 events on the map and 5,165 alerts in pages of 50, both dropdowns work, and the map keeps its zoom across the one-minute reload. Events are drawn at their real radius, with a 3-pixel minimum so they stay visible when zoomed out; at world zoom neighbouring events in busy regions still overlap.
- Country and continent come from each event's centre point, so an event that straddles a border is filed under one side only. A point within about 25 km of a coast or border still counts as that country, because the borders are simplified; anything further out is "At sea" (75 events on the real run, mostly offshore gas flares). Continents follow Natural Earth's list per country, except that Russia is split at 60°E; overseas territories such as French Guiana are filed under the parent country's continent. Disputed borders are drawn as Natural Earth draws them.
- Alerts are shown in the page only. Sending them by email, SMS or webhook is the natural next step.
- A week of global VIIRS data is hundreds of thousands of rows. The first request after each refresh, and after each change of the grouping distance or time window, waits for clustering (about 7 s on the real run); restrict the area or the number of days for a more responsive demo.
- Severity thresholds are simple fixed rules, not calibrated against burned-area data.
