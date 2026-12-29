"""Build data/geo/districts-<STATE>.json: simplified district outlines as SVG paths, for the app's maps.

Source: DataMeet India "Districts/Census_2011/2011_Dist.shp" (github.com/datameet/maps), licence CC BY 2.5 India.
Run once per state (needs pyshp + shapely, not part of the app):
    python deploy/tools/build_district_map.py <path to 2011_Dist> MH Maharashtra
Census 2011 boundaries: districts made since 2011 are not split out (Palghar is inside Thane); renamed districts carry
today's name (RENAMED) so they match the app's district names.
"""
import json
import math
import sys
from pathlib import Path

import shapefile
from shapely.geometry import shape

RENAMED = {"Ahmadnagar": "Ahilyanagar", "Aurangabad": "Chhatrapati Sambhajinagar", "Osmanabad": "Dharashiv",
           "Bid": "Beed", "Amravati": "Amravati"}
WIDTH = 1000          # SVG units across the state
TOL = 0.006           # simplify tolerance in degrees (~600 m)


def main(src: str, code: str, state_name: str) -> None:
    r = shapefile.Reader(src)
    feats = [(rec["DISTRICT"], shape(s.__geo_interface__).simplify(TOL, preserve_topology=True))
             for s, rec in zip(r.shapes(), r.records()) if rec["ST_NM"] == state_name]
    minx = min(g.bounds[0] for _, g in feats); maxx = max(g.bounds[2] for _, g in feats)
    miny = min(g.bounds[1] for _, g in feats); maxy = max(g.bounds[3] for _, g in feats)
    k = math.cos(math.radians((miny + maxy) / 2))          # equirectangular, true scale at mid-latitude
    sc = WIDTH / ((maxx - minx) * k)
    height = round((maxy - miny) * sc)

    def xy(lon, lat):
        return round((lon - minx) * k * sc, 1), round((maxy - lat) * sc, 1)

    out = []
    for name, g in sorted(feats):
        polys = list(g.geoms) if g.geom_type == "MultiPolygon" else [g]
        d = []
        for p in polys:
            pts = [xy(*c) for c in p.exterior.coords]
            d.append("M" + "L".join(f"{x:g},{y:g}" for x, y in pts) + "Z")
        cx, cy = xy(g.representative_point().x, g.representative_point().y)
        out.append({"name": RENAMED.get(name, name), "census_name": name, "d": "".join(d), "label": [cx, cy]})
    doc = {"state": code, "width": WIDTH, "height": height,
           "projection": {"minx": minx, "maxy": maxy, "k": k, "scale": sc},
           "districts": out,
           "source": "District boundaries: DataMeet India (Census 2011), CC BY 2.5 India"}
    p = Path(__file__).resolve().parents[2] / "data" / "geo" / f"districts-{code}.json"
    p.write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(p, len(out), "districts", p.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main(*sys.argv[1:4])
