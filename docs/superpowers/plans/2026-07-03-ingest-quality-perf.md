# Ingest quality + perf — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Il mapping propone UNA colonna per campo (mai più "poste" che azzera il testo), l'AI parte solo quando serve davvero (mai con template; mai coi campi chiave coperti), e il confirm inserisce a batch — preview da 23-208s a pochi secondi, confirm scalabile.

**Architecture:** Tutto additivo su 3 file backend (`mapping.py`, `normalize.py`, `api/ingest.py` + 1 campo in `schemas/ingest.py`) e 1 frontend (`FileMappingCard.tsx` + tipo in `api.ts`). La selezione best-column è una passata finale su `proposals` (`_demote_duplicate_candidates`); il gate AI è una condizione in più prima della chiamata al suggester; il bulk è la sostituzione del loop `db.add` con `bulk_insert_mappings` a batch.

**Tech Stack:** Python/FastAPI/SQLAlchemy, rapidfuzz, polars; React+TS.

## Global Constraints
- NESSUNA migrazione/dipendenza. `MappingSuggester` MAI reale nei test (Fake/Counting).
- Guardia fuzzy: alias con `len(alias.strip()) < 5` esclusi SOLO dal ramo fuzzy (match esatto invariato: "Post"→text, "Url"→url, "Page Type"→channel restano).
- Best-column: template MAI declassato; tra proposte automatiche vince copertura sample → lunghezza media → ordine file; perdenti → `canonical_field=None, confidence=0.0, source="demoted", demoted_for=<campo>`.
- Gate AI: suggester chiamato SOLO se `template is None` E manca ≥1 di `KEY_FIELDS=("published_at","text","channel","author_handle","sentiment")` dopo template+euristica E `unresolved` non vuoto; `unresolved` cappato a `_AI_MAX_COLUMNS=40` (ordine file).
- Normalize: valore vuoto (`None`/`""`) NON sovrascrive un valore pieno; pieno-su-pieno = ultima vince (comportamento attuale, pinnato da test).
- Bulk: batch `_INSERT_BATCH=1000` via `db.bulk_insert_mappings(Mention, batch)` — sicuro: `Mention` non ha default Python significativi né `created_at` (verificato); dedup/conteggi/`recompute_duplicates`/commit points INVARIATI.
- **SMOKE POSTGRES OBBLIGATORIO** in Task 2 (bulk + JSON raw): container throwaway :5544, `postgresql+psycopg://` v3, readiness `pg_isready` in loop.
- Frontend: NIENTE component-test → vitest + build. Avviso demoted = render-only.
- Commit con due `-m`, MAI printf con `\"`. Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/ingest/mapping.py` — `_FUZZY_MIN_ALIAS_LEN`, `KEY_FIELDS`, `_AI_MAX_COLUMNS`, guardia nel ramo fuzzy di `_heuristic_match`, campo `demoted_for` su `ColumnProposal`, gate AI + `_column_coverage` + `_demote_duplicate_candidates` in `propose_mapping`.
- `backend/app/ingest/normalize.py:165-172` — skip-empty-overwrite in `normalize_dataframe`.
- `backend/app/schemas/ingest.py` — `ColumnProposalOut.demoted_for: str | None = None`.
- `backend/app/api/ingest.py` — riga ~105 (`ColumnProposalOut(... demoted_for=p.demoted_for)`); loop confirm ~178-186 → bulk.
- `backend/tests/test_mapping.py`, `test_normalize.py`, `test_ingest_confirm_api.py` — append.
- `frontend/src/api.ts` (`ColumnProposal.demoted_for`), `frontend/src/components/ingest/FileMappingCard.tsx` (avviso).

---

### Task 1: Mapping quality + gate AI (backend)

**Files:**
- Modify: `backend/app/ingest/mapping.py` (righe 55-64 costanti/dataclass; 78-94 `_heuristic_match`; 97-133 `propose_mapping`)
- Modify: `backend/app/ingest/normalize.py:165-172`
- Modify: `backend/app/schemas/ingest.py` (`ColumnProposalOut`)
- Modify: `backend/app/api/ingest.py:~105` (costruzione `ColumnProposalOut`)
- Test: `backend/tests/test_mapping.py`, `backend/tests/test_normalize.py` (append)

**Interfaces:**
- Consumes: `_heuristic_match(header) -> (field|None, confidence)`; `propose_mapping(headers, sample_rows, *, template, suggester, db, org_id) -> list[ColumnProposal]` (body attuale: cascata template→euristica→AI-upgrade in-place); `FakeMappingSuggester(mapping)` con `suggest(headers, sample_rows, unresolved, db, org_id)`; `normalize_dataframe(df, mapping)` (normalize.py:157-173).
- Produces: `ColumnProposal.demoted_for: str | None = None` (campo NUOVO in coda al dataclass → costruzioni posizionali esistenti intatte); `KEY_FIELDS`; `source` può ora valere `"demoted"`; `ColumnProposalOut.demoted_for` serializzato nel preview.

- [ ] **Step 1: Write the failing tests**

Appendi a `backend/tests/test_mapping.py` (il file ha già `_by_col` e importa `propose_mapping`; aggiungi `FakeMappingSuggester` all'import esistente da `app.ingest.ai.mapping_suggest`):

```python
# ---------------------------------------------------------------------------
# Guardia fuzzy su alias corti
# ---------------------------------------------------------------------------

