#!/usr/bin/env bash
# Crea l'ambiente sandbox di RepTech nella subscription EY (Fabric), su Azure Container Apps.
# Stesso schema del Data Hub (bianalisi-mdm/infra/azure-EY): via breve da sandbox,
# chiavi admin sull'ACR, password sul database, segreti in un file locale, niente VNet.
#
#   ca-reptech-web   nginx + SPA, proxy /api → api   ingress ESTERNO (HTTPS)
#   ca-reptech-api   FastAPI, migrazioni all'avvio   ingress INTERNO, 1 replica fissa
#
# L'api resta a una replica: cache dei pannelli, registri dei job, warmer e scheduler
# vivono in memoria nel processo (vedi CLAUDE.md), due repliche si contraddirebbero.
# Il worker ML (torch, topic generali) non è incluso: è opzionale anche in Compose.
#
# Rieseguibile: ciò che esiste si salta; i segreti si generano una volta e si rileggono
# da $SEGRETI. Le app nascono con un'immagine segnaposto: le immagini vere le porta
# rilascia.sh.

set -euo pipefail

LOCATION="${LOCATION:-italynorth}"
RG="${RG:-rg-reptech}"
# I Burstable (B1ms, B2s) sono rifiutati in italynorth in tutte le zone (SkuNotAvailable,
# dicembre 2026): GeneralPurpose costa di più ma tiene i dati in Italia.
PG_TIER="${PG_TIER:-GeneralPurpose}"
PG_SKU="${PG_SKU:-Standard_D2s_v3}"

SUB="$(az account show --query id -o tsv)"
SUFFIX="${SUFFIX:-$(printf %s "$SUB-$LOCATION" | { md5sum 2>/dev/null || md5; } | cut -c1-5)}"

ACR="acrreptech${SUFFIX}"
PSQL="psql-reptech-${SUFFIX}"
LAW="log-reptech"
ENV_NAME="cae-reptech"
APP_WEB="ca-reptech-web"
APP_API="ca-reptech-api"
PG_ADMIN="reptechadmin"
PG_DB="research_insight"
IMMAGINE_INIZIALE="mcr.microsoft.com/k8se/quickstart:latest"
SEGRETI="${SEGRETI:-${HOME}/.reptech-azure.env}"

passo() { printf '\n\033[1;34m▶ %s\033[0m\n' "$*"; }
esiste() { "$@" >/dev/null 2>&1; }

passo "Subscription $(az account show --query name -o tsv) · regione $LOCATION · RG $RG"

# ── Segreti: generati una volta, poi riletti ────────────────────────────────
if [[ -f "$SEGRETI" ]]; then
  # shellcheck disable=SC1090
  source "$SEGRETI"
  echo "Segreti riletti da $SEGRETI."
else
  ADMIN_EMAIL="${ADMIN_EMAIL:-$(az ad signed-in-user show --query userPrincipalName -o tsv | tr '[:upper:]' '[:lower:]')}"
  PG_PASSWORD="Rt$(openssl rand -hex 16)"
  ADMIN_PASSWORD="Rt-$(openssl rand -hex 10)"
  # Chiave Fernet: 32 byte casuali in base64 url-safe. Se la si perde, le chiavi LLM
  # salvate per organizzazione diventano illeggibili.
  APP_ENCRYPTION_KEY="$(openssl rand 32 | base64 | tr '+/' '-_')"
  umask 077
  cat >"$SEGRETI" <<EOF
ADMIN_EMAIL='$ADMIN_EMAIL'
ADMIN_PASSWORD='$ADMIN_PASSWORD'
PG_PASSWORD='$PG_PASSWORD'
APP_ENCRYPTION_KEY='$APP_ENCRYPTION_KEY'
EOF
  echo "Segreti generati e salvati in $SEGRETI (permessi 600)."
fi

passo "Provider e estensione containerapp"
for p in Microsoft.App Microsoft.OperationalInsights Microsoft.ContainerRegistry Microsoft.DBforPostgreSQL; do
  az provider register -n "$p" --wait >/dev/null
