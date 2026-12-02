"""Invented detections in the FIRMS layout: a few dense fire events plus scattered single pixels."""
from pathlib import Path

import numpy as np
import pandas as pd

# (lat, lon, detections, spread in degrees, mean FRP) - arbitrary points, not real fires
EVENTS = [(-12.4, 131.2, 42, 0.035, 38), (38.6, -121.9, 26, 0.03, 55), (61.3, 99.4, 15, 0.04, 22),
          (-8.9, -63.1, 11, 0.025, 30), (7.6, 21.4, 7, 0.02, 12), (36.9, 26.8, 4, 0.015, 9)]


def make_sample(path: Path, noise: int = 60, seed: int = 0) -> None:
    rng = np.random.default_rng(seed)
    rows = []
    for lat, lon, n, spread, frp in EVENTS:
        for _ in range(n):
            rows.append((lat + rng.normal(0, spread), lon + rng.normal(0, spread), rng.gamma(2.0, frp / 2),
                         rng.choice(["n", "h", "l"], p=[0.6, 0.3, 0.1])))
    for _ in range(noise):  # isolated hot pixels: farm burns, gas flares, false positives
        rows.append((rng.uniform(-50, 65), rng.uniform(-150, 150), rng.gamma(1.5, 3), rng.choice(["n", "l"], p=[0.5, 0.5])))
    df = pd.DataFrame(rows, columns=["latitude", "longitude", "frp", "confidence"]).round({"latitude": 5, "longitude": 5, "frp": 2})
    df["acq_date"] = "2024-08-15"
    df["acq_time"] = [f"{int(h):02d}{int(m):02d}" for h, m in zip(rng.integers(0, 24, len(df)), rng.integers(0, 60, len(df)))]
    path.parent.mkdir(parents=True, exist_ok=True)
    df[["latitude", "longitude", "acq_date", "acq_time", "confidence", "frp"]].to_csv(path, index=False)
