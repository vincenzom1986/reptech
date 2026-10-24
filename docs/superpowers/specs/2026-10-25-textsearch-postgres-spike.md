# Spike — ricerca testuale dentro Postgres (word cloud e match keyword)

**Data:** 2026-10-25 · **Stato:** spike concluso, **nessuna modifica al codice** (nessuna colonna, indice o migrazione creata). Fase B non eseguita: sessione interrotta dal coordinatore; da riprendere con le decisioni in fondo.

## 1. Domanda

Il precalcolo (warmer) costa 6-19 minuti su un progetto da 77k mention perché Python rilegge tutti i testi (353 MB) per la word cloud (~150 s) e per il match regex di temi e brand. Si può spostare quel lavoro dentro Postgres (`tsvector`, `ts_stat`, `tsquery`) **senza cambiare i risultati**?

## 2. Metodo (dopo il vincolo RAM)

- Il Mac ha **8 GB di RAM**; la VM Docker **3,6 GB**; il backend live occupa ~1,5 GB.
- Primo tentativo (copia di tutte le 77k righe di proj 50 su un secondo Postgres + 2 colonne generate `tsvector` + 2 indici GIN): dopo >10 minuti **macOS ha ucciso la VM Docker** (signal 9, 15:11 UTC). Lezione: **mai un secondo Postgres con copie grandi su questa macchina**.
- Metodo finale, leggero: sul DB reale, una **tabella temporanea di sessione** con un campione di **5.000 righe** di proj 50 (24,7 MB di testo) e i `tsvector` calcolati al volo per le configurazioni `simple` e `italian`; confronto con gli oracoli Python (`word_cloud`, `_compile_matchers`/`assign_themes`). Il costo su 77k misurato con una query al volo (`EXPLAIN ANALYZE`), senza persistere nulla. Script: `scratchpad/spike_textsearch.py` (non nel repo).

## 3. Numeri

| Misura | Valore |
|---|---|
| Costruzione `tsvector` (simple + italian) su 5k righe | 15,6 s |
| `to_tsvector('simple')` al volo su **tutte le 77.131 righe** di proj 50 (353 MB) | **32,8 s** (`EXPLAIN ANALYZE`) |
| Stima backfill colonna generata su tutta la tabella (232k righe, 1.076 MB) | ~100 s una tantum (estrapolazione lineare) |
| `ts_stat` su colonna precalcolata, 5k righe | 2,15 s → **~30 s estrapolati su 77k** |
| `ts_stat` al volo (senza colonna), 5k righe | 8,0 s (il calcolo del tsvector domina) |
| `word_cloud` Python, 5k righe | 3,08 s → ~150 s su 77k (misura nota) + 353 MB sul filo |
| **Overlap word cloud `simple` vs Python** | **100% top-50, 100% top-200** |
| Overlap word cloud `italian` vs Python | 10% top-50 (stemming: "gioc", "casin"…) → scartata |
| Match keyword `simple` identico a Python | **46 keyword su 58** |
| Match keyword `italian` identico a Python | 11 su 58 (stemming aggiunge migliaia di falsi positivi) |

Filtri replicati lato Python sull'output di `ts_stat`: parole ≥3 lettere senza cifre/underscore (`_WORD_RE`), stopword IT/EN. Gli **emoji** contati dal Python vengono persi dal parser di Postgres (nessun emoji nella top-200 del campione, ma va dichiarato).

### Keyword con differenze (configurazione `simple`, su 5k righe)

| Keyword | Python | SQL | Mancanti | In più | Causa |
|---|---|---|---|---|---|
| ADM (brand) | 3389 | 3283 | 134 | 28 | "ADM" dentro URL/host (`adm.gov.it`, token `host` non spezzato) e forme attaccate |
| AAMS | 2012 | 1931 | 81 | 0 | sigla dentro token composti/URL |
| sport | 526 | 475 | 51 | 0 | `sport.it` → token host, la regex invece matcha "sport" prima del punto |
| gioco online | 1676 | 1678 | 0 | 2 | `phraseto_tsquery` tollera punteggiatura tra le parole |
| slot machine, Guardia di Finanza, partita, scommesse, promozione, autoesclusione, educazione, dogane e monopoli | — | — | 1-2 | 0-1 | apostrofi/punteggiatura adiacente, parole composte |

Conclusione: la tokenizzazione di Postgres e la regex `(?<!\w)kw(?!\w)` **non sono equivalenti** su URL, host, sigle e punteggiatura. Il criterio di parità al 100% per temi/brand **non è soddisfatto** → il match keyword resta in Python (e materializzato in `mention_theme`/`mention_brand`).

## 4. Decisioni

1. **Word cloud → SQL: PASSA** (overlap 100%). Da cablare in una Fase B futura:
   - migrazione additiva Postgres-only (guardia dialetto, nessun mirror nel modello) con colonna **generata** `text_tsv tsvector GENERATED ALWAYS AS (to_tsvector('simple', coalesce(text,''))) STORED` — si mantiene da sola a ogni insert/update, nessun percorso di ingest da toccare; backfill all'avvio ~100 s sull'intera tabella (misurato 32,8 s su 77k); **nessun indice GIN** (serve solo a `@@`, che non cabliamo);
   - modulo `app/metrics/textsearch.py`: `sql_word_cloud` = `ts_stat` (conteggi occorrenze come il Python) + seconda query `unnest(tsvector_to_array(text_tsv))` per il sentiment medio per termine (lessemi distinti per riga = semantica `set(tokens)` del Python); filtro parole/stopword in Python sull'output; `_cached_wordcloud` lo usa quando dialetto=postgresql, colonna presente e flag `WORDCLOUD_SQL` attivo, altrimenti Python (oracolo e fallback); test di parità eseguito solo su Postgres;
   - guadagno atteso: step word cloud del warmer da ~150 s a ~30 s su 77k, senza i 353 MB di trasferimento. **Guadagno onesto: ~2 minuti per progetto grande per ogni warm, non l'azzeramento dei 6-19 minuti** (il resto è scan brand/temi e materializzazioni).
2. **Match keyword temi/brand → SQL: NON PASSA.** Non cablare. Eventuale strada futura: regex in SQL (`~*` con lookaround non supportato in Postgres → servirebbe riscrivere il pattern con `\m`/`\M` e verificare la parità sugli stessi casi URL/host), oppure accettare esplicitamente le differenze come nuova semantica: decisione di prodotto, non tecnica.

## 5. Vincoli da rispettare nella Fase B

- Mac 8 GB / VM Docker 3,6 GB: fare il backfill **a warmer finito** (`warmer: progetto N completato` nei log) e senza altri container pesanti; mai copie grandi su un secondo Postgres.
- Postgres usa-e-getta solo con lo schema vuoto dei test (poche righe).
- La colonna generata **non** va aggiunta al modello SQLAlchemy (SQLite non la supporta; `bulk_insert_mappings` non deve scriverla).
