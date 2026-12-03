"""Active-fire detections -> clustered fire events -> ranked alerts.

Detections are grouped when they are close in both space and time, so a place
that burns on two separate days gives two events, while a fire that keeps
burning (or spreading) stays one event.

Input is the NASA FIRMS CSV layout (latitude, longitude, acq_date, acq_time,
confidence, frp). FRP is fire radiative power in megawatts: a proxy for intensity.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from sklearn.cluster import DBSCAN
from sklearn.neighbors import radius_neighbors_graph, sort_graph_by_row_values

EARTH_KM = 6371.0088
CONFIDENCE = {"l": "low", "n": "nominal", "h": "high"}  # VIIRS letters; MODIS uses 0-100


def load_detections(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={"acq_time": str, "confidence": str})
    df = df.rename(columns={"latitude": "lat", "longitude": "lon"})
    hhmm = df["acq_time"].str.zfill(4)
    df["acquired"] = pd.to_datetime(df["acq_date"] + " " + hhmm.str[:2] + ":" + hhmm.str[2:])
    conf = df["confidence"].str.lower()
    numeric = pd.to_numeric(conf, errors="coerce")
    df["confidence"] = conf.map(CONFIDENCE).fillna(
        pd.cut(numeric, [-1, 30, 80, 100], labels=["low", "nominal", "high"]).astype(object)).fillna("nominal")
    df["frp"] = pd.to_numeric(df["frp"], errors="coerce").fillna(0.0)
    return df[["lat", "lon", "frp", "confidence", "acquired"]].dropna(subset=["lat", "lon"]).reset_index(drop=True)


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 2 * EARTH_KM * np.arcsin(np.sqrt(a))


def cluster(df: pd.DataFrame, eps_km: float = 5.0, min_samples: int = 3, window_hours: float | None = 24.0,
            drop_low_confidence: bool = True) -> pd.DataFrame:
    """Label each detection with a cluster id (-1 means isolated noise).

    Two detections are neighbours when they are within eps_km of each other and
    were acquired within window_hours of each other. window_hours=None ignores time.
    """
    if drop_low_confidence:
        df = df[df.confidence != "low"]
    df = df.copy()
    if df.empty:
        df["cluster"] = []
        return df
    eps, points = eps_km / EARTH_KM, np.radians(df[["lat", "lon"]].to_numpy())
    if window_hours is None:
        model = DBSCAN(eps=eps, min_samples=min_samples, metric="haversine", algorithm="ball_tree")
        df["cluster"] = model.fit_predict(points)
        return df
    # Every pair within eps_km, then drop the pairs that are too far apart in time.
    near = radius_neighbors_graph(points, eps, mode="distance", metric="haversine", include_self=True).tocoo()
    hours = df["acquired"].to_numpy().astype("datetime64[s]").astype("int64") / 3600
    keep = np.abs(hours[near.row] - hours[near.col]) <= window_hours
    graph = csr_matrix((near.data[keep], (near.row[keep], near.col[keep])), shape=near.shape)
    graph = sort_graph_by_row_values(graph, warn_when_not_sorted=False)
    df["cluster"] = DBSCAN(eps=eps, min_samples=min_samples, metric="precomputed").fit_predict(graph)
    return df


def severity(detections: int, total_frp: float) -> str:
    if detections >= 20 or total_frp >= 500:
        return "high"
    if detections >= 8 or total_frp >= 150:
        return "medium"
    return "low"


def summarise(labelled: pd.DataFrame) -> list[dict]:
    """One row per fire event, most intense first. rank 1 is the highest total FRP."""
    events = []
    for cid, g in labelled[labelled.cluster >= 0].groupby("cluster"):
        lat, lon = float(g.lat.mean()), float(g.lon.mean())
        total = float(g.frp.sum())
        events.append({
            "id": int(cid), "lat": lat, "lon": lon, "detections": int(len(g)),
            "total_frp": total, "max_frp": float(g.frp.max()),
            "radius_km": float(haversine_km(lat, lon, g.lat.to_numpy(), g.lon.to_numpy()).max()),
            "first_seen": g.acquired.min().isoformat(), "last_seen": g.acquired.max().isoformat(),
            "severity": severity(len(g), total),
        })
    events.sort(key=lambda e: -e["total_frp"])
    return [{"rank": i, **e} for i, e in enumerate(events, start=1)]


def alerts(events: list[dict], min_severity: str = "medium") -> list[dict]:
    rank = {"low": 0, "medium": 1, "high": 2}
    return [
        {**e, "message": f"{e['severity'].upper()}: {e['detections']} detections within {e['radius_km']:.1f} km "
                         f"of ({e['lat']:.2f}, {e['lon']:.2f}), {e['total_frp']:.0f} MW total"}
        for e in events if rank[e["severity"]] >= rank[min_severity]
    ]
