#!/usr/bin/env bash
# Worker ML (topic modeling + valutazioni RDI) sull'ambiente creato da crea-ambiente.sh.
#
# Lo script è separato da crea-ambiente.sh/rilascia.sh: riusa le stesse risorse (RG, ACR,
# PostgreSQL, ambiente Container Apps) e gli stessi segreti (~/.reptech-azure.env), e
# aggiunge una sola Container App, ca-reptech-ml:
#   - senza ingress (non riceve richieste: legge la coda dal database);
#   - una replica fissa (la coda usa FOR UPDATE SKIP LOCKED, ma un giro RDI è pesante:
#     uno alla volta è il comportamento voluto);
#   - immagine da backend/Dockerfile.ml, costruita nel cloud (az acr build), con il
#     modello di embedding già dentro (niente download il giorno della prova).
#
# PRIMA: l'api deve essere già rilasciata con il codice RDI (rilascia.sh), perché le
# migrazioni le esegue l'api all'avvio. Se il worker parte prima, va in errore e Container
# Apps lo riavvia finché le tabelle non esistono.
#
# Chiavi LLM (facoltative): la via consigliata è Amministrazione › Modelli AI
# nell'app (chiave cifrata nel DB con APP_ENCRYPTION_KEY, che api e worker
# condividono). In alternativa si possono esportare nella shell prima di lanciare lo script:
#   AZURE_API_KEY AZURE_API_BASE AZURE_API_VERSION      (deployment Azure OpenAI: azure/<dep>)
#   AZURE_AI_API_KEY AZURE_AI_API_BASE                  (Foundry model inference: azure_ai/<m>)
#   OPENROUTER_API_KEY OPENAI_API_KEY ANTHROPIC_API_KEY
# Le variabili vuote non vengono impostate. Le chiavi diventano segreti della Container App.
#
# Uso: infra/azure-EY/worker-ml.sh [tag]
#   ML_CPU / ML_MEMORY (default 2.0 / 4Gi; sul profilo Consumption al massimo 4.0 / 8Gi)
#   ML_THREADS (default 2: i thread di OpenMP, MKL e Numba; va tenuto pari alle vCPU)

set -euo pipefail
cd "$(dirname "$0")/../.."

RG="${RG:-rg-reptech}"
ENV_NAME="${ENV_NAME:-cae-reptech}"
APP_ML="ca-reptech-ml"
PG_ADMIN="reptechadmin"
PG_DB="research_insight"
ML_CPU="${ML_CPU:-2.0}"
ML_MEMORY="${ML_MEMORY:-4Gi}"
# Senza limiti le librerie contano i core dell'host, non le vCPU del container, e i thread in
# eccesso si rubano la CPU: il 15/12/2026 un addestramento passava da 0,016 a 0,487 s e il giro
# solo locale da 8 a 23 minuti. OpenBLAS resta a 1, il valore misurato.
ML_THREADS="${ML_THREADS:-2}"
SEGRETI="${SEGRETI:-${HOME}/.reptech-azure.env}"

passo() { printf '\n\033[1;34m▶ %s\033[0m\n' "$*"; }
esiste() { "$@" >/dev/null 2>&1; }

[[ -f "$SEGRETI" ]] || { echo "Manca $SEGRETI: prima crea-ambiente.sh."; exit 1; }
# shellcheck disable=SC1090
source "$SEGRETI"
: "${PG_PASSWORD:?manca PG_PASSWORD in $SEGRETI}"
: "${APP_ENCRYPTION_KEY:?manca APP_ENCRYPTION_KEY in $SEGRETI}"

passo "Subscription $(az account show --query name -o tsv) · RG $RG"
LOCATION="$(az group show -n "$RG" --query location -o tsv)"
ACR="$(az acr list -g "$RG" --query '[0].name' -o tsv)"
ACR_SERVER="$(az acr show -n "$ACR" -g "$RG" --query loginServer -o tsv)"
ACR_USER="$(az acr credential show -n "$ACR" -g "$RG" --query username -o tsv)"
ACR_PASSWORD="$(az acr credential show -n "$ACR" -g "$RG" --query 'passwords[0].value' -o tsv)"
PSQL="$(az postgres flexible-server list -g "$RG" --query '[0].name' -o tsv)"
PG_HOST="$(az postgres flexible-server show -n "$PSQL" -g "$RG" --query fullyQualifiedDomainName -o tsv)"
DATABASE_URL="postgresql+psycopg://${PG_ADMIN}:${PG_PASSWORD}@${PG_HOST}:5432/${PG_DB}?sslmode=require"
ENV_ID="$(az containerapp env show -n "$ENV_NAME" -g "$RG" --query id -o tsv)"

