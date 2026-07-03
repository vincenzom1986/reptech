# Ingest quality + perf — Design

**Data:** 2026-07-03
**Branch:** `ingest-quality-perf` (off `main` @fee1c83)
**Contesto:** due dolori reali misurati oggi. (QUALITY) il progetto ADM è stato importato con `text` vuoto al 99,6%: la colonna `poste` (13 righe piene) ha vinto su `Full Text` (3443 piene). (PERF) preview 23-45s con picco **208s** — dai log observability il grosso è UNA chiamata LiteLLM (deepseek/openrouter) con ~130 colonne non risolte, ripetuta **a ogni upload** anche con template confermato; confirm 23s per 3.4k righe (insert ORM riga-per-riga).

## Cause verificate
1. **Fuzzy su alias corti**: `fuzz.ratio("poste","post")=88.9 ≥ 88` → `poste`→text proposto (mapping.py `_heuristic_match`).
2. **Multi-colonna→stesso campo**: `normalize_dataframe` (normalize.py:157-173) itera `mapping.items()` e l'ULTIMA colonna sovrascrive, **anche se vuota**.
3. **Nessun avviso** nel wizard quando più colonne puntano allo stesso campo.
4. **LLM sempre**: `propose_mapping` manda al suggester TUTTE le colonne non risolte (~130 sui BW) a ogni preview; il `MappingTemplate` copre solo le colonne mappate → le altre tornano all'LLM anche su formati già rivisti da un umano.
5. **Insert uno-a-uno** al confirm (ORM `add` per riga, raw da ~148 chiavi).

## Decisioni (brainstorming, approvate)
- **A1 "una colonna per campo"** (NON coalesce): il wizard propone SOLO la candidata migliore per campo; le altre → non mappate + avviso trasparente. L'utente vede chi alimenta il campo.
- **AI**: template esistente → **MAI** LLM; senza template → LLM **solo se** dopo l'euristica manca ≥1 campo CHIAVE (published_at/text/channel/author_handle/sentiment), con **cap 40 colonne** nel prompt. **Niente bottone** on-demand (YAGNI).
- Rete di sicurezza in normalize: vuoto non sovrascrive pieno.
- Bulk insert al confirm.

## Componenti

### 1. Guardia fuzzy alias corti — `app/ingest/mapping.py`
In `_heuristic_match`, il ramo fuzzy salta gli alias con `len(alias.strip()) < 5` (restano validi per match ESATTO, ramo già separato). "poste" non può più agganciare "post"; "Page Type"→channel (esatto) intatto.

### 2. Best-column per campo — `app/ingest/mapping.py` (`propose_mapping`)
Dopo la fase template+euristica(+eventuale AI), se **≥2 colonne** puntano allo stesso `canonical_field`, vince UNA sola:
- score 1: **copertura** = n. valori non vuoti della colonna nei `sample_rows`;
- tie-break 2: **lunghezza media** dei valori non vuoti (Full Text batte Title);
- tie-break 3: ordine file.
Le perdenti diventano `canonical_field=None, source="demoted"` (nuovo valore di `source`, così il wizard sa distinguerle da "unmapped") — SOLO per le proposte automatiche; le scelte da **template** non vengono mai declassate (il template è già una decisione umana; in un template legittimo non esistono duplicati sullo stesso campo).
NB: la selezione avviene sui `sample_rows` (5 righe) — sufficiente per i casi reali (poste: 0/5 piene; Full Text: 5/5). Caso degenere (tutte 0/5): tie-break lunghezza→ordine file, comunque UNA sola resta.

### 3. Avviso wizard "candidate alternative" — frontend `FileMappingCard`
`FilePreview.proposed_mapping[]` contiene già `source`: le colonne con `source=="demoted"` generano una riga informativa (stile riga guida ambra, tono neutro azzurro/muted): «Anche {col1}, {col2} potevano essere "{campo}" — cambiale dal menu se preferisci.» Raggruppate per campo. Nessun cambiamento di comportamento: sono già `(ignora)` nel menu e l'utente può rimapparle.

