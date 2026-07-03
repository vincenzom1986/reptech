# Guida "da rivedere" + alias Page Type→canale — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Il file Brandwatch "Mention Data Export" auto-mappa il canale da "Page Type" (→ `✓ pronto`), e quando un file resta `⚠ da rivedere` una riga guida spiega quali campi chiave mancano e cosa fare.

**Architecture:** Due pezzi indipendenti. (1) Backend: un alias in più nel dizionario `FIELD_ALIASES["channel"]` di `mapping.py` — nessuna logica nuova, solo dati. (2) Frontend: un helper puro `reviewHintText` in `lib/coverage.ts` (testato con vitest) reso da `FileMappingCard` quando lo stato è `review`.

**Tech Stack:** Python 3 + rapidfuzz (backend mapping), React + TS + Tailwind + Vitest (frontend).

## Global Constraints
- NO migrazione, NO nuova dipendenza, NO chiamata LLM. Smoke Postgres NON necessario (nessun SQL/DB toccato).
- Alias `"page type"` aggiunto **solo** all'insieme `channel`; nessun'altra riga di `FIELD_ALIASES` cambia.
- Hint reso **solo** per `status === "review"`; `✓ pronto` e `saltato` invariati. Riga guida **sempre visibile** (non tooltip/hover).
- Copy IT esatta (singolare/plurale) come nelle Task sotto — da usare verbatim.
- Frontend: NIENTE component-test (no jsdom/testing-library) → solo vitest su funzioni pure + `npm run build`.
- Trailer commit ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/ingest/mapping.py` — modifica 1 riga: aggiunge `"page type"` a `FIELD_ALIASES["channel"]`.
- `backend/tests/test_mapping.py` — aggiunge 1 test (formato Title-Case "Mention Data Export" + guardia anti-regressione).
- `frontend/src/lib/coverage.ts` — aggiunge la funzione pura `reviewHintText`.
- `frontend/src/lib/coverage.test.ts` — aggiunge il `describe("reviewHintText", …)`.
- `frontend/src/components/ingest/FileMappingCard.tsx` — rende la riga guida in cima a `CardContent` quando `status === "review"`.

---

### Task 1: Backend — alias "Page Type" → `channel`

**Files:**
- Modify: `backend/app/ingest/mapping.py:28` (la riga `"channel": {…}` dentro `FIELD_ALIASES`)
- Test: `backend/tests/test_mapping.py` (append)

**Interfaces:**
- Consumes: `propose_mapping(headers: list[str], sample_rows: list[dict], *, template=None, suggester=None) -> list[ColumnProposal]` (già esistente). `ColumnProposal` ha `.column`, `.canonical_field`, `.confidence`, `.source`.
- Produces: nulla di nuovo (solo un alias in più); il comportamento osservabile è che l'header "Page Type" → `canonical_field == "channel"`.

- [ ] **Step 1: Write the failing test**

Appendi in fondo a `backend/tests/test_mapping.py` (il file inizia già con `from app.ingest.mapping import propose_mapping` e definisce `def _by_col(proposals): return {p.column: p for p in proposals}` — riusali, non ridefinirli):

```python
def test_heuristic_maps_brandwatch_mention_export_title_case():
    # Real Brandwatch "Mention Data Export" (Title Case) column names.
    # Prima del fix "Page Type" non era riconosciuto -> il canale restava vuoto
    # e il file finiva in "da rivedere". Deve mappare a channel.
    headers = [
        "Query Id", "Query Name", "Date", "Title", "Snippet", "Full Text", "Url",
        "Domain", "Sentiment", "Emotion", "Page Type", "Language", "Country Code",
        "Author", "Avatar", "Checked",
    ]
    props = _by_col(propose_mapping(headers, []))
    assert props["Page Type"].canonical_field == "channel"
    assert props["Page Type"].source == "heuristic"
    assert props["Page Type"].confidence == 1.0
    # gli altri campi chiave restano mappati come prima
    assert props["Date"].canonical_field == "published_at"
    assert props["Full Text"].canonical_field == "text"
    assert props["Sentiment"].canonical_field == "sentiment"
    assert props["Author"].canonical_field == "author_handle"


def test_page_type_alias_does_not_swallow_neighbors():
    # Guardia anti-regressione: "page type" NON deve fare falso-positivo fuzzy
    # su colonne vicine. "Media Type" resta media_type; "Post Type" non finisce su channel.
    props = _by_col(propose_mapping(["Media Type", "Post Type"], []))
    assert props["Media Type"].canonical_field == "media_type"
    assert props["Post Type"].canonical_field != "channel"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_mapping.py::test_heuristic_maps_brandwatch_mention_export_title_case -q`
Expected: FAIL — `props["Page Type"].canonical_field` è `None` (o non `"channel"`), perché "page type" non è ancora un alias.

- [ ] **Step 3: Add the alias**

In `backend/app/ingest/mapping.py`, riga 28, aggiungi `"page type"` all'insieme di `channel`:

```python
    "channel": {"channel", "canale", "platform", "piattaforma", "source", "network", "social network", "media provider", "page type"},
```

(Nessun'altra riga cambia.)

- [ ] **Step 4: Run both new tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_mapping.py -q`
Expected: PASS (inclusi i due nuovi test e tutti i preesistenti del file).

- [ ] **Step 5: Run the full backend suite once**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: PASS, nessuna regressione.

- [ ] **Step 6: Commit**

