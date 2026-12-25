"""Admin: data-source health, market-name review queue, model versions, notification stats."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.api.deps import CurrentUser, require_admin
from app.core.db import get_conn

router = APIRouter(prefix="/v1/admin", tags=["admin"])


@router.get("/source-health")
def source_health(_: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT s.code, s.name, r.status, r.started_at, r.finished_at, r.rows_loaded, r.rows_rejected, r.error,
                              EXTRACT(EPOCH FROM (now() - r.started_at))/3600
                       FROM ref.data_sources s
                       LEFT JOIN LATERAL (SELECT * FROM raw.ingestion_runs i WHERE i.source_id=s.id ORDER BY started_at DESC LIMIT 1) r ON TRUE
                       WHERE s.is_enabled ORDER BY s.code""")
        out = []
        for code, name, st, start, fin, ok, rej, err, age_h in cur.fetchall():
            health = "never_run" if st is None else ("failed" if st == "FAILED" else ("stale" if age_h and age_h > 36 else "ok"))
            out.append({"source": code, "name": name, "health": health, "last_status": st,
                        "last_run": start.isoformat() if start else None, "rows_loaded": ok, "rows_rejected": rej,
                        "error": err, "hours_since_run": round(float(age_h), 1) if age_h is not None else None})
        return out


@router.get("/alias-queue")
def alias_queue(_: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT a.id, ds.code, a.raw_state, a.raw_district, a.raw_name, a.match_score
                       FROM ref.market_aliases a JOIN ref.data_sources ds ON ds.id=a.source_id
                       WHERE a.market_id IS NULL ORDER BY a.match_score DESC NULLS LAST LIMIT 500""")
        return [{"id": i, "source": s, "state": st, "district": d, "raw_name": n, "best_score": sc}
                for i, s, st, d, n, sc in cur.fetchall()]


@router.get("/models")
def models(_: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT id, target, status, trained_until, created_at, metrics->'champions'
                       FROM ml.model_versions ORDER BY created_at DESC LIMIT 20""")
        return [{"id": i, "target": t, "status": s, "trained_until": tu.isoformat(), "created_at": c.isoformat(),
                 "champions": ch} for i, t, s, tu, c, ch in cur.fetchall()]


