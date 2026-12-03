import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from app import geo, pipeline
from app.main import SAMPLE, app

client = TestClient(app)


def frame(points):
    return pd.DataFrame({"lat": [p[0] for p in points], "lon": [p[1] for p in points], "frp": [p[2] for p in points],
                         "confidence": "nominal", "acquired": pd.Timestamp("2024-08-15 12:00")})


def test_haversine_one_degree_of_latitude():
    assert abs(pipeline.haversine_km(0, 0, 1, 0) - 111.2) < 0.2


def test_cluster_groups_close_points_and_leaves_noise():
    close = [(10.0 + i * 0.005, 20.0, 50.0) for i in range(5)]  # about 0.5 km apart
    labelled = pipeline.cluster(frame(close + [(40.0, -100.0, 5.0)]), eps_km=2, min_samples=3)
    assert labelled.cluster.tolist() == [0, 0, 0, 0, 0, -1]
    events = pipeline.summarise(labelled)
    assert len(events) == 1 and events[0]["detections"] == 5 and events[0]["total_frp"] == 250.0
    assert events[0]["severity"] == "medium" and events[0]["radius_km"] < 2


def test_cluster_splits_the_same_place_burning_on_different_days():
    df = frame([(10.0 + i * 0.005, 20.0, 50.0) for i in range(8)])
    df["acquired"] = [pd.Timestamp("2024-08-15 12:00")] * 4 + [pd.Timestamp("2024-08-18 12:00")] * 4
    assert pipeline.cluster(df, eps_km=2, min_samples=3, window_hours=24).cluster.tolist() == [0] * 4 + [1] * 4
    assert pipeline.cluster(df, eps_km=2, min_samples=3, window_hours=None).cluster.tolist() == [0] * 8
    # passes 12 hours apart chain into one continuing event
    df["acquired"] = [pd.Timestamp("2024-08-15 00:00") + pd.Timedelta(hours=12 * i) for i in range(8)]
    assert pipeline.cluster(df, eps_km=2, min_samples=3, window_hours=24).cluster.tolist() == [0] * 8


def test_locate_uses_country_borders():
    places = geo.locate([48.85, -23.55, 62.0, 55.75, 0.0, 51.95], [2.35, -46.63, 129.7, 37.6, -140.0, 1.35])
    assert places[:2] == [("France", "Europe"), ("Brazil", "South America")]
    assert places[2] == ("Russian Federation", "Asia") and places[3] == ("Russian Federation", "Europe")  # split at the Urals
    assert places[4] == (None, None)  # open Pacific
    assert places[5][0] == "United Kingdom"  # just off the coast still counts
    assert geo.locate([], []) == []


def test_load_handles_viirs_letters_and_modis_numbers(tmp_path):
    path = tmp_path / "f.csv"
    path.write_text("latitude,longitude,acq_date,acq_time,confidence,frp\n1,2,2024-08-15,0930,h,10\n3,4,2024-08-15,45,20,5\n")
    df = pipeline.load_detections(path)
    assert df.confidence.tolist() == ["high", "low"]
    assert str(df.acquired[1]) == "2024-08-15 00:45:00"


def test_api_finds_the_sample_events(monkeypatch):
    monkeypatch.setenv("DETECTIONS_CSV", str(SAMPLE))  # ignore any downloaded data/detections.csv
    s = client.get("/api/summary").json()
    assert s["is_sample"] and s["detections"] > 100
    events = client.get("/api/events").json()["events"]
    assert 5 <= len(events) <= 7 and events[0]["severity"] == "high"
    frps = [e["total_frp"] for e in events]
    assert frps == sorted(frps, reverse=True)
    assert [e["rank"] for e in events] == list(range(1, len(events) + 1))
    assert events[0]["country"] == "Australia" and events[0]["continent"] == "Oceania"
    alerts = client.get("/api/alerts", params={"min_severity": "high"}).json()["alerts"]
    assert alerts and all(a["severity"] == "high" and a["message"].startswith("HIGH") for a in alerts)
    assert alerts[0]["rank"] == 1
    assert client.get("/api/alerts", params={"min_severity": "extreme"}).status_code == 422
