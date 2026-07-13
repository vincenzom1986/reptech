# Recompute duplicati incrementale (ondata C) — Design

**Data:** 2026-07-13
**Branch:** `dedup-incremental` (off `main` @ `8e414c0`)
**Milestone:** follow-up ingest / perf ("ondata C recompute_duplicates")

## Problema

Al confirm dell'ingest, dopo `db.commit()`, `recompute_duplicates(db, project_id)` (in
`app/api/ingest.py`) ri-marca `Mention.is_duplicate` per **tutte** le mention del progetto:

```python
rows = [{"id": m.id, "author_handle": m.author_handle, "text": m.text}
        for m in db.query(Mention.id, Mention.author_handle, Mention.text)
                   .filter(Mention.project_id == project_id).all()]
dup = mark_duplicates(rows)          # cluster (author_handle, norm_text(text)) >= 5
db.query(Mention)...update(is_duplicate=False)   # reset totale
db.query(Mention).filter(id.in_(dup))...update(is_duplicate=True)
```

Il costo dominante è il **fetch della colonna `text` di tutte le righe** (~353MB su dataset
news da 77k, mediana 4.510 char). Su 100k righe il confirm è bloccante ~1-3 min, e cresce con
la dimensione del progetto ad **ogni** import (anche piccolo). È l'unico passo post-confirm che
fa un full-scan: `append_assignments` / `append_brand_assignments` / `rebuild_metrics_daily`
sono già incrementali/con marker.

## Obiettivo

Rendere il recompute **veloce e incrementale**: al confirm toccare **solo i cluster delle righe
nuove**, senza mai fetchare il `text`. Restare **in-request** (i passi a valle —
`rebuild_metrics_daily`, warmer, brand store — leggono `is_duplicate` e devono vederlo corretto).

**Nota (corretta post-review):** rendere il recompute additivo-incrementale al confirm introduce
una regressione laterale sul delete-dataset — prima, il vecchio `recompute_duplicates` era un
reset+ricalcolo COMPLETO ad ogni import, e quindi sanava incidentalmente qualunque staleness di
`is_duplicate` lasciata da una cancellazione precedente (un cluster sceso sotto soglia dopo un
`DELETE /projects/{id}/datasets/{dataset_id}` veniva ri-azzerato al **prossimo** import). Con
l'incrementale puramente additivo quel self-heal implicito sparisce: nessun path di produzione
ricalcola più `is_duplicate` dopo un delete, quindi i flag possono restare stantii **per sempre**.
Il fix: `recompute_duplicates_full(db, project_id)` viene richiamato esplicitamente subito dopo
`delete_dataset_cascade` nell'endpoint `DELETE /projects/{id}/datasets/{dataset_id}` (vedi
`app/api/projects.py`) — un full-scan una-tantum per azione, accettabile perché il delete è raro
(azione admin). Il delete-dataset quindi **non introduce staleness**: il self-heal è ripristinato
(anzi migliorato, perché ora è immediato invece che al prossimo import).

**Fuori scope:** `min_cluster` resta fisso a 5; nessun cambiamento ai consumer o al filtro
`exclude_duplicates`.

## Invariante di correttezza (perché l'incrementale additivo è esatto)

All'import i cluster `(author_handle_norm, norm_text(text))` possono **solo crescere**: le righe
nuove ricevono id auto-increment più alti di ogni riga esistente. Conseguenze:

- Il "primo tenuto" di un cluster (min-id) è **stabile**: aggiungere righe non lo cambia mai.
- Un cluster non scende mai sotto la soglia all'import (nessuna cancellazione qui).
- Quindi il recompute all'import è **puramente additivo**: si marcano solo nuovi `True`, non si
  de-marca mai. `is_duplicate=True` esistenti restano validi.

Dato uno stato iniziale corretto (garantito dal backfill), ogni confirm incrementale mantiene
l'invariante → il set finale di `is_duplicate` è **identico** a quello di un `mark_duplicates`
from-scratch. Dimostrabile per induzione, verificato da un test di parità.

## Approccio scelto: chiave di cluster persistita `dup_cluster_key`

Si materializza la chiave di cluster in colonna, così l'incrementale usa un lookup indicizzato
senza fetchare il `text`.

### §1 — Modello & chiave

Nuova colonna:

```python
# app/models/mention.py — accanto a is_duplicate
# Derivata da dup_cluster_key(author_handle, text). NON mappabile, mai in risposta.
dup_cluster_key: Mapped[str | None] = mapped_column(Text, default=None)
```

Nuovo helper puro in `app/metrics/dedup.py` (unica sorgente della normalizzazione, riusa
`norm_text`):

```python
import hashlib

def dup_cluster_key(author_handle: str | None, text: str | None) -> str | None:
    """Chiave stabile del cluster near-dup, 1:1 con la tuple (author_norm, norm_text) usata
    da mark_duplicates. None se il testo normalizzato è vuoto (riga mai candidata)."""
    nt = norm_text(text)
    if not nt:
        return None
    author = (author_handle or "").strip().lower()
    return hashlib.sha1(f"{author}\x00{nt}".encode()).hexdigest()
```

- Hash a lunghezza fissa (sha1 hex, 40 char) → indicizzabile; collisione trascurabile.
- **Stessa** normalizzazione author di `mark_duplicates` (`(x or "").strip().lower()`) e stesso
  `norm_text` → grouping per `dup_cluster_key` equivalente al grouping per tuple.
- Nome distinto da `app/ingest/dedup.py::dedup_key` (dedup esatta ext/url, altra cosa).

Indice additivo:

```python
# migrazione + __table_args__ mirror
Index("ix_mentions_project_dupkey", "project_id", "dup_cluster_key")
```

Funziona identico su Postgres e SQLite (colonna piana + indice semplice).

### §2 — Path di insert (ingest confirm)

In `app/api/ingest.py`, dove si costruisce `rows_to_insert`, aggiungere la chiave a ogni riga
(accanto a `post_type`):

```python
rows_to_insert.append({
    "project_id": project_id, "dataset_id": ds.id, "raw": record["raw"],
    "post_type": record.get("post_type"),
    "dup_cluster_key": dup_cluster_key(record.get("author_handle"), record.get("text")),
    **fields,
})
```

Nessun costo aggiuntivo rilevante (norm_text su testo già in memoria). Il `bulk_insert_mappings`
accetta la chiave extra come gli altri campi derivati.

### §3 — Recompute incrementale

Riscrittura di `recompute_duplicates` in `app/metrics/dedup.py`. Firma:

```python
def recompute_duplicates(db, project_id, dataset_ids, min_cluster=5) -> int:
    """Incrementale: marca is_duplicate=True (additivo) sui cluster toccati dalle righe di
    dataset_ids. NON fetcha text. Ritorna il numero di righe NUOVE marcate."""
```

Algoritmo:

1. **Chiavi nuove.** `SELECT id, dup_cluster_key FROM mentions WHERE project_id=:p AND
   dataset_id IN dataset_ids AND dup_cluster_key IS NOT NULL`. (Nessun `text`.)
2. `affected_keys = {k for _, k in nuove}`. Se vuoto → ritorna 0.
3. **Membership dei cluster toccati.** `SELECT id, is_duplicate FROM mentions WHERE
   project_id=:p AND dup_cluster_key IN affected_keys` — lookup su indice, `IN` a **chunk di
   1000** chiavi (limite parametri). Serve la key per raggruppare → in pratica `SELECT id,
   dup_cluster_key, is_duplicate`.
4. **Marcatura.** Raggruppo per `dup_cluster_key`; per ogni cluster con `len(ids) >= min_cluster`,
   `to_mark = sorted(ids)[1:]`; filtro a quelli con `is_duplicate` non già True.
5. **UPDATE additivo.** `UPDATE mentions SET is_duplicate=true WHERE id IN to_mark` (a chunk).
   Mai `is_duplicate=false`. `db.commit()`. Ritorna `len(to_mark)`.

