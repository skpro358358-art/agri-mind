"""Immutable raw-file archive. Local folder in dev/tests, S3/MinIO in prod (same key layout)."""
from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from app.connectors.base import RawPayload

EXT = {"text/html": "html", "application/json": "json", "text/csv": "csv"}


def object_key(source: str, run_id: str, idx: int, content_type: str) -> str:
    now = datetime.now(UTC)
    return f"{source}/{now:%Y/%m/%d}/{run_id}-{idx:04d}.{EXT.get(content_type, 'bin')}"


class LocalRawStore:
    def __init__(self, root: str | Path):
        self.root = Path(root)

    def put(self, source: str, run_id: str, idx: int, payload: RawPayload) -> str:
        key = object_key(source, run_id, idx, payload.content_type)
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload.content)
        return key


class S3RawStore:
    def __init__(self, endpoint: str, bucket: str, access_key: str, secret_key: str):
        import boto3  # optional dependency (pipelines extra)
        self.bucket = bucket
        self.s3 = boto3.client("s3", endpoint_url=endpoint, aws_access_key_id=access_key,
                               aws_secret_access_key=secret_key)

    def put(self, source: str, run_id: str, idx: int, payload: RawPayload) -> str:
        key = object_key(source, run_id, idx, payload.content_type)
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=payload.content, ContentType=payload.content_type)
        return key
