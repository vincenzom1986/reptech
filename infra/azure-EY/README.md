# RepTech su EY Fabric (sandbox Azure)

Stesso schema del Data Hub (`bianalisi-mdm/infra/azure-EY`): sandbox nella subscription
EY, via breve. Chiavi admin sull'ACR, password sul database, segreti in un file locale
(`~/.reptech-azure.env`, permessi 600), nessuna VNet. **Va bene per una demo, non per
l'ambiente della gara**: lì servono managed identity, Key Vault e accesso privato.

| Risorsa | Nome | Note |
|---|---|---|
| Resource group | `rg-reptech` | `italynorth` |
| Registry | `acrreptech<suffisso>` | Basic, admin abilitato |
| PostgreSQL | `psql-reptech-<suffisso>` | 16 Flexible, GeneralPurpose D2s_v3 (i Burstable sono rifiutati in italynorth), db `research_insight` |
| Ambiente | `cae-reptech` | log in `log-reptech` |
| `ca-reptech-web` | nginx + SPA | ingress esterno HTTPS, proxy `/api` → api |
| `ca-reptech-api` | FastAPI | ingress interno, **1 replica fissa** (cache, job e scheduler in memoria) |

Il worker ML (topic generali con BERTopic) non è incluso.

## Ordine

```bash
az login                                  # subscription F-S-CONSULTING-…
infra/azure-EY/crea-ambiente.sh           # idempotente
infra/azure-EY/carica-demo.sh             # facoltativo, solo prima del primo rilascio
infra/azure-EY/rilascia.sh                # a ogni rilascio
```

## Scelte da sapere

- **`APP_ENV=prod`**: in `dev` l'app restituisce nella risposta i link di verifica e reset
  password, e su un URL pubblico chiunque conosca l'email dell'owner potrebbe prenderne
  l'account. In `prod` serve `SMTP_HOST`: senza un SMTP reale è un host irraggiungibile,
  quindi registrazione, reset e inviti via email **non funzionano**. Per abilitarli:
  `SMTP_HOST=… crea-ambiente.sh` (più `SMTP_USER`/`SMTP_PASSWORD` con `az containerapp update`).
  Effetto collaterale noto: `POST /auth/password-reset/request` risponde 500 se l'email esiste
  (l'invio fallisce) e 200 se non esiste, quindi rivela quali email sono registrate. Nessun
  link esce, ma si chiude solo con un SMTP vero o rendendo l'invio non bloccante nel codice.
- **Apify** (fonti automatiche social: TikTok, Instagram, Facebook, X, LinkedIn, Reddit): token
  condiviso con Venditometro, piano FREE da 5 $/mese. Si imposta con
  `APIFY_API_TOKEN=… infra/azure-EY/crea-ambiente.sh` (diventa il segreto `apify-api-token`).
  Ogni raccolta è limitata a 100 contenuti e 0,50 $. Lo scheduler delle fonti è spento
  (`SOURCES_SCHEDULER_ENABLED` non impostato): le raccolte partono solo da «Raccogli ora».
- **Chiavi LLM**: nessuna nell'ambiente. Si aggiungono da Impostazioni (per organizzazione,
  cifrate con `APP_ENCRYPTION_KEY`). Senza chiavi la classificazione usa il ripiego lessicale.
- **Timeout**: l'ingress di Container Apps chiude le richieste dopo 240 s; in locale nginx ne
  concede 600. Import molto grandi in un'unica richiesta possono scadere.
- **Staging degli upload** su disco del container: un riavvio fra anteprima e conferma
  perde l'upload in corso (basta ricaricare il file).
- **Database pubblico** con firewall "servizi Azure" (`0.0.0.0`): `carica-demo.sh` apre
  temporaneamente il solo IP di chi lo lancia.

## Spegnere

```bash
az group delete -n rg-reptech --yes      # tutto, database compreso
```