def test_fuzzy_guard_short_aliases_only_exact():
    # "poste" ~ alias "post" (fuzz 88.9 >= 88) NON deve più agganciare text via fuzzy
    props = _by_col(propose_mapping(["poste"], []))
    assert props["poste"].canonical_field is None
    # gli alias corti restano validi per match ESATTO...
    props = _by_col(propose_mapping(["Post", "Url"], []))
    assert props["Post"].canonical_field == "text"
    assert props["Url"].canonical_field == "url"
    # ...e i match lunghi (esatti e fuzzy) non cambiano — chiamate SEPARATE:
    # nello stesso file la demotion ne terrebbe uno solo (una colonna per campo)
    props = _by_col(propose_mapping(["Page Type"], []))
    assert props["Page Type"].canonical_field == "channel"
    props = _by_col(propose_mapping(["PageType"], []))
    assert props["PageType"].canonical_field == "channel"


# ---------------------------------------------------------------------------
# Best-column: una sola colonna per campo
# ---------------------------------------------------------------------------

def test_best_column_by_coverage_demotes_losers():
    # Full Text pieno 3/3, Snippet 1/3: entrambe alias esatti di text -> vince Full Text
    sample = [
        {"Full Text": "testo lungo e completo", "Snippet": "breve"},
        {"Full Text": "altro testo pieno", "Snippet": ""},
        {"Full Text": "terzo testo", "Snippet": None},
    ]
    props = _by_col(propose_mapping(["Snippet", "Full Text"], sample))
    assert props["Full Text"].canonical_field == "text"
    assert props["Snippet"].canonical_field is None
    assert props["Snippet"].source == "demoted"
    assert props["Snippet"].demoted_for == "text"
    assert props["Snippet"].confidence == 0.0


def test_best_column_tie_coverage_wins_avg_length():
    # copertura pari (2/2) -> vince la lunghezza media dei valori
    sample = [
        {"Snippet": "corto", "Full Text": "molto molto piu' lungo del piccolo snippet"},
        {"Snippet": "breve", "Full Text": "ancora un testo lungo e articolato davvero"},
    ]
    props = _by_col(propose_mapping(["Snippet", "Full Text"], sample))
    assert props["Full Text"].canonical_field == "text"
    assert props["Snippet"].source == "demoted"


def test_template_choice_never_demoted():
    # il template (scelta umana) vince anche su una candidata automatica piu' "piena"
    sample = [{"Colonna X": "", "Full Text": "pieno"}]
    props = _by_col(propose_mapping(
        ["Colonna X", "Full Text"], sample, template={"Colonna X": "text"},
    ))
    assert props["Colonna X"].canonical_field == "text"
    assert props["Colonna X"].source == "template"
    assert props["Full Text"].canonical_field is None
    assert props["Full Text"].source == "demoted"
    assert props["Full Text"].demoted_for == "text"


def test_single_candidate_untouched():
    props = _by_col(propose_mapping(["Full Text"], []))
    assert props["Full Text"].canonical_field == "text"
    assert props["Full Text"].source == "heuristic"


# ---------------------------------------------------------------------------
# Gate AI: template -> mai; campi chiave coperti -> mai; cap 40
# ---------------------------------------------------------------------------

