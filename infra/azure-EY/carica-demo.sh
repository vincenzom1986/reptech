#!/usr/bin/env bash
# Carica la demo di settembre (demo/snapshot/reptech-demo.sql.gz, dati di fantasia)
# nel PostgreSQL Azure creato da crea-ambiente.sh.
#
# Va lanciato PRIMA del primo rilascio: l'api con l'immagine vera crea schema e owner
# su un DB vuoto, e da lì in poi lo script si ferma per non sovrascrivere nulla.
# Il dump è già alla testa delle migrazioni; quelle nuove le applica l'api all'avvio.
#
# Serve Docker locale (client psql e calcolo dell'hash bcrypt). Apre il firewall del
# database al solo IP pubblico di chi lancia lo script, e lo richiude alla fine.

set -euo pipefail
cd "$(dirname "$0")/../.."

RG="${RG:-rg-reptech}"
SEGRETI="${SEGRETI:-${HOME}/.reptech-azure.env}"
SNAPSHOT=demo/snapshot/reptech-demo.sql.gz
REGOLA="carica-demo-temporanea"

# shellcheck disable=SC1090
source "$SEGRETI"
PSQL="$(az postgres flexible-server list -g "$RG" --query '[0].name' -o tsv)"
PG_HOST="$(az postgres flexible-server show -n "$PSQL" -g "$RG" --query fullyQualifiedDomainName -o tsv)"
PG_USER="$(az postgres flexible-server show -n "$PSQL" -g "$RG" --query administratorLogin -o tsv)"
MIO_IP="$(curl -fsS https://api.ipify.org)"

chiudi() { az postgres flexible-server firewall-rule delete -g "$RG" --server-name "$PSQL" --name "$REGOLA" --yes -o none 2>/dev/null || true; }
trap chiudi EXIT
echo "▶ Firewall: apro $PSQL al solo $MIO_IP (temporaneo)"
az postgres flexible-server firewall-rule create -g "$RG" --server-name "$PSQL" --name "$REGOLA" \
  --start-ip-address "$MIO_IP" --end-ip-address "$MIO_IP" -o none

psql_az() {
  docker run --rm -i -e PGPASSWORD="$PG_PASSWORD" -e PGSSLMODE=require postgres:16 \
    psql -h "$PG_HOST" -U "$PG_USER" -d research_insight -v ON_ERROR_STOP=1 -At "$@"
}

if [[ "$(psql_az -c "SELECT to_regclass('public.users') IS NOT NULL")" == "t" ]]; then
  echo "Il database ha già uno schema: non lo sovrascrivo. La demo si carica solo prima del primo rilascio."
  exit 1
fi

echo "▶ Carico $SNAPSHOT"
gzip -dc "$SNAPSHOT" | psql_az -q >/dev/null

echo "▶ Credenziali dell'owner da $SEGRETI (la copia non contiene password)"
HASH="$(docker run --rm -e PW="$ADMIN_PASSWORD" python:3.11-slim sh -c \
  'pip install -q --disable-pip-version-check "passlib[bcrypt]==1.7.4" "bcrypt==4.2.0" >/dev/null 2>&1 &&
   python -c "import os; from passlib.context import CryptContext; print(CryptContext(schemes=[\"bcrypt\"]).hash(os.environ[\"PW\"]))"')"
psql_az -v email="$ADMIN_EMAIL" -v hash="$HASH" >/dev/null <<'SQL'
UPDATE users SET email = lower(:'email'), password_hash = :'hash', email_verified = true WHERE role = 'owner';
SQL
echo "Contenuti caricati: $(psql_az -c 'SELECT count(*) FROM mentions')"