done
az extension add --name containerapp --upgrade -y --only-show-errors >/dev/null

passo "Resource group"
az group create -n "$RG" -l "$LOCATION" --tags progetto=reptech ambiente=sandbox -o none

passo "Log Analytics"
esiste az monitor log-analytics workspace show -g "$RG" -n "$LAW" ||
  az monitor log-analytics workspace create -g "$RG" -n "$LAW" -l "$LOCATION" -o none
LAW_ID="$(az monitor log-analytics workspace show -g "$RG" -n "$LAW" --query customerId -o tsv)"
LAW_KEY="$(az monitor log-analytics workspace get-shared-keys -g "$RG" -n "$LAW" --query primarySharedKey -o tsv)"

passo "Container Registry $ACR"
esiste az acr show -n "$ACR" -g "$RG" ||
  az acr create -n "$ACR" -g "$RG" -l "$LOCATION" --sku Basic --admin-enabled true -o none
ACR_SERVER="$(az acr show -n "$ACR" -g "$RG" --query loginServer -o tsv)"
ACR_USER="$(az acr credential show -n "$ACR" -g "$RG" --query username -o tsv)"
ACR_PASSWORD="$(az acr credential show -n "$ACR" -g "$RG" --query 'passwords[0].value' -o tsv)"

passo "Ambiente Container Apps $ENV_NAME"
esiste az containerapp env show -n "$ENV_NAME" -g "$RG" ||
  az containerapp env create -n "$ENV_NAME" -g "$RG" -l "$LOCATION" \
    --logs-workspace-id "$LAW_ID" --logs-workspace-key "$LAW_KEY" -o none

passo "PostgreSQL 16 Flexible $PSQL ($PG_TIER $PG_SKU) — qualche minuto"
# Un tentativo fallito (es. SKU non disponibile) lascia un server in "Dropping":
# si aspetta che Azure lo rimuova, altrimenti sembrerebbe già creato.
while [[ "$(az postgres flexible-server show -n "$PSQL" -g "$RG" --query state -o tsv 2>/dev/null)" == "Dropping" ]]; do
  echo "  $PSQL in rimozione da un tentativo precedente, attendo…"; sleep 20
done
if ! esiste az postgres flexible-server show -n "$PSQL" -g "$RG"; then
  az postgres flexible-server create -n "$PSQL" -g "$RG" -l "$LOCATION" \
    --tier "$PG_TIER" --sku-name "$PG_SKU" --storage-size 32 --version 16 \
    --admin-user "$PG_ADMIN" --admin-password "$PG_PASSWORD" \
    --public-access 0.0.0.0 --yes -o none
fi
esiste az postgres flexible-server db show -g "$RG" -s "$PSQL" --name "$PG_DB" ||
  az postgres flexible-server db create -g "$RG" -s "$PSQL" --name "$PG_DB" -o none
PG_HOST="$(az postgres flexible-server show -n "$PSQL" -g "$RG" --query fullyQualifiedDomainName -o tsv)"
DATABASE_URL="postgresql+psycopg://${PG_ADMIN}:${PG_PASSWORD}@${PG_HOST}:5432/${PG_DB}?sslmode=require"

# ── Container App da YAML ───────────────────────────────────────────────────
scrivi_yaml() {  # $1 = file, poi il corpo da stdin
  cat >"$1"
}

passo "Container App $APP_API (ingress interno)"
if esiste az containerapp show -n "$APP_API" -g "$RG"; then
  echo "$APP_API esiste già: non la tocco (l'immagine la aggiorna rilascia.sh)."
else
  ENV_ID="$(az containerapp env show -n "$ENV_NAME" -g "$RG" --query id -o tsv)"
  F="$(mktemp)"
  scrivi_yaml "$F" <<EOF
