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

## Measured

Measured on an Apple M1 Pro with Docker 29.9 (8 CPUs and 8 GB given to Docker).

- Tests: 4 passed, on the host (Python 3.9.13, about 2 s once imports are cached) and inside the backend container (Python 3.12, 1 s).
- `docker compose up --build` from a cold cache: about 60 s, most of it installing the Python packages. Images: backend 556 MB, frontend 50 MB.
- Both containers start, and every endpoint answers with 200 both directly on port 8000 and through the nginx proxy on port 8080, in under 25 ms each on the bundled sample.
- Bundled sample with default settings (5 km, 3 detections): 165 detections, 6 events (2 high, 2 medium, 2 low), 4 alerts at medium or above, 3,961 MW total.
- Clustering time on synthetic points spread over the globe (half in dense groups of about 50, half scattered), inside the container:

| Detections | Cluster | Summarise | Events |
|-----------:|--------:|----------:|-------:|
| 10,000     | 0.05 s  | 0.02 s    | 100    |
| 50,000     | 0.24 s  | 0.08 s    | 499    |
| 100,000    | 0.56 s  | 0.16 s    | 999    |
| 300,000    | 1.84 s  | 0.49 s    | 3,055  |

The synthetic points are not real fire data; real detections are more tightly packed, which can make clustering slower.

## How it works

- `app/pipeline.py`: FIRMS loading, DBSCAN clustering on great-circle distance, event summaries, severity and alerts.
- `app/main.py`: `GET /api/summary`, `/api/events`, `/api/alerts`, `/api/detections`. The data file is re-read when it changes.
- `scripts/fetch_firms.py`: downloads the latest detections.

## Use real data

The project runs immediately on a small bundled sample. To switch to real data:

Request a free map key from **NASA FIRMS**, then:

```bash
cd backend
FIRMS_MAP_KEY=your_key python scripts/fetch_firms.py --source VIIRS_SNPP_NRT --days 1
uvicorn app.main:app --reload
```

Run the fetch script on a schedule (for example every 15 minutes with cron). The API picks up the new file without a restart, and the page refreshes every minute.

## What is real and what is not

- The bundled detections are **invented, not real fires**.
- `fetch_firms.py` has not been run against the live FIRMS API (no map key was available); check the FIRMS API page if its URL pattern has changed.
- The page was checked only as far as nginx serving the built files and the API calls behind it; the map itself was not checked in a browser.
- Alerts are shown in the page only. Sending them by email, SMS or webhook is the natural next step.
- A global day of VIIRS data can be hundreds of thousands of rows. Events are recomputed on every `/api/events` and `/api/alerts` request (only the loaded file is cached), which took about 2.3 s per request at 300,000 synthetic rows, so restrict the area for a responsive demo.
- Severity thresholds are simple fixed rules, not calibrated against burned-area data.
