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

Open http://localhost:8080 (API docs at http://localhost:8000/docs). The
Docker files were written carefully but could not be built in the environment
that produced this project, so treat the first build as a test.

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
- `fetch_firms.py` could not be run from the build environment; check the FIRMS API page if its URL pattern has changed.
- Alerts are shown in the page only. Sending them by email, SMS or webhook is the natural next step.
- A global day of VIIRS data can be hundreds of thousands of rows; clustering all of it takes noticeable time, so restrict the area for a responsive demo.
- Severity thresholds are simple fixed rules, not calibrated against burned-area data.
