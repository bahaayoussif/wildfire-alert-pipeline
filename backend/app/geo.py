"""Which country and continent a point is in, using Natural Earth country borders.

countries.geojson is the Natural Earth 1:50m "Admin 0 - Countries" layer
(public domain, naturalearthdata.com) cut down to each country's name and continent.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import shape

BORDERS = Path(__file__).resolve().parent / "countries.geojson"
COAST_DEG = 0.25  # a point this close to a country (about 25 km) still counts as in it: the borders are simplified
URALS_LON = 60.0  # Natural Earth files all of Russia under Europe


@lru_cache(maxsize=1)
def _borders():
    features = json.loads(BORDERS.read_text())["features"]
    shapes = [shapely.make_valid(shape(f["geometry"])) for f in features]
    return shapely.STRtree(shapes), [f["properties"] for f in features]


def locate(lats, lons) -> list[tuple[str | None, str | None]]:
    """(country, continent) for each point; (None, None) for a point at sea."""
    lats, lons = np.asarray(lats, dtype=float), np.asarray(lons, dtype=float)
    if not len(lats):
        return []
    tree, props = _borders()
    points = shapely.points(lons, lats)
    found = np.full(len(points), -1)
    # Asking each country which points it holds is much faster than asking each point for its country.
    country, at = shapely.STRtree(points).query(tree.geometries, predicate="intersects")
    found[at] = country
    missing = np.flatnonzero(found < 0)
    if len(missing):
        (at, country), distance = tree.query_nearest(points[missing], max_distance=COAST_DEG, return_distance=True, all_matches=False)
        found[missing[at]] = country
    out = []
    for i, lon in zip(found, lons):
        if i < 0:
            out.append((None, None))
            continue
        name, continent = props[i]["name"], props[i]["continent"]
        if name == "Russian Federation" and (lon > URALS_LON or lon < 0):
            continent = "Asia"
        if continent.startswith("Seven seas"):  # small ocean islands
            continent = None
        out.append((name, continent))
    return out