class _CountingSuggester(FakeMappingSuggester):
    def __init__(self, mapping):
        super().__init__(mapping)
        self.calls = 0
        self.last_unresolved: list[str] | None = None

    def suggest(self, headers, sample_rows, unresolved, db=None, org_id=None):
        self.calls += 1
        self.last_unresolved = list(unresolved)
        return super().suggest(headers, sample_rows, unresolved, db=db, org_id=org_id)


def test_ai_skipped_when_template_exists():
    s = _CountingSuggester({"Xyz": "text"})
    props = _by_col(propose_mapping(["Xyz"], [], template={"Altro": "text"}, suggester=s))
    assert s.calls == 0
    assert props["Xyz"].canonical_field is None   # resta unmapped, niente AI


def test_ai_skipped_when_key_fields_covered():
    s = _CountingSuggester({"Boh": "reach"})
    headers = ["Date", "Full Text", "Page Type", "Author", "Sentiment", "Boh"]
    props = _by_col(propose_mapping(headers, [], suggester=s))
    assert s.calls == 0
    assert props["Boh"].canonical_field is None


def test_ai_called_when_key_field_missing_and_capped_at_40():
    # manca published_at -> l'AI parte, ma con al massimo 40 colonne non risolte
    s = _CountingSuggester({})
    headers = ["Full Text", "Page Type", "Author", "Sentiment"] + [f"Col{i}" for i in range(60)]
    propose_mapping(headers, [], suggester=s)
    assert s.calls == 1
    assert s.last_unresolved is not None and len(s.last_unresolved) <= 40
```

Appendi a `backend/tests/test_normalize.py` (usa lo stile del file; `pl` e `normalize_dataframe` sono già importati lì — verifica ed eventualmente estendi gli import):

```python
def test_empty_value_does_not_overwrite_filled():
    # due colonne mappate allo stesso campo: quella vuota (dopo) non azzera la piena
    df = pl.DataFrame({"Full Text": ["testo pieno"], "Snippet": [""]})
    records = normalize_dataframe(df, {"Full Text": "text", "Snippet": "text"})
    assert records[0]["text"] == "testo pieno"


def test_filled_value_still_overwrites_filled_last_wins():
    # comportamento attuale pinnato: pieno-su-pieno vince l'ultima colonna
    df = pl.DataFrame({"A": ["primo"], "B": ["secondo"]})
    records = normalize_dataframe(df, {"A": "text", "B": "text"})
    assert records[0]["text"] == "secondo"
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_mapping.py tests/test_normalize.py -o addopts="" -q`
Expected: FAIL — "poste" mappa ancora a text; `demoted_for` non esiste (AttributeError/TypeError); gate AI assente (calls==1 dove atteso 0); skip-empty assente (text azzerato).

- [ ] **Step 3: Implement in `mapping.py`**

(a) Costanti (accanto a `_FUZZY_THRESHOLD = 88`, riga ~56):
```python
# Alias piu' corti di cosi' matchano SOLO in modo esatto: il fuzzy su token corti
# produce falsi positivi reali ("poste" ~ "post" = 88.9 -> text azzerato, caso ADM).
_FUZZY_MIN_ALIAS_LEN = 5
# Campi che rendono un file "utilizzabile": se coperti, l'AI di mapping non serve.
KEY_FIELDS = ("published_at", "text", "channel", "author_handle", "sentiment")
# Cap colonne inviate al suggester (prompt piccoli = risposte rapide).
_AI_MAX_COLUMNS = 40
```

(b) Dataclass (riga ~59): aggiungi in coda `demoted_for: str | None = None` (le costruzioni posizionali esistenti restano valide).

(c) `_heuristic_match`, ramo fuzzy (righe ~87-91): dentro il loop `for alias in aliases | {field}:` aggiungi come prima riga:
```python
            if len(alias.strip()) < _FUZZY_MIN_ALIAS_LEN:
                continue  # alias corti: solo match esatto