location: $LOCATION
properties:
  managedEnvironmentId: $ENV_ID
  configuration:
    activeRevisionsMode: Single
    registries:
      - server: $ACR_SERVER
        username: $ACR_USER
        passwordSecretRef: acr-password
    secrets:
      - name: acr-password
        value: "$ACR_PASSWORD"
      - name: database-url
        value: "$DATABASE_URL"
      - name: admin-password
        value: "$ADMIN_PASSWORD"
      - name: app-encryption-key
        value: "$APP_ENCRYPTION_KEY"
    ingress:
      external: false
      targetPort: 8000
      transport: auto
      allowInsecure: true
  template:
    containers:
      - name: api
        image: $IMMAGINE_INIZIALE
        resources:
          cpu: 1.0
          memory: 2Gi
        env:
          - name: DATABASE_URL
            secretRef: database-url
          - name: ADMIN_EMAIL
            value: "$ADMIN_EMAIL"
          - name: ADMIN_PASSWORD
            secretRef: admin-password
          - name: APP_ENCRYPTION_KEY
            secretRef: app-encryption-key
          - name: STAGING_DIR
            value: /app/.staging
    scale:
      minReplicas: 1
      maxReplicas: 1
EOF
  az containerapp create -n "$APP_API" -g "$RG" --yaml "$F" -o none
  rm -f "$F"
fi

passo "Container App $APP_WEB (ingress esterno)"
if esiste az containerapp show -n "$APP_WEB" -g "$RG"; then
  echo "$APP_WEB esiste già: non la tocco."
else
  az containerapp create -n "$APP_WEB" -g "$RG" --environment "$ENV_NAME" \
    --image "$IMMAGINE_INIZIALE" --target-port 80 --ingress external \
    --registry-server "$ACR_SERVER" --registry-username "$ACR_USER" --registry-password "$ACR_PASSWORD" \
    --cpu 0.25 --memory 0.5Gi --min-replicas 1 --max-replicas 1 \
    --env-vars "BACKEND_URL=http://${APP_API}" -o none
fi
WEB_FQDN="$(az containerapp show -n "$APP_WEB" -g "$RG" --query properties.configuration.ingress.fqdn -o tsv)"

passo "Configurazione dell'api che dipende dall'URL pubblico"
# APP_ENV=prod: niente dev_link nelle risposte (in dev il reset password restituirebbe
# il link a chiunque conosca l'email dell'owner), cookie Secure, chiave di cifratura da env.
# La posta in uscita si configura da Amministrazione › Posta in uscita (es. Gmail con password per le app).
# SMTP_HOST resta facoltativo: si imposta solo se si vuole un server dall'ambiente (mai un host finto).
az containerapp update -n "$APP_API" -g "$RG" --set-env-vars \
  "APP_ENV=prod" \
  ${SMTP_HOST:+"SMTP_HOST=$SMTP_HOST"} \
  "APP_BASE_URL=https://${WEB_FQDN}" \
  "CORS_ORIGINS=https://${WEB_FQDN}" \
  "BRAND_NAME=RepTech" \
  "BRAND_TAGLINE=reputazione e tutela della clientela" \
  "RETENTION_SCHEDULER_ENABLED=true" \
  "LOG_LEVEL=INFO" -o none

if [[ -n "${APIFY_API_TOKEN:-}" ]]; then
  passo "Token Apify (fonte «apify»: attori social) come segreto dell'api"
  az containerapp secret set -n "$APP_API" -g "$RG" --secrets "apify-api-token=${APIFY_API_TOKEN}" -o none
  az containerapp update -n "$APP_API" -g "$RG" --set-env-vars "APIFY_API_TOKEN=secretref:apify-api-token" -o none
fi

cat <<EOF

────────────────────────────────────────────────────────────────────────
Ambiente creato.

  App          https://$WEB_FQDN
  Registry     $ACR_SERVER
  PostgreSQL   $PG_HOST  (utente $PG_ADMIN, db $PG_DB)
  Owner        $ADMIN_EMAIL  (password in $SEGRETI)
  RG           $RG · subscription $SUB

Prossimi passi:
  infra/azure-EY/carica-demo.sh   # facoltativo, PRIMA del primo rilascio
  infra/azure-EY/rilascia.sh
────────────────────────────────────────────────────────────────────────
EOF
