# Database Backup, Restore & Migration Guide

## 1. PostgreSQL Backup

Use `deploy/scripts/backup_postgres.sh` to create a compressed custom-format dump (`pg_dump -Fc`) with a SHA-256 checksum:

```bash
chmod +x deploy/scripts/backup_postgres.sh deploy/scripts/restore_postgres.sh
./deploy/scripts/backup_postgres.sh
# Output: ./backups/tracepilot_<UTC_TIMESTAMP>.dump (+ .sha256)
```

Schedule automated daily backups via cron or systemd timer and copy `.dump` + `.sha256` files off-host to encrypted object storage.

## 2. PostgreSQL Restore & Post-Restore Verification

1. Verify the checksum and restore into the running `postgres` container:
   ```bash
   ./deploy/scripts/restore_postgres.sh ./backups/tracepilot_20261207T000000Z.dump
   ```
2. Restart `backend` so connection pools and caches reinitialize cleanly:
   ```bash
   docker compose -f docker-compose.prod.yml restart backend
   ```
3. Verify `/health` returns `200 OK` and check row counts:
   ```bash
   curl -f https://tracepilot.example.com/health
   ```

## 3. Schema Migrations & Rollback

- Forward migration (runs automatically on `backend` container startup):
  ```bash
  docker compose -f docker-compose.prod.yml exec backend alembic upgrade head
  ```
- Roll back the latest migration:
  ```bash
  docker compose -f docker-compose.prod.yml exec backend alembic downgrade -1
  ```

## 4. Telemetry Retention

`TELEMETRY_RETENTION_HOURS` (default `168` = 7 days) governs telemetry retention queries and cleanup policies.