```bash
git add backend/app/ingest/mapping.py backend/tests/test_mapping.py
git commit -m "$(printf 'feat(ingest): riconosci \"Page Type\" come canale (Brandwatch Mention Export)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: Frontend — helper `reviewHintText` + riga guida in `FileMappingCard`

**Files:**
- Modify: `frontend/src/lib/coverage.ts` (append la funzione pura)
- Test: `frontend/src/lib/coverage.test.ts` (append un `describe`)
- Modify: `frontend/src/components/ingest/FileMappingCard.tsx` (rende la riga guida)

**Interfaces:**
- Consumes: `fieldCoverage(mapping) -> { field, label, covered }[]` (già in `coverage.ts`). In `FileMappingCard`, `coverage` è già `fieldCoverage(mapping)` e `status: "ready" | "review" | "skip"` è già calcolato.
- Produces: `reviewHintText(missingLabels: string[]): string`.

- [ ] **Step 1: Write the failing vitest test**

Appendi a `frontend/src/lib/coverage.test.ts` (il file importa già da `./coverage` e usa `describe/it/expect` di vitest). Aggiungi `reviewHintText` all'import esistente `import { fieldCoverage } from "./coverage";` → `import { fieldCoverage, reviewHintText } from "./coverage";`, poi:

```ts
describe("reviewHintText", () => {
  it("singolare: nomina l'unico campo mancante", () => {
    const s = reviewHintText(["canale"]);
    expect(s).toContain("Manca 1 campo chiave: canale.");
    expect(s).toContain('colonna "Campo canonico"');
    expect(s).not.toContain("Mancano");
  });

  it("plurale: conteggio + elenco nell'ordine dato", () => {
    const s = reviewHintText(["canale", "sentiment"]);
    expect(s).toContain("Mancano 2 campi chiave: canale, sentiment.");
    expect(s.startsWith("Mancano 2")).toBe(true);
  });
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && npx vitest run src/lib/coverage.test.ts`
Expected: FAIL — `reviewHintText` non esportata da `./coverage`.

- [ ] **Step 3: Add the pure helper**

Appendi in fondo a `frontend/src/lib/coverage.ts`:

```ts
export function reviewHintText(missingLabels: string[]): string {
  const n = missingLabels.length;
  const list = missingLabels.join(", ");
  if (n === 1) {
    return `Manca 1 campo chiave: ${list}. Assegnalo nella colonna "Campo canonico" qui sotto, oppure importa comunque se è voluto.`;
  }
  return `Mancano ${n} campi chiave: ${list}. Assegnali nella colonna "Campo canonico" qui sotto, oppure importa comunque se è voluto.`;
}
```

- [ ] **Step 4: Run the vitest test to verify it passes**

Run: `cd frontend && npx vitest run src/lib/coverage.test.ts`
Expected: PASS.

- [ ] **Step 5: Render the hint in `FileMappingCard`**

In `frontend/src/components/ingest/FileMappingCard.tsx`:

(a) Estendi l'import esistente `import { fieldCoverage } from "@/lib/coverage";` a:
```tsx
import { fieldCoverage, reviewHintText } from "@/lib/coverage";
```

(b) Dentro `<CardContent>`, **come primo figlio** (prima della riga `{file.warnings.map(...)}`), aggiungi:
```tsx
        {status === "review" && (
          <p className="mb-2 flex items-start gap-1.5 rounded-md border border-amber-500/30 bg-amber-500/10 p-2 text-xs text-amber-700">
            <span aria-hidden>⚠</span>
            <span>{reviewHintText(coverage.filter((c) => !c.covered).map((c) => c.label))}</span>
          </p>
        )}
```
(`status` e `coverage` sono già in scope nel componente — vedi righe 23-25 e 25 dell'attuale `FileMappingCard.tsx`. Nessun altro cambiamento.)

- [ ] **Step 6: Run the full frontend suite + build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde (incl. i due nuovi `reviewHintText`), `npm run build` (tsc + vite) exit 0 senza errori. (Un avviso Rollup pre-esistente "chunks larger than 500 kB" non è un errore ed è estraneo a questa modifica.)

- [ ] **Step 7: Commit**

```bash
git add frontend/src/lib/coverage.ts frontend/src/lib/coverage.test.ts frontend/src/components/ingest/FileMappingCard.tsx
git commit -m "$(printf 'feat(ingest): riga guida \"da rivedere\" che nomina i campi chiave mancanti\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (controller)

**Spec coverage:**
- §0 alias "Page Type"→channel → Task 1 Step 3 ✓; test (Page Type→channel + guardia Post/Media Type) → Task 1 Step 1 ✓.
- §1 helper puro `reviewHintText` (singolare/plurale, coda copy) → Task 2 Step 3 ✓; test 1-vs-N → Task 2 Step 1 ✓.
- §2 rendering solo in `review`, sempre visibile, in cima a CardContent → Task 2 Step 5 ✓.
- Testing: pytest mapping + vitest puro + build → coperti; smoke Postgres non necessario (dichiarato); smoke live (preambolo, auto-map, hint) → fase finishing.

**Placeholder scan:** nessun TODO/TBD. Copy IT verbatim nelle due Task. Test non tautologici (Page Type conf 1.0 vs guardia !=channel; singolare nomina il campo, plurale conta+elenca).

**Type consistency:** `reviewHintText(missingLabels: string[]): string` identica in helper (Task 2 Step 3), test (Step 1) e call-site FileMappingCard (Step 5, `coverage.filter(!covered).map(label)` → `string[]`). `fieldCoverage(...)[].label` è `string` (definito in coverage.ts) → input coerente.
