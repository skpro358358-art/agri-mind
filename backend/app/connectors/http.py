"""Shared HTTP client: polite rate limiting, retries with backoff, identifiable user agent."""
from __future__ import annotations

import threading
import time

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

USER_AGENT = "AgriMind-DataBot/0.1 (+market-intelligence for farmers; contact: set CONTACT_EMAIL)"


class RateLimiter:
    def __init__(self, per_minute: int):
        self.interval = 60.0 / max(per_minute, 1)
        self._last = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            delay = self._last + self.interval - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self._last = time.monotonic()


class TransientHTTPError(Exception):
    pass


class PoliteClient:
    def __init__(self, per_minute: int = 30, timeout: float = 60.0, transport: httpx.BaseTransport | None = None):
        self.limiter = RateLimiter(per_minute)
        self.client = httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT},
                                   follow_redirects=True, transport=transport)

    @retry(retry=retry_if_exception_type(TransientHTTPError), stop=stop_after_attempt(4),
           wait=wait_exponential(multiplier=2, min=2, max=60), reraise=True)
    def get(self, url: str, params: dict | None = None, headers: dict | None = None) -> httpx.Response:
        self.limiter.wait()
        try:
            r = self.client.get(url, params=params, headers=headers)
        except (httpx.TimeoutException, httpx.TransportError) as e:
            raise TransientHTTPError(str(e)) from e
        if r.status_code in (429, 500, 502, 503, 504):
            raise TransientHTTPError(f"HTTP {r.status_code} for {url}")
        r.raise_for_status()
        return r
