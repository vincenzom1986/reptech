# Confronto brand in "Chiedi ai dati" (onda ⑤) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Quando la domanda in "Chiedi ai dati" cita ≥2 brand, restituire un confronto (volume + share of voice + sentiment) calcolato dal backend, più il commento narrativo dell'LLM.

**Architecture:** L'LLM #1 (estrazione filtro) estrae anche i `brands`. Un helper PURO `brand_comparison` calcola le metriche per brand IN-MEMORY sulle righe già caricate (riuso `assign_themes` word-boundary + `summarize`). Il backend inietta il confronto nel contesto (l'LLM lo cita, non lo inventa) e lo ritorna come campo `comparison`. Il frontend mostra una tabella compatta + il commento.

**Tech Stack:** FastAPI, SQLAlchemy 2.0, React + TS + Tailwind, pytest/vitest.

## Global Constraints

- Backend test: `cd backend && .venv/bin/python -m pytest` (bare `python` NON in PATH). Frontend: `cd frontend && npx vitest run`; build `npm run build` (tsc strict + vite, pulita).
- **Numeri sempre dal backend** (helper puro): l'LLM riceve il confronto nel contesto e lo cita; non produce numeri.
- **Trigger ≥2 brand.** Con <2 brand → comportamento attuale (`comparison: null`), additivo/retro-compatibile. Fetta vuota → corto-circuito (nessuna LLM call), `comparison: null`.
- **Match brand = confine di parola** via `assign_themes` (parità col drill-down onda ③; un post che cita più brand conta per ognuno). **Share of voice** = `round(volume/Σvolumi*100, 1)` (0.0 se Σ=0). Brand con 0 menzioni **mostrati** (volume 0, SoV 0.0).
- Validazione brand: solo stringhe non vuote (trim), **dedup case-insensitive**, **cap 6**.
- Output riga confronto: `{brand: str, volume: int, share_of_voice: float, sentiment: {positive,neutral,negative,unknown}}`, ordinata per `volume` desc (tie → `brand` asc).
- Funzioni pure esistenti INTATTE. Nessuna migrazione, nessuna dipendenza nuova.
- Conventional Commits + trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

### Task 1: Backend — helper puro `brand_comparison`

**Files:**
- Create: `backend/app/metrics/brands.py`
- Test: `backend/tests/test_brand_comparison.py`

**Interfaces:**
- Consumes: `assign_themes` (`app/metrics/themes.py`), `summarize` (`app/metrics/aggregate.py`).
- Produces: `brand_comparison(rows: list[dict], brands: list[str]) -> list[dict]`.

- [ ] **Step 1: Write the failing test**

`backend/tests/test_brand_comparison.py`:
```python
from app.metrics.brands import brand_comparison


def test_brand_comparison_volume_sov_sentiment():
    rows = [
        {"text": "Eni sale", "sentiment": 1.0},
        {"text": "Eni crolla", "sentiment": -1.0},
        {"text": "Eni e Enel insieme", "sentiment": 0.0},  # conta per entrambi
        {"text": "Enel stabile", "sentiment": 0.0},
        {"text": "altro post", "sentiment": 1.0},          # nessun brand
    ]
    out = brand_comparison(rows, ["Eni", "Enel"])
    assert [o["brand"] for o in out] == ["Eni", "Enel"]    # Eni 3 > Enel 2
    eni, enel = out[0], out[1]
    assert eni["volume"] == 3 and enel["volume"] == 2
    assert eni["share_of_voice"] == 60.0 and enel["share_of_voice"] == 40.0  # 3/5, 2/5
    assert round(eni["share_of_voice"] + enel["share_of_voice"], 1) == 100.0
    assert eni["sentiment"] == {"positive": 1, "neutral": 1, "negative": 1, "unknown": 0}


def test_brand_comparison_zero_match_brand_shown():
    out = brand_comparison([{"text": "Eni", "sentiment": 0.0}], ["Eni", "Tesla"])
    tesla = next(o for o in out if o["brand"] == "Tesla")
    assert tesla["volume"] == 0 and tesla["share_of_voice"] == 0.0


def test_brand_comparison_empty_brands():
    assert brand_comparison([{"text": "x", "sentiment": 0.0}], []) == []


def test_brand_comparison_word_boundary_no_substring():
    # 'Eni' NON deve matchare 'Enimont'/'Enel'; solo il token esatto
    out = brand_comparison([{"text": "Enimont news", "sentiment": 0.0}], ["Eni", "Enel"])
    assert all(o["volume"] == 0 for o in out)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_brand_comparison.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.metrics.brands'`.