@router.get("/forecast-accuracy")
def forecast_accuracy(days: int = 90, _: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    """Live track record from ml.forecast_scores (app.ml.score), per crop and horizon, with "no change" for comparison."""
    from app.ml.score import report
    return {"days": days, "crops": report(conn, max(1, min(days, 730)))}


@router.get("/users")
def users(format: str = "json", _: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    """The user list with phone numbers (admin only). format=csv downloads it for Excel."""
    from app.core.config import get_settings
    from app.users import rows, to_csv
    data = rows(conn, get_settings().phone_enc_key)
    if format == "csv":
        return Response(to_csv(data), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": "attachment; filename=agri-mind-users.csv", "Cache-Control": "no-store"})
    return {"count": len(data), "users": data}


@router.get("/users/summary")
def users_summary(_: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    from app.users import summary
    return summary(conn)


@router.get("/notifications")
def notification_stats(_: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT kind, channel, status, count(*) FROM app.notifications
                       WHERE scheduled_for > now() - interval '7 days' GROUP BY 1,2,3 ORDER BY 1,2,3""")
        return [{"kind": k, "channel": c, "status": s, "count": n} for k, c, s, n in cur.fetchall()]


class AliasResolve(BaseModel):
    market_id: int


@router.post("/alias-queue/{alias_id}")
def resolve_alias(alias_id: int, body: AliasResolve, u: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM ref.markets WHERE id=%s", (body.market_id,))
        if not cur.fetchone():
            raise HTTPException(404, "Market not found")
        cur.execute("""UPDATE ref.market_aliases SET market_id=%s, match_method='MANUAL', reviewed_by=%s, reviewed_at=now()
                       WHERE id=%s RETURNING id""", (body.market_id, u.id, alias_id))
        if not cur.fetchone():
            raise HTTPException(404, "Alias not found")
    conn.commit()
    return {"ok": True}


@router.get("/policy-events")
def policy_events(reviewed: bool | None = None, _: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    sql = """SELECT id, event_type, effective_from, effective_to, value::float, unit, description, source_url,
                    extracted_by, confidence, is_reviewed FROM ext.policy_events"""
    args = []
    if reviewed is not None:
        sql += " WHERE is_reviewed = %s"
        args.append(reviewed)
    with conn.cursor() as cur:
        cur.execute(sql + " ORDER BY effective_from DESC LIMIT 300", args)
        cols = ["id", "event_type", "effective_from", "effective_to", "value", "unit", "description", "source_url",
                "extracted_by", "confidence", "is_reviewed"]
        return [{**dict(zip(cols, r)), "id": str(r[0])} for r in cur.fetchall()]


class PolicyReview(BaseModel):
    approve: bool
    effective_from: date | None = None
    effective_to: date | None = None
    value: float | None = None


@router.post("/policy-events/{event_id}/review")
def review_policy(event_id: str, body: PolicyReview, _: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    """Approve (optionally correcting dates/value) so models may use it, or reject (deletes the candidate)."""
    with conn.cursor() as cur:
        if not body.approve:
            cur.execute("DELETE FROM ext.policy_events WHERE id=%s AND seed_key IS NULL RETURNING id", (event_id,))
        else:
            cur.execute("""UPDATE ext.policy_events SET is_reviewed=TRUE,
                               effective_from=coalesce(%s, effective_from), effective_to=coalesce(%s, effective_to),
                               value=coalesce(%s, value) WHERE id=%s RETURNING id""",
                        (body.effective_from, body.effective_to, body.value, event_id))
        if not cur.fetchone():
            raise HTTPException(404, "Event not found (curated seed events can't be deleted here)")
    conn.commit()
    return {"ok": True}


@router.get("/commodities")
def admin_commodities(_: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT code, name, is_active, sort_order, agmarknet_code, msamb_code, hs_codes, storage_loss_pct_week,
                              max_hold_days, notes FROM ref.commodities ORDER BY sort_order, name""")
        cols = ["code", "name", "is_active", "sort_order", "agmarknet_id", "msamb_code", "hs_codes", "storage_loss_pct_week",
                "max_hold_days", "notes"]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


class CommodityPatch(BaseModel):
    is_active: bool | None = None
    sort_order: int | None = None


@router.patch("/commodities/{code}")
def patch_commodity(code: str, body: CommodityPatch, _: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""UPDATE ref.commodities SET is_active=coalesce(%s, is_active), sort_order=coalesce(%s, sort_order)
                       WHERE code=%s RETURNING code""", (body.is_active, body.sort_order, code))
        if not cur.fetchone():
            raise HTTPException(404, "Unknown commodity")
    conn.commit()
    return {"ok": True}


# ------------------------------------------------------------------ importer rules (export-country module)
class ImporterRuleIn(BaseModel):
    commodity: str
    partner_iso3: str = Field(min_length=3, max_length=3)
    rule_type: str = Field(pattern="^(IMPORT_BAN|IMPORT_DUTY|QUOTA|PHYTO|OTHER)$")
    effective_from: date
    effective_to: date | None = None
    value: float | None = None
    description: str = Field(min_length=5, max_length=500)
    source_url: str = Field(min_length=8, max_length=500)      # a rule without a source is not accepted


@router.get("/importer-rules")
def importer_rules(_: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        cur.execute("""SELECT r.id, c.code, r.partner_iso3, k.name, r.rule_type, r.effective_from, r.effective_to, r.value,
                              r.description, r.source_url, r.is_reviewed
                       FROM ext.importer_rules r JOIN ref.commodities c ON c.id=r.commodity_id
                       JOIN ref.countries k ON k.iso3=r.partner_iso3 ORDER BY r.is_reviewed, r.effective_from DESC""")
        cols = ["id", "commodity", "iso3", "country", "rule_type", "effective_from", "effective_to", "value", "description",
                "source_url", "is_reviewed"]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


@router.post("/importer-rules", status_code=201)
def add_importer_rule(body: ImporterRuleIn, _: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    """Added unreviewed; a second admin action (review) makes it visible to users."""
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM ref.commodities WHERE code=%s", (body.commodity,))
        c = cur.fetchone()
        cur.execute("SELECT 1 FROM ref.countries WHERE iso3=%s", (body.partner_iso3.upper(),))
        if not c or not cur.fetchone():
            raise HTTPException(404, "Unknown commodity or country")
        cur.execute("""INSERT INTO ext.importer_rules (commodity_id, partner_iso3, rule_type, effective_from, effective_to, value,
                           description, source_url) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (c[0], body.partner_iso3.upper(), body.rule_type, body.effective_from, body.effective_to, body.value,
                     body.description, body.source_url))
        rid = cur.fetchone()[0]
    conn.commit()
    return {"id": rid}


@router.post("/importer-rules/{rule_id}/review")
def review_importer_rule(rule_id: int, body: PolicyReview, _: CurrentUser = Depends(require_admin), conn=Depends(get_conn)):
    with conn.cursor() as cur:
        if body.approve:
            cur.execute("""UPDATE ext.importer_rules SET is_reviewed=TRUE, effective_from=coalesce(%s, effective_from),
                               effective_to=coalesce(%s, effective_to), value=coalesce(%s, value) WHERE id=%s RETURNING id""",
                        (body.effective_from, body.effective_to, body.value, rule_id))
        else:
            cur.execute("DELETE FROM ext.importer_rules WHERE id=%s RETURNING id", (rule_id,))
        if not cur.fetchone():
            raise HTTPException(404, "Rule not found")
    conn.commit()
    return {"ok": True}
