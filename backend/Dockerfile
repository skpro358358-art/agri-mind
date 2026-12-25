# API, jobs and notification worker share this image. Tests are not copied in; CI runs them from source.
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Asia/Kolkata
WORKDIR /srv/backend
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 tzdata && rm -rf /var/lib/apt/lists/*
COPY backend/pyproject.toml ./
COPY backend/app ./app
RUN pip install --no-cache-dir ".[ml]" && useradd --create-home --uid 10001 agrimind
# seeds, real snapshots and migrations are read relative to the repo root (/srv)
COPY data/seed /srv/data/seed
COPY data/snapshots /srv/data/snapshots
COPY db /srv/db
RUN mkdir -p /srv/backend/data/raw /srv/reports && chown -R agrimind /srv/backend/data /srv/reports
USER agrimind
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=4)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--proxy-headers", "--forwarded-allow-ips", "*"]