- [ ] **Step 3: Implement `brand_comparison`**

`backend/app/metrics/brands.py`:
```python
from __future__ import annotations

from app.metrics.aggregate import summarize
from app.metrics.themes import assign_themes


def brand_comparison(rows: list[dict], brands: list[str]) -> list[dict]:
    """Confronto per brand: volume, share of voice, sentiment.
    Match a confine di parola sul testo (riuso assign_themes); un post che cita più brand
    conta per ognuno. La SoV è la quota sul totale dei volumi dei brand (somma 100%)."""
    if not brands:
        return []
    entries = [{"id": f"brand{i}", "name": b, "keywords": [b]} for i, b in enumerate(brands)]
    by_brand, _ = assign_themes(rows, entries)
    out: list[dict] = []
    for e in entries:
        s = summarize(by_brand.get(e["id"], []))
        out.append({
            "brand": e["name"],
            "volume": s["total_mentions"],
            "sentiment": s["sentiment_breakdown"],
        })
    total = sum(o["volume"] for o in out)
    for o in out:
        o["share_of_voice"] = round(o["volume"] / total * 100, 1) if total else 0.0
    out.sort(key=lambda o: (-o["volume"], o["brand"]))
    return out
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_brand_comparison.py -v`
Expected: PASS (4 test).

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/brands.py backend/tests/test_brand_comparison.py
git commit -m "feat(ask): brand_comparison — volume/SoV/sentiment per brand (word-boundary)"
```

---

### Task 2: Backend — estrazione brand + endpoint `comparison`

**Files:**
- Modify: `backend/app/ai/ask.py` (`_coerce_filter` + prompt `extract_filter`)
- Modify: `backend/app/api/ask.py` (`_validate_brands` + wiring endpoint + response)
- Test: `backend/tests/test_ask_api.py` (aggiunge test) e `backend/tests/test_ask_context.py` (coerce brands)

**Interfaces:**
- Consumes: `brand_comparison` (Task 1); `FakeAskGenerator`/`get_ask_generator` esistenti.
- Produces: response `ask` con campo `comparison: list|None`; `_validate_brands(raw) -> list[str]`.

- [ ] **Step 1: Write the failing tests**

In `backend/tests/test_ask_context.py` (coercizione brands — funzione pura):
```python
def test_coerce_filter_keeps_brands():
    from app.ai.ask import _coerce_filter
    out = _coerce_filter({"from": None, "to": None, "channel": None, "brands": ["Eni", " ", "Enel", 5]})
    assert out["brands"] == ["Eni", "Enel"]   # vuoti/non-stringa scartati, trim
    assert _coerce_filter({})["brands"] == []  # default
```

Appendi a `backend/tests/test_ask_api.py`:
```python
def test_validate_brands_dedup_trim_cap():
    from app.api.ask import _validate_brands
    assert _validate_brands(["Eni", " eni ", "Enel", "", None, "Eni"]) == ["Eni", "Enel"]
    assert _validate_brands(["b1", "b2", "b3", "b4", "b5", "b6", "b7"]) == ["b1", "b2", "b3", "b4", "b5", "b6"]
    assert _validate_brands("notalist") == []


def _seed_brands(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="BC"); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, text="Eni sale", channel="WEB", sentiment=1.0,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="Eni cresce", channel="WEB", sentiment=1.0,
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="Eni e Enel", channel="WEB", sentiment=0.0,
                    published_at=datetime(2026, 5, 3, tzinfo=timezone.utc)),
            Mention(project_id=p.id, text="Enel", channel="WEB", sentiment=-1.0,
                    published_at=datetime(2026, 5, 4, tzinfo=timezone.utc)),
        ])
        s.commit()
        return p.id


