# Brandwatch API Connector — Design

**Data:** 2026-10-22
**Status:** approvato, pronto per l'implementazione

---

## Problema

Research.Insight oggi accetta dati solo tramite upload di file (CSV/XLSX/JSON).
Gli utenti con un account Brandwatch devono esportare manualmente i file, caricarli,
e ripetere l'operazione ogni volta che vogliono dati aggiornati.

L'obiettivo è eliminare questo attrito: collegare direttamente l'API Brandwatch,
fare pull manuale on-demand e refresh automatico periodico.

---

## Approccio scelto

**Connettore leggero nel flusso ingest esistente (Approccio A).**

Il connettore BW produce un DataFrame Polars con i campi canonici di Research.Insight,
identico a quello prodotto da un file CSV. Il percorso normalize → dedup → bulk insert
rimane invariato. Il resto dell'app non sa da dove vengono i dati.

---

## Architettura

```
Brandwatch API
      ↓
[1] BW Client               app/ingest/sources/brandwatch.py
      ↓
[2] Pull endpoint           POST /projects/{id}/sources/brandwatch/pull
      ↓                     (riusa normalize/dedup/bulk insert esistenti)
[3] DB Mention              identico a un import da file
      ↑
[4] Sync job                app/ingest/sources/bw_sync.py (thread daemon)
      ↑
[5] Frontend                tab "Da Brandwatch" in UploadPanel
                            card sync in sezione Dati
                            campo token in Impostazioni utente
```

---

## Credenziali per-utente

Le credenziali BW sono **per-utente**, non per-org: ogni utente ha il proprio
account Brandwatch con il proprio bearer token.

### Nuova tabella: `UserBrandwatchToken`

```python
class UserBrandwatchToken(Base):
    __tablename__ = "user_brandwatch_tokens"

    user_id    = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    token      = Column(String, nullable=False)   # cifrato con APP_ENCRYPTION_KEY
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
```

- Token cifrato con lo stesso meccanismo delle ProviderKey (`app/security/crypto.py`)
- Ogni utente gestisce il suo token dalla sezione Impostazioni personali
- Solo chi ha un token attivo può usare il connettore

### Endpoint credenziali

```
PUT  /me/brandwatch-token   { "token": "..." }  → 200
GET  /me/brandwatch-token                        → { "has_token": true/false }
DELETE /me/brandwatch-token                      → 204
```

Il valore del token non viene mai restituito in GET (solo presenza/assenza).

---

## BW Client

**File:** `app/ingest/sources/brandwatch.py`

```python
BASE_URL = "https://api.brandwatch.com"

class BrandwatchClient:
    def __init__(self, token: str): ...

    def list_projects(self) -> list[dict]:
        """GET /projects → lista {id, name}"""

    def list_queries(self, bw_project_id: int) -> list[dict]:
        """GET /projects/{id}/data/queries → lista {id, name}"""

    def fetch_mentions(
        self,
        bw_project_id: int,
        query_id: int,
        start_date: date,
        end_date: date,
    ) -> Iterator[dict]:
        """Paginazione con cursor, pageSize=5000.
        Yield un mention alla volta (no RAM per l'intero dataset)."""
```

### Mappatura campi BW → FIELD_TYPES

| Campo BW            | Campo canonico        | Note                                     |
|---------------------|-----------------------|------------------------------------------|
| `snippet`           | `text`                | fallback su `title` se snippet vuoto     |
| `date`              | `published_at`        | ISO 8601 → datetime                      |
| `pageTypeName`      | `channel`             | es. "Twitter", "Facebook"                |
| `author`            | `author_handle`       |                                          |
| `fullname`          | `author_name`         |                                          |
| `twitterFollowers`  | `author_followers`    |                                          |
| `sentiment`         | `sentiment`           | "positive"→0.5 / "neutral"→0.0 / "negative"→-0.5 |
| `domain`            | `domain`              |                                          |
| `country`           | `country`             |                                          |
| `gender`            | `gender`              |                                          |
| `impressions`       | `reach`               |                                          |
| `url`               | `url`                 |                                          |
| `language`          | `language`            |                                          |
| `resourceId`        | salvato in `raw`      | usato per dedup cross-pull               |

Il sentimento BW è una stringa ("positive"/"negative"/"neutral") e viene convertito
in float -1..1 con valori fissi. Non servono chiamate LLM.

### Dedup cross-pull

Il dedup esistente (hash author_handle + text) cattura i duplicati se lo stesso
periodo viene importato due volte. In aggiunta, `resourceId` viene salvato
nel campo `raw` JSON: in futuro può essere usato come chiave univoca aggiuntiva
se il dedup testuale non fosse sufficiente.

---

## Pull manuale

### Endpoint

```
POST /projects/{id}/sources/brandwatch/pull
Body: {
  "bw_project_id": 123,
  "bw_query_id": 456,
  "start_date": "2026-01-01",
  "end_date": "2026-10-22"
}
→ 202 { "total": 1247, "inserted": 1201, "skipped": 46 }
→ 401  se nessun token BW per l'utente corrente
→ 422  se date mancanti o malformate
→ 502  se l'API BW risponde con errore
```

### Flusso interno

1. Legge `UserBrandwatchToken` dell'utente corrente → 401 se assente
2. Crea `BrandwatchClient(token)`
3. Chiama `fetch_mentions(...)` in streaming (generator, no RAM peak)
4. Accumula in batch da 1.000 righe (stesso `_INSERT_BATCH` di ingest.py)
5. Ogni batch: normalize → dedup → bulk insert
6. Al termine: `append_assignments` + `recompute_duplicates` + clear cache pannelli
7. Se il progetto non ha ancora `bw_sync` in IndexConfig, lo inizializza con
   `bw_project_id` e `bw_query_id` (base per il futuro auto-sync)