```

(d) `propose_mapping`: sostituisci il blocco AI (righe ~118-131) con il gate e aggiungi la passata finale:
```python
    covered = {p.canonical_field for p in proposals if p.canonical_field}
    key_missing = any(k not in covered for k in KEY_FIELDS)
    if unresolved and suggester is not None and template is None and key_missing:
        try:
            ai_map = suggester.suggest(
                headers, sample_rows, unresolved[:_AI_MAX_COLUMNS], db=db, org_id=org_id,
            )
        except Exception:
            ai_map = {}
        index = {p.column: p for p in proposals}
        for column, field in ai_map.items():
            if field in FIELD_TYPES and column in index:
                proposal = index[column]
                proposal.canonical_field = field
                proposal.confidence = 0.6
                proposal.source = "ai"

    _demote_duplicate_candidates(proposals, sample_rows)
    return proposals
```

(e) Nuove funzioni (sopra `propose_mapping`; aggiungi `from collections import defaultdict` agli import se assente):
```python
def _column_coverage(column: str, sample_rows: list[dict]) -> tuple[int, float]:
    """(#valori non vuoti nei sample, lunghezza media dei non vuoti)."""
    values = [
        str(r.get(column)).strip()
        for r in sample_rows
        if r.get(column) is not None and str(r.get(column)).strip()
    ]
    if not values:
        return 0, 0.0
    return len(values), sum(len(v) for v in values) / len(values)


def _demote_duplicate_candidates(proposals: list[ColumnProposal], sample_rows: list[dict]) -> None:
    """Se piu' colonne puntano allo stesso campo, ne resta UNA sola.

    Il template (scelta umana) non viene mai declassato; tra le proposte
    automatiche vince la copertura nei sample, poi la lunghezza media dei
    valori, poi l'ordine file. Le perdenti diventano canonical_field=None con
    source="demoted" e demoted_for=<campo>: il wizard le mostra come
    alternative senza mapparle (fix del caso reale 'poste' vs 'Full Text')."""
    by_field: dict[str, list[tuple[int, ColumnProposal]]] = defaultdict(list)
    for i, p in enumerate(proposals):
        if p.canonical_field:
            by_field[p.canonical_field].append((i, p))
    for field, cands in by_field.items():
        if len(cands) < 2:
            continue
        if any(p.source == "template" for _, p in cands):
            losers = [p for _, p in cands if p.source != "template"]
        else:
            ranked = sorted(
                cands,
                key=lambda ip: (
                    -_column_coverage(ip[1].column, sample_rows)[0],
                    -_column_coverage(ip[1].column, sample_rows)[1],
                    ip[0],
                ),
            )
            losers = [p for _, p in ranked[1:]]
        for p in losers:
            p.demoted_for = p.canonical_field
            p.canonical_field = None
            p.confidence = 0.0
            p.source = "demoted"
```

- [ ] **Step 4: normalize + schema threading**

(a) `backend/app/ingest/normalize.py` (righe ~167-170), sostituisci l'assegnazione secca con:
```python
            value = coerce_value(canonical_field, row.get(source_col))
            if value in (None, "") and record.get(canonical_field) not in (None, ""):
                continue  # un vuoto non sovrascrive mai un valore pieno
            record[canonical_field] = value
```

(b) `backend/app/schemas/ingest.py`, `ColumnProposalOut`: aggiungi `demoted_for: str | None = None`.

(c) `backend/app/api/ingest.py` riga ~105: la costruzione diventa
```python
                ColumnProposalOut(column=p.column, canonical_field=p.canonical_field,
                                  confidence=p.confidence, source=p.source,
                                  demoted_for=p.demoted_for)