### 4. Rete di sicurezza — `app/ingest/normalize.py` (`normalize_dataframe`)
```python
value = coerce_value(canonical_field, row.get(source_col))
if value in (None, "") and record.get(canonical_field) not in (None, ""):
    continue  # un vuoto non sovrascrive mai un valore pieno
record[canonical_field] = value
```
(Anche con multi-mapping manuale, un campo pieno non può più essere azzerato. Ordine invariato per valori entrambi pieni: ultima vince, come oggi.)

### 5. Gate AI — `app/ingest/mapping.py` (`propose_mapping`)
Il suggester viene chiamato SOLO se:
- `template is None` (nessun MappingTemplate per il fingerprint), E
- dopo template+euristica manca ≥1 dei 5 campi CHIAVE (**nuova costante** `KEY_FIELDS = ("published_at", "text", "channel", "author_handle", "sentiment")` in `mapping.py`; il frontend ha già la sua copia in `lib/coverage.ts` — restano due copie, il wizard è UI-only), E
- `unresolved` non vuoto.
Quando parte: `unresolved` è **cappato a 40 colonne** (ordine file; le eccedenti restano non mappate → finiscono nel `raw` come oggi). Template presente → mai LLM, indipendentemente dalla copertura.

### 6. Bulk insert — `app/api/ingest.py` (confirm)
Le mention del file si inseriscono a **batch da 1.000** via `db.bulk_insert_mappings(Mention, batch)` (o `insert().values(batch)`), preservando: dedup in-batch e cross-file (le chiavi si accumulano come oggi), `recompute_duplicates` DOPO il commit (invariato), conteggi `rows_ok/rows_skipped` identici. NB `bulk_insert_mappings` salta i default ORM Python: verificare che `Mention` non abbia default applicativi indispensabili (created_at è server_default → ok; l'implementer verifica il modello) — altrimenti fallback `insert().values()`.

## Error handling / edge cases
- Alias corto esatto ("post", "url", "id", "geo") → mappa come oggi (solo il ramo fuzzy è gateato).
- Template che mappa una colonna che l'euristica avrebbe declassato → il template VINCE sempre (decisione umana).
- File senza righe (sample vuoto) → copertura tutta 0 → tie-break, una colonna resta; nessun crash.
- AI che risponde per colonne oltre il cap → ignorate dal parse (già difensivo).
- Bulk: batch parziale finale; file con 0 righe ok; errore nel batch → except esistente "Normalizzazione fallita" per-file (transazione per-file come oggi).

## Testing
- `test_mapping.py`: fuzzy-guard ("poste" NON→text; "Page Type"→channel intatto; alias corti esatti ok); best-column (2 colonne→text: vince copertura; tie copertura→vince lunghezza media; template mai declassato; perdenti `source=="demoted"`).
- `test_mapping_suggest`/`test_ingest_preview_api`: FakeMappingSuggester **con contatore**: (a) template presente → 0 chiamate; (b) campi chiave coperti da euristica → 0 chiamate; (c) campo chiave scoperto e no template → 1 chiamata con `unresolved` ≤ 40.
- `test_normalize` (o file esistente): vuoto-non-sovrascrive-pieno; pieno-su-pieno ultima vince (comportamento attuale pinnato).
- `test_ingest_confirm_api`: risultati byte-identici col bulk (conteggi, dedup, raw, is_duplicate) — i test esistenti fanno da guardia + 1 test con >1.000 righe sintetiche per esercitare il multi-batch.
- **SMOKE POSTGRES obbligatorio** (bulk insert + JSON raw su PG reale).
- **E2E live (accettazione)**: upload `mentions (5).xlsx` (ADM reale) → preview in pochi secondi SENZA chiamata LLM (log), `text`←`Full Text` automatico, avviso "anche Title, Snippet…" visibile, confirm rapido, testi pieni in DB.
- Frontend: vitest/build (avviso demoted = render-only, niente component-test).

## Scope
**In:** guardia fuzzy <5 · best-column + `source="demoted"` · avviso wizard · skip-empty-overwrite · gate AI (template/chiave/cap 40) · bulk insert confirm.
**Fuori:** bottone "Suggerisci con AI" on-demand; cache dataframe preview→confirm; parallelizzazione parse; ottimizzazione recompute_duplicates; coalesce per-riga.

## Open questions
Nessuna (A1, gate AI automatico senza bottone, cap 40, batch 1.000 decisi).