def test_ask_brand_comparison_two_brands(client, db_engine):
    from app.ai.ask import FakeAskGenerator
    from app.api.ask import get_ask_generator
    from app.main import app
    pid = _seed_brands(db_engine)
    app.dependency_overrides[get_ask_generator] = lambda: FakeAskGenerator(filter={"brands": ["Eni", "Enel"]})
    try:
        body = client.post(f"/projects/{pid}/ask", json={"question": "confronta Eni e Enel"}).json()
    finally:
        app.dependency_overrides[get_ask_generator] = lambda: FakeAskGenerator()
    comp = body["comparison"]
    assert comp is not None
    assert [c["brand"] for c in comp] == ["Eni", "Enel"]      # Eni 3 > Enel 2
    assert comp[0]["volume"] == 3 and comp[0]["share_of_voice"] == 60.0
    assert comp[1]["volume"] == 2 and comp[1]["share_of_voice"] == 40.0


def test_ask_single_brand_no_comparison(client, db_engine):
    from app.ai.ask import FakeAskGenerator
    from app.api.ask import get_ask_generator
    from app.main import app
    pid = _seed_brands(db_engine)
    app.dependency_overrides[get_ask_generator] = lambda: FakeAskGenerator(filter={"brands": ["Eni"]})
    try:
        body = client.post(f"/projects/{pid}/ask", json={"question": "quanto si parla di Eni?"}).json()
    finally:
        app.dependency_overrides[get_ask_generator] = lambda: FakeAskGenerator()
    assert body["comparison"] is None


def test_ask_no_brands_comparison_null(client, db_engine):
    pid = _seed(db_engine)  # FakeAskGenerator del conftest: nessun brand
    body = client.post(f"/projects/{pid}/ask", json={"question": "che sentiment?"}).json()
    assert body["comparison"] is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_ask_context.py tests/test_ask_api.py -v`
Expected: FAIL — `_validate_brands` non esiste / `body["comparison"]` KeyError / `brands` non in `_coerce_filter`.

- [ ] **Step 3: Extend `app/ai/ask.py`**

Sostituisci `_coerce_filter` (righe 54-60) con:
```python
def _coerce_filter(data: object) -> dict:
    out: dict = {"from": None, "to": None, "channel": None, "brands": []}
    if isinstance(data, dict):
        for k in ("from", "to", "channel"):
            v = data.get(k)
            out[k] = str(v) if v not in (None, "") else None
        raw_brands = data.get("brands")
        if isinstance(raw_brands, list):
            out["brands"] = [b.strip() for b in raw_brands if isinstance(b, str) and b.strip()]
    return out
```
Nel prompt di `LiteLLMAskGenerator.extract_filter`, aggiungi la richiesta dei brand. Cambia la riga della consegna e l'esempio JSON:
```python
            "Usa SOLO canali dalla lista. Date in formato YYYY-MM-DD. "
            "Elenca anche i BRAND/entità che la domanda mette a confronto in 'brands' (lista di nomi); "
            "lista vuota se non è un confronto tra brand.\n"
            f"Domanda: {question}\n"
            'Rispondi SOLO con JSON: {"from": "YYYY-MM-DD"|null, "to": "YYYY-MM-DD"|null, "channel": "..."|null, "brands": ["..."]}'
```
(Le altre righe del prompt restano invariate.)

- [ ] **Step 4: Extend `app/api/ask.py`**

Aggiungi l'import in cima (dopo gli altri import `app.*`):
```python
from app.metrics.brands import brand_comparison
```
Aggiungi la funzione `_validate_brands` (dopo `validate_filter`):
```python
def _validate_brands(raw: object) -> list[str]:
    if not isinstance(raw, list):
        return []
    seen: set[str] = set()
    out: list[str] = []
    for b in raw:
        if not isinstance(b, str):
            continue
        s = b.strip()
        if not s or s.lower() in seen:
            continue
        seen.add(s.lower())
        out.append(s)
        if len(out) >= 6:
            break
    return out