```

- [ ] **Step 5: Run tests + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_mapping.py tests/test_normalize.py -o addopts="" -q` → PASS.
Poi: `.venv/bin/python -m pytest -o addopts="" -q` → PASS. NB: `test_ai_fallback_for_unresolved_columns` resta verde (nessun template, key scoperti → AI parte). **ADJUDICATO dal controller (design approvato dall'utente: "Full Text → testo; Snippet → ignora")**: `test_heuristic_maps_brandwatch_mention_export_title_case` asseriva Snippet E Full Text entrambi→text (vecchio comportamento) → AGGIORNATO con sample_rows realistici (Full Text più pieno/lungo) e assert nuovi: Full Text→text, Snippet demoted (demoted_for=="text"); tutte le altre assertion invariate.

- [ ] **Step 6: Commit**

```bash
git add backend/app/ingest/mapping.py backend/app/ingest/normalize.py backend/app/schemas/ingest.py backend/app/api/ingest.py backend/tests/test_mapping.py backend/tests/test_normalize.py
git commit -m 'feat(ingest): una colonna per campo, guardia fuzzy alias corti, AI solo se mancano campi chiave' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

### Task 2: Bulk insert al confirm (backend)

**Files:**
- Modify: `backend/app/api/ingest.py` (loop `for record in kept:` righe ~178-186)
- Test: `backend/tests/test_ingest_confirm_api.py` (append)

**Interfaces:**
- Consumes: `dedup(valid, existing_keys) -> (kept, dup_count)` e `dedup_key(record)` (invariati); `canonical_keys = set(FIELD_TYPES)`; `Mention` (nessun default Python significativo, nessun created_at — verificato → `bulk_insert_mappings` sicuro).
- Produces: stesso comportamento osservabile (conteggi, dedup, raw, warnings) con insert a batch da 1000.

- [ ] **Step 1: Write the failing-ish test (multi-batch)**

Appendi a `backend/tests/test_ingest_confirm_api.py` (riusa l'helper `_preview` del file):

```python
def test_confirm_bulk_inserts_over_1000_rows(client):
    # >1000 righe -> esercita il multi-batch; conteggi e dati identici al percorso storico
    project = client.post("/projects", json={"name": "Bulk"}).json()
    body = "\n".join(f"@u{i},testo numero {i},2026-05-01" for i in range(1200))
    csv = ("Author,Message,Date\n" + body + "\n").encode()
    preview = _preview(client, project["id"], "big.csv", csv)
    fp = preview["files"][0]
    mapping = {c["column"]: c["canonical_field"] for c in fp["proposed_mapping"] if c["canonical_field"]}
    resp = client.post(
        f"/projects/{project['id']}/ingest/confirm",
        json={"upload_id": preview["upload_id"],
              "files": [{"dataset_id": fp["dataset_id"], "mapping": mapping, "source_tool": None}]},
    )
    assert resp.status_code == 200
    result = resp.json()["results"][0]
    assert result["rows_ok"] == 1200
    assert result["rows_skipped"] == 0
    # spot-check dati reali in DB (il GET /mentions e' paginato a 500 max)
    page = client.get(f"/projects/{project['id']}/mentions?limit=5").json()
    assert len(page) == 5
    assert all(m["text"].startswith("testo numero") for m in page)
```

Run: `cd backend && .venv/bin/python -m pytest tests/test_ingest_confirm_api.py -o addopts="" -q` — questo test PASSA anche col codice attuale (è la guardia di equivalenza); i 5 test esistenti del file sono la rete anti-regressione. Annota il tempo di esecuzione (baseline).

- [ ] **Step 2: Implement bulk**

In `backend/app/api/ingest.py`: costante a livello modulo (vicino agli import) `_INSERT_BATCH = 1000`; poi sostituisci il loop (righe ~178-186):
```python
        rows_to_insert: list[dict] = []
        for record in kept:
            fields = {k: v for k, v in record.items() if k in canonical_keys}
            rows_to_insert.append({
                "project_id": project_id, "dataset_id": ds.id, "raw": record["raw"],
                "post_type": record.get("post_type"), **fields,
            })
            key = dedup_key(record)
            if key is not None:
                existing_keys.add(key)
        for i in range(0, len(rows_to_insert), _INSERT_BATCH):
            db.bulk_insert_mappings(Mention, rows_to_insert[i:i + _INSERT_BATCH])
```
NIENTE altro cambia: `ds.*`, template upsert, commit a fine request, `recompute_duplicates` dopo il commit — tutti invariati.

- [ ] **Step 3: Run confirm tests + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_ingest_confirm_api.py -o addopts="" -q` → PASS (6 test, incluso multi-batch; confronta il tempo col baseline — atteso visibilmente più rapido sul test da 1200).
Poi: `.venv/bin/python -m pytest -o addopts="" -q` → PASS.

- [ ] **Step 4: SMOKE POSTGRES (obbligatorio)**

```bash
docker rm -f ri-citest-db 2>/dev/null; docker run -d --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_DB=citest -p 5544:5432 postgres:16
for i in $(seq 1 20); do docker exec ri-citest-db pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done
cd backend && TEST_DATABASE_URL="postgresql+psycopg://postgres:pg@localhost:5544/citest" .venv/bin/python -m pytest tests/test_ingest_confirm_api.py tests/test_ingest_preview_api.py tests/test_mapping.py tests/test_normalize.py -o addopts="" -q
docker rm -f ri-citest-db
```
Expected: PASS su Postgres reale (bulk + JSON raw + preview).

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/ingest.py backend/tests/test_ingest_confirm_api.py
git commit -m 'perf(ingest): insert a batch da 1000 al confirm' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

### Task 3: Avviso "candidate alternative" nel wizard (frontend)

**Files:**
- Modify: `frontend/src/api.ts` (interfaccia `ColumnProposal`, righe ~57-62)
- Modify: `frontend/src/components/ingest/FileMappingCard.tsx`
- Test: build + vitest (nessun test nuovo: render-only; il tipo è coperto da tsc)

**Interfaces:**
- Consumes: `FilePreview.proposed_mapping[]` ora con `source === "demoted"` e `demoted_for` (Task 1); `SchemaField[]` (prop `fields` già nel componente — usa la sua label se disponibile, leggi il tipo in api.ts).
- Produces: riga informativa muted sotto l'hint ambra, raggruppata per campo.

- [ ] **Step 1: Tipo in `api.ts`**

In `ColumnProposal` (righe ~57-62) aggiungi `demoted_for?: string | null;`.

- [ ] **Step 2: Avviso in `FileMappingCard.tsx`**

Sopra il `return`, accanto ai calcoli esistenti (`coverage`/`missing`/`status`):
```tsx
  const demotedByField = new Map<string, string[]>();
  for (const p of file.proposed_mapping) {
    if (p.source === "demoted" && p.demoted_for) {
      demotedByField.set(p.demoted_for, [...(demotedByField.get(p.demoted_for) ?? []), p.column]);
    }
  }
  const fieldLabel = (f: string) => fields.find((x) => x.field === f)?.label ?? f;
```
(verifica la shape reale di `SchemaField` in api.ts: se il campo id si chiama diversamente da `field`, adatta `x.field`.)

Dentro `<CardContent>`, SUBITO DOPO il blocco dell'hint ambra `{status === "review" && (…)}`, aggiungi:
```tsx
        {demotedByField.size > 0 && (
          <div className="mb-2 rounded-md border border-border bg-muted/40 p-2 text-xs text-muted-foreground">
            {[...demotedByField.entries()].map(([field, cols]) => (
              <p key={field}>
                Anche {cols.join(", ")} {cols.length > 1 ? "potevano" : "poteva"} essere «{fieldLabel(field)}» — cambia dal menu se preferisci.
              </p>
            ))}
          </div>
        )}
```

- [ ] **Step 3: Run vitest + build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde (nessun test nuovo), build tsc/vite exit 0.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/api.ts frontend/src/components/ingest/FileMappingCard.tsx
git commit -m 'feat(ingest): avviso colonne alternative declassate nel wizard' -m 'Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>'
```

---

## Self-Review (controller)

**Spec coverage:** §1 guardia fuzzy → T1 Step 3c + test ✓; §2 best-column (copertura→lunghezza→ordine, template mai declassato, source="demoted"+demoted_for) → T1 Step 3e + 4 test ✓; §3 avviso wizard → T3 (demoted_for threading in T1 Step 4b-c) ✓; §4 skip-empty-overwrite + pieno-su-pieno pinnato → T1 Step 4a + 2 test ✓; §5 gate AI (KEY_FIELDS, template→mai, cap 40) → T1 Step 3a/3d + 3 test col CountingSuggester ✓; §6 bulk 1000 → T2 (test multi-batch 1200 + esistenti come guardia + smoke PG) ✓; e2e live file ADM → fase finishing (fuori piano) ✓.

**Placeholder scan:** un rinvio deliberato ("verifica la shape reale di SchemaField") con istruzione esplicita di leggere il tipo — non è un TBD, è un adattamento a schema esistente; tutto il resto è codice completo.

**Type consistency:** `demoted_for: str | None = None` identico su dataclass (T1-3b), schema Pydantic (T1-4b), costruzione (T1-4c), TS `demoted_for?: string | null` (T3-1); `KEY_FIELDS` tuple di 5 str = copia backend di RECOMMENDED_FIELDS frontend (due copie dichiarate in spec); `_INSERT_BATCH=1000` solo in ingest.py; `_CountingSuggester` estende `FakeMappingSuggester` reale (conftest non toccato — i test lo passano direttamente a `propose_mapping`).
