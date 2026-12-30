"""Build data/geo/districts-<STATE>.json: simplified district outlines as SVG paths, for the app's maps.

Source: DataMeet India "Districts/Census_2011/2011_Dist.shp" (github.com/datameet/maps), licence CC BY 2.5 India.
Run once (needs pyshp + shapely, not part of the app):
    python deploy/tools/build_district_map.py <path to datameet/maps>
Census 2011 district boundaries: districts made since 2011 are not split out (Palghar is inside Thane); renamed
districts carry today's name (RENAMED) so they match the app's district names. Each district goes to the state that
holds it today (States/Admin2.shp), so Telangana's districts are in Telangana and Ladakh's in Ladakh.
"""
import json
import math
import sys
from pathlib import Path

import shapefile
from shapely.geometry import shape

RENAMED = {("MH", "Ahmadnagar"): "Ahilyanagar", ("MH", "Aurangabad"): "Chhatrapati Sambhajinagar",
           ("MH", "Osmanabad"): "Dharashiv", ("MH", "Bid"): "Beed", ("KA", "Bijapur"): "Vijayapura",
           ("KA", "Bangalore"): "Bengaluru", ("KA", "Belgaum"): "Belagavi", ("KA", "Gulbarga"): "Kalaburagi",
           ("KA", "Mysore"): "Mysuru", ("KA", "Shimoga"): "Shivamogga", ("KA", "Tumkur"): "Tumakuru",
           ("MP", "East Nimar"): "Khandwa", ("MP", "West Nimar"): "Khargone", ("HR", "Gurgaon"): "Gurugram",
           ("OR", "Baudh"): "Boudh", ("UT", "Hardwar"): "Haridwar"}
# today's state names (States/Admin2.shp) -> the app's state codes
STATE_CODE = {"Andaman & Nicobar": "AN", "Andhra Pradesh": "AP", "Arunachal Pradesh": "AR", "Assam": "AS", "Bihar": "BR",
              "Chandigarh": "CH", "Chhattisgarh": "CT", "Dadra and Nagar Haveli and Daman and Diu": "DN", "Delhi": "DL",
              "Goa": "GA", "Gujarat": "GJ", "Himachal Pradesh": "HP", "Haryana": "HR", "Jharkhand": "JH",
              "Jammu & Kashmir": "JK", "Karnataka": "KA", "Kerala": "KL", "Ladakh": "LA", "Lakshadweep": "LD",
              "Maharashtra": "MH", "Meghalaya": "ML", "Manipur": "MN", "Madhya Pradesh": "MP", "Mizoram": "MZ",
              "Nagaland": "NL", "Odisha": "OR", "Punjab": "PB", "Puducherry": "PY", "Rajasthan": "RJ", "Sikkim": "SK",
              "Telangana": "TG", "Tamil Nadu": "TN", "Tripura": "TR", "Uttar Pradesh": "UP", "Uttarakhand": "UT",
              "West Bengal": "WB"}
WIDTH = 1000          # SVG units across the state
TOL = 0.006           # simplify tolerance in degrees (~600 m)


def main(repo: str) -> None:
    st = shapefile.Reader(f"{repo}/States/Admin2")
    states = [(STATE_CODE[rec["ST_NM"]], shape(s.__geo_interface__)) for s, rec in zip(st.shapes(), st.records())]
    r = shapefile.Reader(f"{repo}/Districts/Census_2011/2011_Dist")
    by_state: dict[str, list] = {}
    for s, rec in zip(r.shapes(), r.records()):
        g = shape(s.__geo_interface__)
        pt = g.representative_point()
        code = next((c for c, sg in states if sg.contains(pt)), None)
        if code is None:                                  # on a coast or border: nearest state
            code = min(states, key=lambda x: x[1].distance(pt))[0]
        by_state.setdefault(code, []).append((rec["DISTRICT"], g.simplify(TOL, preserve_topology=True)))
    for code, feats in sorted(by_state.items()):
        build(code, feats)


def build(code: str, feats: list) -> None:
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
        out.append({"name": RENAMED.get((code, name), name), "census_name": name, "d": "".join(d), "label": [cx, cy]})
    doc = {"state": code, "width": WIDTH, "height": height,
           "projection": {"minx": minx, "maxy": maxy, "k": k, "scale": sc},
           "districts": out,
           "source": "District boundaries: DataMeet India (Census 2011), CC BY 2.5 India"}
    p = Path(__file__).resolve().parents[2] / "data" / "geo" / f"districts-{code}.json"
    p.write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    print(p, len(out), "districts", p.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main(sys.argv[1])
