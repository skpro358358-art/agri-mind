"""Common contract for every data-source connector.

Lifecycle of one run:  fetch() -> raw bytes (archived) -> parse() -> records -> validate() -> load.
Concrete connectors (Agmarknet, data.gov.in, MSAMB, Open-Meteo, ...) arrive in Phase 1 and 2.
"""
from __future__ import annotations

import abc
import hashlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from typing import Any


@dataclass(frozen=True)
class FetchRequest:
    start: date
    end: date
    commodity: str | None = None
    markets: tuple[str, ...] = ()
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class RawPayload:
    content: bytes
    content_type: str
    url: str

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.content).hexdigest()


@dataclass
class PriceRecord:
    """One market-day observation in source vocabulary (resolved to IDs on load)."""
    price_date: date
    raw_state: str
    raw_district: str | None
    raw_market: str
    commodity: str
    variety: str
    grade: str
    arrival_tonnes: float | None
    min_price: float | None
    modal_price: float | None
    max_price: float | None
    is_synthetic: bool = False
    raw: dict[str, Any] = field(default_factory=dict)   # untouched source values, for audit/debug


@dataclass
class ValidationResult:
    record: PriceRecord
    flags: int = 0
    reasons: list[str] = field(default_factory=list)

    @property
    def rejected(self) -> bool:
        return bool(self.flags & QualityFlag.REJECTED)


class QualityFlag:
    REJECTED = 1
    ORDER_SWAPPED = 2
    OUTLIER = 4
    UNIT_SUSPECT = 8
    ARRIVAL_MISSING = 16
    LATE_REPORT = 32
    SOURCE_CONFLICT = 64
    IMPUTED = 128
    DUPLICATE_MERGED = 256


MAX_PLAUSIBLE_PRICE = 100_000.0   # Rs/qtl


def validate_price_record(r: PriceRecord) -> ValidationResult:
    """Row-level checks that need no history. Rolling outlier checks run later in the pipeline."""
    res = ValidationResult(record=r)
    prices = [p for p in (r.min_price, r.modal_price, r.max_price) if p is not None]

    if r.modal_price is None:
        res.flags |= QualityFlag.REJECTED
        res.reasons.append("modal_price missing")
    if any(p < 0 for p in prices):
        res.flags |= QualityFlag.REJECTED
        res.reasons.append("negative price")
    if any(p > MAX_PLAUSIBLE_PRICE for p in prices):
        # Typing errors in the feed (seen: Kalvan 23/12/2024 = 917,588,483; Jalgaon max 373,787). Rs 1,000/kg
        # is above any F&V wholesale price we track; smaller spikes are left to the rolling outlier check.
        res.flags |= QualityFlag.REJECTED
        res.reasons.append(f"price above {MAX_PLAUSIBLE_PRICE:,.0f} Rs/qtl")
    if r.arrival_tonnes is not None and r.arrival_tonnes < 0:
        res.flags |= QualityFlag.REJECTED
        res.reasons.append("negative arrival")
    if r.arrival_tonnes is None:
        res.flags |= QualityFlag.ARRIVAL_MISSING
    if prices and max(prices) > 0 and max(prices) < 100:
        # Onion at < Rs 100/qtl is implausible; very likely Rs/kg typed into Rs/qtl.
        res.flags |= QualityFlag.UNIT_SUSPECT
        res.reasons.append("price < 100 Rs/qtl: possible Rs/kg")
    if r.min_price is not None and r.max_price is not None and r.min_price > r.max_price:
        # Can't be stored (DB check) and can't be fixed without guessing, e.g. Delhi 2008: max 0, min 375.
        res.flags |= QualityFlag.REJECTED
        res.reasons.append("min_price > max_price")
    elif (
        r.min_price is not None and r.modal_price is not None and r.max_price is not None
        and not (r.min_price <= r.modal_price <= r.max_price)
    ):
        res.flags |= QualityFlag.ORDER_SWAPPED
        res.reasons.append("min/modal/max out of order")
    return res


class Connector(abc.ABC):
    """Base class. Subclasses implement fetch and parse; retries and archiving live in the runner."""

    source_code: str             # must match ref.data_sources.code
    max_requests_per_minute: int = 30

    @abc.abstractmethod
    def fetch(self, req: FetchRequest) -> Iterable[RawPayload]:
        """Download raw payloads. Must not transform data."""

    @abc.abstractmethod
    def parse(self, payload: RawPayload) -> Iterable[PriceRecord]:
        """Turn one raw payload into records. Must not invent values (missing stays None)."""

    def run(self, req: FetchRequest) -> tuple[list[ValidationResult], list[RawPayload]]:
        payloads = list(self.fetch(req))
        results = [validate_price_record(r) for p in payloads for r in self.parse(p)]
        return results, payloads
