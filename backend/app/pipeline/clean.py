"""Row cleaning: validation, source-specific checks, and merging same-day duplicates.

Nothing is invented. Missing values stay missing, every change is flagged, and rejected rows are kept
(with reasons) for the audit trail.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable

from app.connectors.base import PriceRecord, QualityFlag, ValidationResult, validate_price_record

ExtraCheck = Callable[[PriceRecord], list[str]]


def _key(r: PriceRecord):
    return (r.price_date, r.raw_state, r.raw_district, r.raw_market, r.commodity, r.variety, r.grade)


def merge_group(group: list[ValidationResult]) -> ValidationResult:
    """Merge several reports for the same market/day/variety/grade (e.g. two sub-auctions).

    arrival = sum; min = min; max = max; modal = arrival-weighted mean (plain mean if no arrivals).
    """
    if len(group) == 1:
        return group[0]
    recs = [g.record for g in group]
    arrivals = [r.arrival_tonnes for r in recs]
    total = sum(a for a in arrivals if a is not None) if any(a is not None for a in arrivals) else None
    mins = [r.min_price for r in recs if r.min_price is not None]
    maxs = [r.max_price for r in recs if r.max_price is not None]
    modals = [(r.modal_price, r.arrival_tonnes) for r in recs if r.modal_price is not None]
    if modals and all(w for _, w in modals):
        modal = sum(p * w for p, w in modals) / sum(w for _, w in modals)
    else:
        modal = sum(p for p, _ in modals) / len(modals) if modals else None
    base = recs[0]
    merged = PriceRecord(
        price_date=base.price_date, raw_state=base.raw_state, raw_district=base.raw_district,
        raw_market=base.raw_market, commodity=base.commodity, variety=base.variety, grade=base.grade,
        arrival_tonnes=total, min_price=min(mins) if mins else None,
        modal_price=round(modal, 2) if modal is not None else None, max_price=max(maxs) if maxs else None,
        is_synthetic=any(r.is_synthetic for r in recs),
        raw={"merged_from": [r.raw for r in recs]},
    )
    res = validate_price_record(merged)
    res.flags |= QualityFlag.DUPLICATE_MERGED
    res.reasons.append(f"merged {len(group)} same-day reports")
    for g in group:
        res.flags |= g.flags & ~QualityFlag.REJECTED
    return res


def clean(records: Iterable[PriceRecord], extra_checks: Iterable[ExtraCheck] = ()) -> tuple[list[ValidationResult], list[ValidationResult]]:
    """Return (accepted, rejected). Accepted rows may still carry warning flags."""
    checks = list(extra_checks)
    accepted_groups: dict[tuple, list[ValidationResult]] = defaultdict(list)
    rejected: list[ValidationResult] = []
    for rec in records:
        res = validate_price_record(rec)
        for chk in checks:
            reasons = chk(rec)
            if reasons:
                res.flags |= QualityFlag.REJECTED
                res.reasons.extend(reasons)
        (rejected.append(res) if res.rejected else accepted_groups[_key(rec)].append(res))
    accepted = []
    for g in accepted_groups.values():
        m = merge_group(g)
        (rejected if m.rejected else accepted).append(m)
    return accepted, rejected
