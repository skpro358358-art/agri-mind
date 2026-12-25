"""Agmarknet 2.0 reference data (states, districts with LGD codes, commodities, varieties, grades).

Verified 2026-12-20 against https://api.agmarknet.gov.in/v1/ (backs the agmarknet.gov.in site):
  OPEN, no login:   GET location/state?page=N   (36 states with nested districts + LGD codes)
                    GET commodities?page=N      (609 commodities with varieties, grades, units, names)
  LOGIN REQUIRED:   GET market                  (403 "Authorization header missing")
  CAPTCHA REQUIRED: POST dashboard-data/        (all price/arrival reports)

Because the price/arrival reports sit behind a CAPTCHA, Agri Mind does NOT scrape them.
Price history comes from data.gov.in (the official open feed of the same data), arrivals from
MSAMB / bulk files, and we request official API access from DMI (see docs/DATA_SOURCES.md).
"""
from __future__ import annotations

from dataclasses import dataclass

from app.connectors.http import PoliteClient

BASE = "https://api.agmarknet.gov.in/v1/"
ONION_COMMODITY_ID = 23


@dataclass
class District:
    agmarknet_id: int
    lgd_code: int | None
    name: str


@dataclass
class State:
    agmarknet_id: int
    lgd_code: int | None
    name: str
    districts: list[District]


def parse_states(payload: dict) -> list[State]:
    out = []
    for s in payload.get("states", []):
        out.append(State(
            agmarknet_id=s["id"], lgd_code=s.get("state_lg_code"), name=s["state_name"].strip(),
            districts=[District(d["id"], d.get("district_lg_code"), d["district_name"].strip())
                       for d in s.get("districts", [])],
        ))
    return out


def fetch_states(client: PoliteClient | None = None) -> list[State]:
    client = client or PoliteClient(per_minute=10)
    states, page = [], 1
    while True:
        data = client.get(BASE + "location/state", params={"page": page}).json()
        states.extend(parse_states(data))
        if not data.get("pagination", {}).get("next_page"):
            return states
        page += 1


def fetch_commodity(commodity_id: int = ONION_COMMODITY_ID, client: PoliteClient | None = None) -> dict:
    client = client or PoliteClient(per_minute=10)
    page = 1
    while True:
        data = client.get(BASE + "commodities", params={"page": page}).json()
        for c in data.get("data", []):
            if c["id"] == commodity_id:
                return c
        if not data.get("pagination", {}).get("next_page"):
            raise LookupError(f"commodity {commodity_id} not found")
        page += 1
