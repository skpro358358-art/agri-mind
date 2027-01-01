"""Agri Mind API."""
import hashlib

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.api import (
    accuracy,
    admin,
    advisor,
    auth,
    bestmarket,
    compare,
    eway,
    exports,
    gov,
    hscodes,
    me,
    public,
    satellite,
    supply,
    weather,
    world,
)
from app.api.deps import client_ip
from app.core.config import get_settings
from app.core.ratelimit import limiter

DISCLAIMER = "Forecasts are probabilistic estimates, not guaranteed prices. Not financial advice."

_problems = get_settings().validate_for_prod()
if _problems:      # refuse to start a production server with dev secrets, synthetic data or console push
    raise RuntimeError("Production config problems: " + "; ".join(_problems))
app = FastAPI(title="Agri Mind API", version="0.6.0", description=DISCLAIMER)
app.add_middleware(GZipMiddleware, minimum_size=800)        # small payloads for rural networks
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in get_settings().cors_origins.split(",") if o.strip()],
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   allow_headers=["Authorization", "Content-Type", "If-None-Match"], expose_headers=["ETag"])


@app.middleware("http")
async def limits_and_etags(request: Request, call_next):
    if not limiter.allow(f"ip:{client_ip(request)}", 240, 60):
        return Response('{"detail":"Too many requests"}', status_code=429, media_type="application/json")
    resp = await call_next(request)
    if request.method == "GET" and resp.status_code == 200 and request.url.path.startswith("/v1/") \
            and "authorization" not in request.headers:
        body = b"".join([chunk async for chunk in resp.body_iterator])
        etag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers={"ETag": etag})
        headers = {k: v for k, v in resp.headers.items() if k.lower() != "content-length"}
        headers.update({"ETag": etag, "Cache-Control": "public, max-age=300"})
        return Response(body, status_code=200, headers=headers, media_type=resp.media_type)
    return resp


@app.get("/health")
def health() -> dict:
    s = get_settings()
    return {"status": "ok", "env": s.env, "synthetic_data_allowed": s.allow_synthetic_data}


for r in (auth.router, public.router, me.router, advisor.router, bestmarket.router, exports.router, hscodes.router, supply.router, accuracy.router, compare.router, weather.router, world.router, eway.router, gov.router, satellite.router, admin.router):
    app.include_router(r)