### Endpoint lista progetti e query BW

```
GET /sources/brandwatch/projects
→ [{ "id": 123, "name": "Brand X" }, ...]

GET /sources/brandwatch/projects/{bw_project_id}/queries
→ [{ "id": 456, "name": "Menzioni Brand X" }, ...]
```

Entrambi usano il token dell'utente corrente. Risultati NON cachati
(cambiano spesso in BW).

---

## Auto-sync

### Configurazione in IndexConfig

Campo `bw_sync` aggiunto al JSON di `IndexConfig` (additivo, nessuna migrazione schema):

```json
{
  "bw_sync": {
    "bw_project_id": 123,
    "bw_query_id": 456,
    "schedule": "daily",
    "enabled": true,
    "user_id": 7,
    "last_synced_at": "2026-10-21T06:00:00",
    "next_sync_at": "2026-10-22T06:00:00"
  }
}
```

- `schedule`: `"daily"` (ogni giorno alle 06:00) o `"weekly"` (ogni lunedì alle 06:00)
- `user_id`: l'utente che ha configurato il sync — il cui token viene usato
- `last_synced_at` / `next_sync_at`: calcolati automaticamente dopo ogni sync

Validato in `_validate_config` (dict opzionale, campi tipati).

### Endpoint configurazione sync

```
PUT /projects/{id}/sources/brandwatch/sync-config
Body: { "enabled": true, "schedule": "daily" }
→ 200

DELETE /projects/{id}/sources/brandwatch/sync-config
→ 204 (disabilita e rimuove la config)
```

### Job daemon

**File:** `app/ingest/sources/bw_sync.py`

```python
def start_bw_sync_worker():
    """Thread daemon avviato in main.py al boot.
    Stesso pattern del cache warmer (metrics/warmer.py)."""
```

Logica:
- Ciclo infinito con `time.sleep(1800)` (ogni 30 minuti)
- Query DB: tutti i progetti con `bw_sync.enabled=true` e `next_sync_at` ≤ now
- Per ogni progetto:
  1. Carica `UserBrandwatchToken` dell'`user_id` salvato
  2. Se assente: log warning, skip (nessun crash)
  3. Chiama `fetch_mentions` da `last_synced_at` a now
  4. Bulk insert con lo stesso percorso del pull manuale
  5. Aggiorna `last_synced_at = now` e `next_sync_at` in base allo schedule
  6. Clear cache pannelli per il progetto

Errori BW API: log + skip il progetto, riprova al prossimo ciclo.

---

## Frontend

### 1. Impostazioni personali — token BW

Nuova sezione "Brandwatch" nella pagina Impostazioni (accanto a "Chiavi LLM"):

```
Il tuo token Brandwatch
[____________________________]  [Salva]  [Rimuovi]
Token attivo dal: 15 ott 2026
```

Disponibile a tutti gli utenti (non solo admin).

### 2. UploadPanel — tab "Da Brandwatch"

Nuova tab accanto a "Da file":

```
[Progetto BW ▾]  [Query ▾]  [Dal: ____]  [Al: ____]  [Importa]
```

- Menu a tendina popolati via `GET /sources/brandwatch/projects` e `.../queries`
- Progress bar durante il pull (polling status)
- Risultato: "Importate 1.247 mention (46 già presenti)"
- Se nessun token configurato: banner "Configura il tuo token BW in Impostazioni"

### 3. Sezione Dati — card "Sincronizzazione automatica"

Visibile solo se il progetto ha già `bw_sync` in IndexConfig:

```
⟳ Sync Brandwatch
Query: "Menzioni Brand X"     Ultima sync: ieri alle 06:00
Frequenza: [Giornaliera ▾]    [Attiva ●]
```

- Toggle ON/OFF chiama `PUT .../sync-config`
- Cambio frequenza aggiorna il config
- Se il token dell'utente che ha configurato il sync è stato rimosso:
  banner "Il token BW non è più disponibile — riconfigura il sync"

---

## Migrazione DB

Una sola migrazione additiva:
- Nuova tabella `user_brandwatch_tokens`
- Nessuna colonna nuova su `Mention` o `IndexConfig` (bw_sync è JSON additivo)

---

## Test

### Backend
- `test_bw_client.py`: fetch paginato con mock HTTP (risposta BW simulata)
- `test_bw_pull.py`: pull end-to-end con `FakeBrandwatchClient`; dedup cross-pull
- `test_bw_sync.py`: job daemon — progetti eleggibili, skip token assente, aggiornamento config
- `test_bw_token.py`: CRUD token cifrato, GET non restituisce valore

### Frontend
- Nessun component-test (no jsdom); smoke visivo + build vitest

### Smoke live
- Pull manuale su una query reale BW → verifica campi nel DB
- Auto-sync: configura daily, simula `next_sync_at` nel passato, verifica trigger

---

## Non incluso in questo scope

- Import storico massivo (>100k mention): da valutare rate limit BW
- Connettori Sprinklr / altre fonti: stessa interfaccia, ondate future
- Filtri aggiuntivi nel pull (es. per sentiment, per canale): MVP senza
- Notifiche email al termine del sync: fuori scope

---

## Dipendenze nuove

Nessuna. `httpx` (già presente) per le chiamate HTTP al BW API.
