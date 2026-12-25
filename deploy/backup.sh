#!/bin/sh
# Nightly logical backup (custom format) at 02:30 local time; keeps 14 days. Restore: see docs/DEPLOYMENT.md.
USER="$1"; DB="$2"
while true; do
  if [ "$(date +%H:%M)" = "02:30" ]; then
    f="/backups/agrimind_$(date +%Y-%m-%d).dump"
    pg_dump -h db -U "$USER" -d "$DB" -Fc -f "$f.tmp" && mv "$f.tmp" "$f" && echo "backup ok $f"
    find /backups -name 'agrimind_*.dump' -mtime +14 -delete
    sleep 60
  fi
  sleep 30
done