```
Nell'endpoint `ask`, modifica il corpo. Dopo `used = validate_filter(...)` aggiungi:
```python
    brands = _validate_brands(raw.get("brands", []))
```
Nel ramo fetta vuota, aggiungi `"comparison": None`:
```python
    if not rows:
        return {"answer": "Nessun dato per il periodo/filtro selezionato.", "used_filter": used,
                "caveats": ["Nessuna mention nel periodo/canale richiesto."], "comparison": None}
```
Dopo `ctx = build_qa_context(...)`, prima del `try/answer`, calcola e inietta il confronto:
```python
    comparison = brand_comparison(rows, brands) if len(brands) >= 2 else None
    if comparison:
        ctx["brand_comparison"] = comparison
```
Cambia il return finale:
```python
    return {"answer": answer, "used_filter": used, "caveats": [], "comparison": comparison}
```

- [ ] **Step 5: Run tests + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_ask_context.py tests/test_ask_api.py -v`
Expected: PASS.
Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: tutto verde.

- [ ] **Step 6: Commit**

```bash
git add backend/app/ai/ask.py backend/app/api/ask.py backend/tests/test_ask_api.py backend/tests/test_ask_context.py
git commit -m "feat(ask): estrai brand dalla domanda + comparison nella response (>=2 brand)"
```

---

### Task 3: Frontend — tipo `comparison` + tabella in `AskPanel`

**Files:**
- Modify: `frontend/src/api.ts`
- Modify: `frontend/src/components/ask/AskPanel.tsx`

**Interfaces:**
- Consumes: `AskResult` (esteso); pattern barra sentiment di `ThemeCard`.
- Produces: `BrandComparisonRow`; tabella confronto in `AskPanel`.

- [ ] **Step 1: Add types in `api.ts`**

Sostituisci l'interfaccia `AskResult` (righe 356-360) con:
```typescript
export interface BrandComparisonRow {
  brand: string;
  volume: number;
  share_of_voice: number;
  sentiment: { positive: number; neutral: number; negative: number; unknown: number };
}

export interface AskResult {
  answer: string;
  used_filter: { from: string | null; to: string | null; channel: string | null };
  caveats: string[];
  comparison: BrandComparisonRow[] | null;
}
```

- [ ] **Step 2: Render the comparison table in `AskPanel.tsx`**

Nel blocco `{result && (...)}` (righe 70-76), inserisci la tabella PRIMA del `<p>` della risposta:
```tsx
      {result && (
        <Card><CardContent className="space-y-3 p-4">
          {filterChip && <div className="text-xs text-muted-foreground">{filterChip}</div>}
          {result.comparison && result.comparison.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Confronto brand</div>
              {result.comparison.map((b) => {
                const tot = b.sentiment.positive + b.sentiment.neutral + b.sentiment.negative || 1;
                const pct = (n: number) => `${Math.round((n / tot) * 100)}%`;
                return (
                  <div key={b.brand} className="rounded-md border border-border/60 p-2 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold">{b.brand}</span>
                      <span className="tabular-nums text-muted-foreground">{b.volume.toLocaleString("it-IT")} menzioni · {b.share_of_voice}% SoV</span>
                    </div>
                    <div className="mt-2 flex h-2 overflow-hidden rounded-full bg-muted">
                      <span className="bg-pos" style={{ width: pct(b.sentiment.positive) }} />
                      <span className="bg-neu" style={{ width: pct(b.sentiment.neutral) }} />
                      <span className="bg-neg" style={{ width: pct(b.sentiment.negative) }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
          <p className="whitespace-pre-wrap text-sm">{result.answer}</p>
          {result.caveats.length > 0 && <p className="text-xs text-amber-700">Note: {result.caveats.join(" · ")}</p>}
        </CardContent></Card>
      )}
```
(Il contenitore `CardContent` passa da `space-y-2` a `space-y-3` per dare aria tra tabella e risposta.)

