"""FastAPI service: fire events and alerts from the latest detections file.

The data file is re-read whenever it changes on disk, so running
scripts/fetch_firms.py on a schedule keeps the API current without a restart.
Clustered events are kept per setting until the file changes.
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from . import geo, pipeline, sample

DATA = Path(__file__).resolve().parents[1] / "data"
REAL, SAMPLE = DATA / "detections.csv", DATA / "sample_detections.csv"

app = FastAPI(title="Wildfire Alert Pipeline")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
_cache: dict = {}


def data_path() -> Path:
    if os.getenv("DETECTIONS_CSV"):
        return Path(os.environ["DETECTIONS_CSV"])
    return REAL if REAL.exists() else SAMPLE


def detections():
    path = data_path()
    if path == SAMPLE and not SAMPLE.exists():
        sample.make_sample(SAMPLE)
    stamp = (str(path), path.stat().st_mtime)
    if _cache.get("stamp") != stamp:
        _cache.update(stamp=stamp, df=pipeline.load_detections(path), events={})
    return _cache["df"]


def events(eps_km: float, min_samples: int, window_hours: float) -> list[dict]:
    df = detections()  # clears the cached events when the file has changed
    key = (eps_km, min_samples, window_hours)
    if key not in _cache["events"]:
        found = pipeline.summarise(pipeline.cluster(df, eps_km, min_samples, window_hours))
        places = geo.locate([e["lat"] for e in found], [e["lon"] for e in found])
        _cache["events"][key] = [{**e, "country": country, "continent": continent} for e, (country, continent) in zip(found, places)]
    return _cache["events"][key]


@app.get("/api/summary")
def summary():
    df = detections()
    return {"detections": int(len(df)), "from": df.acquired.min().isoformat(), "to": df.acquired.max().isoformat(),
            "total_frp": float(df.frp.sum()), "is_sample": data_path() == SAMPLE}


@app.get("/api/events")
def get_events(eps_km: float = Query(5, gt=0, le=100), min_samples: int = Query(3, ge=2, le=50),
               window_hours: float = Query(24, gt=0, le=240)):
    return {"events": events(eps_km, min_samples, window_hours)}


@app.get("/api/alerts")
def get_alerts(eps_km: float = Query(5, gt=0, le=100), min_samples: int = Query(3, ge=2, le=50),
               window_hours: float = Query(24, gt=0, le=240),
               min_severity: str = Query("medium", pattern="^(low|medium|high)$")):
    return {"alerts": pipeline.alerts(events(eps_km, min_samples, window_hours), min_severity)}


@app.get("/api/detections")
def get_detections(limit: int = Query(3000, ge=1, le=20000)):
    df = detections().nlargest(limit, "frp")
    return {"detections": [{"lat": float(r.lat), "lon": float(r.lon), "frp": float(r.frp), "confidence": r.confidence}
                           for r in df.itertuples()]}