TAG="${1:-$(git rev-parse --short=12 HEAD)$([[ -z "$(git status --porcelain)" ]] || echo "-dirty-$(date +%Y%m%d%H%M%S)")}"
IMMAGINE="$ACR_SERVER/reptech-ml:$TAG"

passo "Build reptech-ml:$TAG su $ACR (torch CPU + BERTopic + embedding: 10-20 minuti la prima volta)"
az acr build -r "$ACR" -t "reptech-ml:$TAG" -t reptech-ml:latest --platform linux/amd64 \
  -f backend/Dockerfile.ml ./backend -o none

# Segreti e variabili LLM facoltativi: solo quelli valorizzati nella shell.
SEGRETI_LLM=""
ENV_LLM=""
aggiungi_llm() {  # $1 = variabile, $2 = nome del segreto
  local valore="${!1:-}"
  [[ -n "$valore" ]] || return 0
  SEGRETI_LLM+="      - name: $2
        value: \"$valore\"
"
  ENV_LLM+="          - name: $1
            secretRef: $2
"
}
aggiungi_llm AZURE_API_KEY azure-api-key
aggiungi_llm AZURE_API_BASE azure-api-base
aggiungi_llm AZURE_API_VERSION azure-api-version
aggiungi_llm AZURE_AI_API_KEY azure-ai-api-key
aggiungi_llm AZURE_AI_API_BASE azure-ai-api-base
aggiungi_llm OPENROUTER_API_KEY openrouter-api-key
aggiungi_llm OPENAI_API_KEY openai-api-key
aggiungi_llm ANTHROPIC_API_KEY anthropic-api-key

F="$(mktemp)"
trap 'rm -f "$F"' EXIT
chmod 600 "$F"
cat >"$F" <<EOF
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
      - name: app-encryption-key
        value: "$APP_ENCRYPTION_KEY"
${SEGRETI_LLM}  template:
    containers:
      - name: ml
        image: $IMMAGINE
        resources:
          cpu: $ML_CPU
          memory: $ML_MEMORY
        env:
          - name: DATABASE_URL
            secretRef: database-url
          - name: APP_ENCRYPTION_KEY
            secretRef: app-encryption-key
          - name: HF_HUB_OFFLINE
            value: "1"
          - name: OPENBLAS_NUM_THREADS
            value: "1"
          - name: OMP_NUM_THREADS
            value: "$ML_THREADS"
          - name: MKL_NUM_THREADS
            value: "$ML_THREADS"
          - name: NUMBA_NUM_THREADS
            value: "$ML_THREADS"
${ENV_LLM}    scale:
      minReplicas: 1
      maxReplicas: 1
EOF

if esiste az containerapp show -n "$APP_ML" -g "$RG"; then
  passo "$APP_ML esiste: aggiorno immagine, risorse e segreti"
  az containerapp update -n "$APP_ML" -g "$RG" --yaml "$F" -o none
else
  passo "Creo $APP_ML (senza ingress, 1 replica, ${ML_CPU} vCPU / ${ML_MEMORY})"
  az containerapp create -n "$APP_ML" -g "$RG" --yaml "$F" -o none
fi

passo "Verifica: il worker scrive «worker ML avviato» all'avvio"
for _ in $(seq 1 30); do
  if az containerapp logs show -n "$APP_ML" -g "$RG" --tail 200 --format text 2>/dev/null |
    grep -q "worker ML avviato"; then
    echo "Worker avviato. Nell'app: Monitoraggio dei modelli › Valutazione su dataset → semaforo «Worker ML» verde (battito ogni 20 s)."
    exit 0
  fi
  echo "  in attesa…"; sleep 10
done
echo "Nessun avvio nei log dopo 5 minuti. Log:"
echo "  az containerapp logs show -n $APP_ML -g $RG --tail 100"
exit 1
