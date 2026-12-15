#!/usr/bin/env bash
# Rilascia il codice della cartella corrente sull'ambiente creato da crea-ambiente.sh.
#
#   1. build delle immagini NEL CLOUD (az acr build): niente docker push dal Mac,
#      e le immagini escono linux/amd64 anche da un Mac Apple Silicon;
#   2. api alla nuova immagine (le migrazioni alembic girano all'avvio, come in Compose);
#   3. web alla nuova immagine;
#   4. verifica: /api/ready attraverso l'URL pubblico (web → nginx → api → database).
#
# Uso: infra/azure-EY/rilascia.sh [tag]   (default: commit corrente, "-dirty-<data>" se ci sono modifiche)

set -euo pipefail
cd "$(dirname "$0")/../.."

RG="${RG:-rg-reptech}"
APP_WEB="ca-reptech-web"
APP_API="ca-reptech-api"

ACR="$(az acr list -g "$RG" --query '[0].name' -o tsv)"
ACR_SERVER="$(az acr show -n "$ACR" -g "$RG" --query loginServer -o tsv)"
# Con modifiche non committate il tag porta data e ora: lo stesso tag rilanciato non crea una
# revisione nuova e l'app resterebbe sull'immagine precedente.
TAG="${1:-$(git rev-parse --short=12 HEAD)$([[ -z "$(git status --porcelain)" ]] || echo "-dirty-$(date +%Y%m%d%H%M%S)")}"

passo() { printf '\n\033[1;34m▶ %s\033[0m\n' "$*"; }

passo "Build reptech-api:$TAG su $ACR"
az acr build -r "$ACR" -t "reptech-api:$TAG" -t reptech-api:latest --platform linux/amd64 ./backend -o none
passo "Build reptech-web:$TAG su $ACR"
az acr build -r "$ACR" -t "reptech-web:$TAG" -t reptech-web:latest --platform linux/amd64 ./frontend -o none

passo "$APP_API → $TAG (migrazioni all'avvio)"
# Il CMD dell'immagine esegue alembic upgrade head e poi uvicorn.
az containerapp update -n "$APP_API" -g "$RG" --image "$ACR_SERVER/reptech-api:$TAG" -o none

passo "$APP_WEB → $TAG"
az containerapp update -n "$APP_WEB" -g "$RG" --image "$ACR_SERVER/reptech-web:$TAG" -o none

FQDN="$(az containerapp show -n "$APP_WEB" -g "$RG" --query properties.configuration.ingress.fqdn -o tsv)"
passo "Verifica https://$FQDN/api/ready"
for _ in $(seq 1 60); do
  CODICE="$(curl -s -o /dev/null -w '%{http_code}' "https://$FQDN/api/ready" || true)"
  if [[ "$CODICE" == "200" ]]; then
    echo "Pronto: https://$FQDN"
    exit 0
  fi
  echo "  ${CODICE}…"; sleep 10
done
echo "L'api non risponde (ultimo codice $CODICE). Log:"
echo "  az containerapp logs show -n $APP_API -g $RG --tail 100"
exit 1