Call-site in `app/api/ingest.py` (invariato l'ordine post-confirm):

```python
recompute_duplicates(db, project_id, done_dataset_ids)   # PRIMA di metrics_daily/warmer
```

Si mantiene anche una funzione **full** per test/backfill/eventuale "rebuild all":
`recompute_duplicates_full(db, project_id, min_cluster=5)` = l'attuale logica reset+mark su tutte
le righe (fetcha il text; usata solo fuori dal path caldo).

### §4 — Backfill (migrazione)

Migrazione additiva `dup_cluster_key` con `down_revision = "l2b3c4d5e6f7"` (head corrente):

1. `op.add_column("mentions", Column("dup_cluster_key", Text, nullable=True))`.
2. `op.create_index("ix_mentions_project_dupkey", "mentions", ["project_id", "dup_cluster_key"])`.
3. `migrations_support.backfill_dup_cluster_key(conn)`: popola `dup_cluster_key` per tutte le
   righe esistenti (unico full-scan del `text`, una-tantum, come `backfill_is_duplicate`),
   riusando l'helper `dup_cluster_key`. Idempotente.
4. `downgrade`: drop index + drop column.

`is_duplicate` esistente resta valido (stessa sorgente dati) → **non** ricalcolato nella
migrazione. Su Postgres e SQLite identico (colonna/indice piani; l'hashing è Python puro).

### §5 — Consumer invariati

- Il filtro `exclude_duplicates` legge `is_duplicate` (`is_duplicate IS NOT TRUE`) — invariato.
- `dup_cluster_key` è interno: **mai** in `FIELD_TYPES`, mai nelle risposte/export.
- `rebuild_metrics_daily`, `warmer.enqueue`, `append_brand_assignments` girano **dopo** il
  recompute nella stessa request → vedono `is_duplicate` corretto (nessun cambio d'ordine).

## Testing

- **Unit `dup_cluster_key`**: parità col tuple key di `mark_duplicates` (stessa coppia →
  stessa key); `text` vuoto/whitespace/solo-URL → `None`; `author_handle` None e case/spazi
  normalizzati identici.
- **Parità incrementale** (SQLite): costruisco un progetto con 2-3 dataset inseriti in sequenza,
  chiamo `recompute_duplicates(...,dataset_ids)` ad ogni step; confronto lo stato finale di
  `is_duplicate` con `recompute_duplicates_full` (from-scratch). Casi coperti:
  - cluster che **supera la soglia a cavallo** di due import (3 righe + 2 righe);
  - multi-autore stesso testo → mai marcato;
  - testo vuoto → mai marcato, `dup_cluster_key` NULL;
  - keep-first (min-id) invariante quando arrivano righe nuove;
  - cluster già ≥5 che riceve altre righe → le nuove marcate, esistenti intatte.
- **Smoke Postgres** (throwaway `:5544`): colonna + indice + `IN`-chunk + migrazione+backfill su
  DB vergine; parità su Postgres.
- **Regressione ingest**: il confirm continua a produrre lo stesso `is_duplicate` osservabile
  (test end-to-end esistenti su `exclude_duplicates` restano verdi).

## Perf attesa

Confirm recompute: da `O(tutte le righe del progetto + fetch text 353MB)` a `O(righe nuove +
righe dei soli cluster toccati)`, **senza fetch del text** → sub-secondo / pochi secondi nel caso
comune. Backfill: un full-scan una-tantum in migrazione (accettato, come gli altri backfill
C-alfa/C-beta). Validazione live su proj 50 (77k): import di un file piccolo → confirm senza il
picco di ~1-3 min.

## File toccati

- `app/models/mention.py` — colonna `dup_cluster_key` + `Index` in `__table_args__`.
- `app/metrics/dedup.py` — helper `dup_cluster_key`, `recompute_duplicates` (incrementale),
  `recompute_duplicates_full` (ex-logica).
- `app/api/ingest.py` — `dup_cluster_key` nell'insert; call-site incrementale con `done_dataset_ids`.
- `app/migrations_support.py` — `backfill_dup_cluster_key`.
- `alembic/versions/<rev>_dup_cluster_key.py` — migrazione (add column + index + backfill).
- `backend/tests/` — unit chiave + parità incrementale + smoke.

## Rischi & note

- **Autore molto prolifico**: un cluster enorme (es. handle-aggregatore con decine di migliaia di
  righe) fa sì che il fetch della membership del cluster toccato sia grande — ma è inerente
  (serve la membership per la soglia) e comunque **senza text** e su indice; resta molto più
  leggero del full-scan attuale.
- **Chunking `IN`**: sia le chiavi (§3.3) sia gli id da marcare (§3.5) vanno a chunk (≤1000) per
  i limiti di parametri (Postgres/psycopg, SQLite variabili host).
- **Parità hash↔tuple**: coperta dal test unit; sha1 su `author\x00norm_text` è deterministico e
  1:1 con la tuple.
