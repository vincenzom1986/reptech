#!/usr/bin/env bash
# Ricarica la demo di settembre 2026 da demo/snapshot/reptech-demo.sql.gz.
# Uso: scripts/load_demo_snapshot.sh [--force]
# --force sostituisce i dati già presenti nel database del progetto Compose.
set -euo pipefail

cd "$(dirname "$0")/.."
SNAPSHOT=demo/snapshot/reptech-demo.sql.gz
DB=research_insight

[ -f .env ] || { echo "Manca .env: copia demo/snapshot/env.example in .env e compilalo."; exit 1; }
[ -f "$SNAPSHOT" ] || { echo "Manca $SNAPSHOT."; exit 1; }

psql_db() { docker compose exec -T db psql -U postgres -d "$1" -v ON_ERROR_STOP=1 -At "${@:2}"; }

docker compose up -d db
# Al primo avvio pg_isready risponde prima che Postgres abbia creato il database.
until psql_db "$DB" -c "SELECT 1" >/dev/null 2>&1; do sleep 1; done

existing=0
if [ "$(psql_db "$DB" -c "SELECT to_regclass('public.mentions') IS NOT NULL")" = "t" ]; then
  existing=$(psql_db "$DB" -c "SELECT count(*) FROM mentions")
fi
if [ "$existing" != "0" ] && [ "${1:-}" != "--force" ]; then
  echo "Il database contiene già $existing contenuti: non li sovrascrivo."
  echo "Per sostituirli rilancia con --force."
  exit 1
fi

docker compose stop backend frontend >/dev/null 2>&1 || true
psql_db postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='$DB' AND pid<>pg_backend_pid()" >/dev/null
psql_db postgres -c "DROP DATABASE IF EXISTS $DB" >/dev/null
psql_db postgres -c "CREATE DATABASE $DB" >/dev/null
gzip -dc "$SNAPSHOT" | docker compose exec -T db psql -q -U postgres -d "$DB" -v ON_ERROR_STOP=1 >/dev/null

docker compose up -d --build backend frontend
until docker compose exec -T backend python -c "import urllib.request as u; u.urlopen('http://localhost:8000/ready', timeout=2)" >/dev/null 2>&1; do sleep 2; done

# La copia non contiene password: l'accesso prende email e password da .env.
docker compose exec -T backend python - <<'PY'
import os
from sqlalchemy import text
from app.db import SessionLocal
from app.security.passwords import hash_password

with SessionLocal() as db:
    db.execute(
        text("UPDATE users SET email = :email, password_hash = :hash, email_verified = true WHERE role = 'owner'"),
        {"email": os.environ["ADMIN_EMAIL"].strip().lower(), "hash": hash_password(os.environ["ADMIN_PASSWORD"])},
    )
    db.commit()
PY

echo "Demo pronta: apri l'app e accedi con ADMIN_EMAIL e ADMIN_PASSWORD di .env."
