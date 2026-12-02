"""Active-fire detections -> clustered fire events -> ranked alerts.

Input is the NASA FIRMS CSV layout (latitude, longitude, acq_date, acq_time,
confidence, frp). FRP is fire radiative power in megawatts: a proxy for intensity.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN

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


def cluster(df: pd.DataFrame, eps_km: float = 5.0, min_samples: int = 3, drop_low_confidence: bool = True) -> pd.DataFrame:
    """Label each detection with a cluster id (-1 means isolated noise)."""
    if drop_low_confidence:
        df = df[df.confidence != "low"]
    df = df.copy()
    if df.empty:
        df["cluster"] = []
        return df
    model = DBSCAN(eps=eps_km / EARTH_KM, min_samples=min_samples, metric="haversine", algorithm="ball_tree")
    df["cluster"] = model.fit_predict(np.radians(df[["lat", "lon"]].to_numpy()))
    return df


def severity(detections: int, total_frp: float) -> str:
    if detections >= 20 or total_frp >= 500:
        return "high"
    if detections >= 8 or total_frp >= 150:
        return "medium"
    return "low"


def summarise(labelled: pd.DataFrame) -> list[dict]:
    """One row per fire event, most intense first."""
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
    return sorted(events, key=lambda e: -e["total_frp"])


def alerts(events: list[dict], min_severity: str = "medium") -> list[dict]:
    rank = {"low": 0, "medium": 1, "high": 2}
    return [
        {**e, "message": f"{e['severity'].upper()}: {e['detections']} detections within {e['radius_km']:.1f} km "
                         f"of ({e['lat']:.2f}, {e['lon']:.2f}), {e['total_frp']:.0f} MW total"}
        for e in events if rank[e["severity"]] >= rank[min_severity]
    ]
