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
| `ca-reptech-ml` | worker ML | topic generali e giri della valutazione su dataset (RDI); **1 replica**, senza ingress: legge la coda dal database |

`ca-reptech-ml` si crea con `worker-ml.sh` (immagine da `backend/Dockerfile.ml`, modelli di embedding
inclusi), dopo il primo `rilascia.sh`.

## Ordine

```bash
az login                                  # subscription F-S-CONSULTING-…
infra/azure-EY/crea-ambiente.sh           # idempotente
infra/azure-EY/carica-demo.sh             # facoltativo, solo prima del primo rilascio
infra/azure-EY/rilascia.sh                # a ogni rilascio (tag facoltativo: rilascia.sh <tag>)
infra/azure-EY/worker-ml.sh               # solo la prima volta: crea ca-reptech-ml
```

`rilascia.sh` accetta il tag dell'immagine come argomento; senza, usa il commit corrente
(con `-dirty-<data>` se ci sono modifiche non committate).

**Aggiornare il worker ML:** solo l'immagine, senza rilanciare `worker-ml.sh`. Lo script riscrive
tutti i segreti della Container App: le chiavi LLM passate dalla shell al primo lancio si perdono,
se non sono di nuovo esportate.

```bash
ACR="$(az acr list -g rg-reptech --query '[0].name' -o tsv)"
ACR_SERVER="$(az acr show -n "$ACR" -g rg-reptech --query loginServer -o tsv)"
az acr build -r "$ACR" -t reptech-ml:<tag> --platform linux/amd64 -f backend/Dockerfile.ml ./backend
az containerapp update -n ca-reptech-ml -g rg-reptech --image "$ACR_SERVER/reptech-ml:<tag>"
```

**Limiti di thread del worker:** `OPENBLAS_NUM_THREADS=1`; `OMP_NUM_THREADS`, `MKL_NUM_THREADS` e
`NUMBA_NUM_THREADS` a 2, come le vCPU. Li imposta `worker-ml.sh` e restano quando si aggiorna solo
l'immagine. Senza, i giri RDI durano circa il triplo. Se si cambia `ML_CPU`, cambiare anche
`ML_THREADS`.

## Scelte da sapere

- **`APP_ENV=prod`**: in `dev` l'app restituisce nella risposta i link di verifica e reset
  password, e su un URL pubblico chiunque conosca l'email dell'owner potrebbe prenderne
  l'account.
- **Posta in uscita**: si configura da *Amministrazione › Posta in uscita* (server, porta,
  STARTTLS/SSL, utente, password cifrata, mittente «EY RepTech»; pulsante «Usa Gmail» e
  «Invia e-mail di prova»). Dal 14/12/2026 su Azure è attiva con Gmail e password per le app.
  `SMTP_HOST` nell'ambiente è facoltativo e **non** va impostato a un host finto: senza alcun
  server, in produzione inviti e reset falliscono con «Posta in uscita non configurata».
  Effetto collaterale noto senza server: `POST /auth/password-reset/request` risponde con errore
  se l'email esiste e 200 se non esiste, quindi rivela quali email sono registrate.
- **Apify** (fonti automatiche social: TikTok, Instagram, Facebook, X, LinkedIn, Reddit): token
  condiviso con Venditometro, piano FREE da 5 $/mese. Si imposta con
  `APIFY_API_TOKEN=… infra/azure-EY/crea-ambiente.sh` (diventa il segreto `apify-api-token`).
  Il token lo legge l'api: deve stare nei segreti di `ca-reptech-api` (lo fa `crea-ambiente.sh`);
  senza, la fonte Apify non si può configurare. Ogni raccolta è limitata a 100 contenuti e 0,50 $. Lo scheduler delle fonti è spento
  (`SOURCES_SCHEDULER_ENABLED` non impostato): le raccolte partono solo da «Raccogli ora».
- **Chiavi LLM**: nessuna nell'ambiente. Si aggiungono da Amministrazione › Modelli AI (per
  organizzazione, cifrate con `APP_ENCRYPTION_KEY`, che api e worker condividono). Senza chiavi la classificazione usa il ripiego lessicale.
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