- [ ] **Step 3: Test + build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde (il test `askData` esistente usa un fixture non tipizzato → non si rompe); build pulita (tsc strict — `comparison` è ora richiesto su `AskResult`, ma nessun literal tipizzato lo costruisce).

- [ ] **Step 4: Commit**

```bash
git add frontend/src/api.ts frontend/src/components/ask/AskPanel.tsx
git commit -m "feat(ask): tabella confronto brand (volume/SoV/sentiment) in AskPanel"
```

---

### Task 4 (verifica): full-suite + build

**Files:** nessuno.

- [ ] **Step 1: Backend** — Run: `cd backend && .venv/bin/python -m pytest -q` → all green.
- [ ] **Step 2: Frontend** — Run: `cd frontend && npx vitest run && npm run build` → all pass; build pulita.

---

### Task 5 (verifica e2e, manuale — Docker su)

**Files:** nessuno.

- [ ] **Step 1:** Ricostruisci il backend di verifica col codice nuovo: `docker compose -f docker-compose.yml -f <override-alt> up -d --build backend` (porte alt 8002/5434); il dev frontend :5200 ricarica da solo.
- [ ] **Step 2: API** — senza chiave LLM il `FakeAskGenerator` non gira sul container reale (usa LiteLLM): l'estrazione brand richiede la chiave. Verifica almeno la forma: `curl -s -X POST "http://localhost:8002/projects/9/ask" -H "Content-Type: application/json" -d '{"question":"confronta Eni e Enel"}' | python3 -c "import sys,json;d=json.load(sys.stdin);print('keys',sorted(d));print('comparison',d.get('comparison'))"` → la risposta contiene la chiave `comparison` (popolata se la chiave LLM estrae i brand, altrimenti `null`/502 senza chiave — coerente).
- [ ] **Step 3: Browser** (project 9, chiave LLM configurata): "Chiedi ai dati" → "confronta Eni e Enel nel periodo" → compare la **tabella confronto** (volume, SoV, barre sentiment) sopra il commento. Screenshot. (Se manca la chiave, documenta che la tabella dipende dall'estrazione brand LLM.)

---

## Self-Review (compilata)

**Spec coverage:**
- §3.1 estrazione brand (LLM #1 + `_coerce_filter` brands) → Task 2. ✓
- §3.2 `_validate_brands` (trim/dedup-ci/cap6) → Task 2. ✓
- §3.3 `brand_comparison` puro (assign_themes + summarize + SoV, ordinamento, 0-match) → Task 1. ✓
- §3.4 endpoint (trigger ≥2, inietta in ctx, response `comparison`, corto-circuito) → Task 2. ✓
- §4 frontend (`BrandComparisonRow`, `AskResult.comparison`, tabella con barra sentiment) → Task 3. ✓
- §5 test puro + endpoint + build + e2e → Task 1/2/3/4/5. ✓

**Placeholder scan:** nessun TBD/TODO; codice completo in ogni step.

**Type consistency:** `brand_comparison` ritorna `{brand, volume, sentiment}` + `share_of_voice` aggiunto (T1) → coincide con `BrandComparisonRow {brand, volume, share_of_voice, sentiment{positive,neutral,negative,unknown}}` (T3) e con ciò che l'endpoint ritorna in `comparison` (T2). `_coerce_filter` ora include `brands` (T2) letto da `_validate_brands` via `raw.get("brands")` nell'endpoint (T2). `sentiment_breakdown` di `summarize` ha esattamente le chiavi positive/neutral/negative/unknown (verificato in aggregate.py). ✓

**Nota cicli import:** `app/metrics/brands.py` importa da `app/metrics/{aggregate,themes}` (stesso layer metrics, nessun ciclo); `app/api/ask.py` importa `brand_comparison` da `app/metrics/brands` (api→metrics, ok). `assign_themes` inizializza `by_theme` con tutti gli id → i brand a 0 match sono presenti con `[]`.
