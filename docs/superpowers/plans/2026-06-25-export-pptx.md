# Export PPTX · Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generare un deck PowerPoint (.pptx) del report di progetto — KPI, sentiment, volume, canali, indici, temi, top autori, insight AI — con grafici nativi editabili, rispettando i filtri.

**Architecture:** Funzione pura `build_deck(...) -> bytes` (specchio di `excel.py`) con `python-pptx` e grafici nativi; endpoint `GET /export.pptx` (specchio di `export_xlsx`); link nel tab Report (`exportUrl` esteso). Nessuna migrazione.

**Tech Stack:** FastAPI + python-pptx (backend); React + TS + Vite + vitest (frontend). Test backend `pytest` (SQLite in-memory).

## Global Constraints

- **Nuova dipendenza `python-pptx>=0.6`** (pure-Python, nessuna dipendenza nativa) in `requirements.txt` + installata nel venv. Grafici **nativi** (`CategoryChartData` + `add_chart`), NON immagini (niente matplotlib).
- `build_deck` è **PURA** (no I/O DB, no LLM): riusa `summarize`/`post_type_breakdown`(via interactions in summarize)/`weekly_volume`/`enriched_top_authors`/`visibility_index`/`reputational_impact_index`/`theme_breakdown`. I numeri vengono SEMPRE dalle nostre funzioni.
- Slide **Temi** (#7) solo se `taxonomy`; **Insight AI** (#9) solo se `insight`. **0 righe** → solo Title + slide-nota "Nessun dato" (nessun crash). Deck completo = **9 slide**; senza i due condizionali = **7**; vuoto = **2**.
- Endpoint `GET /export.pptx` usa l'ULTIMO `AiInsight` salvato e l'ultima tassonomia (`_latest_taxonomy`) — **nessuna chiamata LLM** nell'export. Media type `application/vnd.openxmlformats-officedocument.presentationml.presentation`.
- Accento Violet `RGBColor(0x7C, 0x3A, 0xED)` sui titoli. Nessuna migrazione. Conventional Commits + trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`. Spec: `docs/superpowers/specs/2026-06-25-export-pptx-design.md`.

---

## File Structure

**Backend (create):** `backend/app/exports/pptx.py` (`build_deck`). Test: `backend/tests/test_pptx.py`.
**Backend (modify):** `backend/requirements.txt` (dep); `backend/app/api/output.py` (endpoint); `backend/tests/test_export_api.py` (endpoint test).
**Frontend (modify):** `frontend/src/api.ts` (+ `api.test.ts`) — `exportUrl` kind; `frontend/src/components/report/ExportPanel.tsx` — link PPTX.

---

## Task 1: Dipendenza + `build_deck` (puro)

**Files:**
- Modify: `backend/requirements.txt`
- Create: `backend/app/exports/pptx.py`
- Test: `backend/tests/test_pptx.py`

**Interfaces:**
- Consumes: `summarize`, `daily_visibility_components` (`app.metrics.aggregate`); `weekly_volume`, `enriched_top_authors` (`app.metrics.insights`); `theme_breakdown` (`app.metrics.themes`); `visibility_index`, `reputational_impact_index` (`app.metrics.indices`); `python-pptx`.
- Produces: `build_deck(rows: list[dict], config: dict, project_name: str, period: dict, insight: dict | None = None, taxonomy: list[dict] | None = None) -> bytes`.

- [ ] **Step 1: Add the dependency and install it**

Add to `backend/requirements.txt` (after the `openpyxl>=3.1` line):
```
python-pptx>=0.6
```
Install into the venv: `cd backend && .venv/bin/pip install "python-pptx>=0.6"`
Expected: installs `python-pptx` (and its deps lxml/Pillow/XlsxWriter). Verify: `.venv/bin/python -c "import pptx; print(pptx.__version__)"` prints a version.

- [ ] **Step 2: Write the failing tests**

`backend/tests/test_pptx.py`:
```python
import io

from pptx import Presentation

from app.exports.pptx import build_deck
from app.metrics.indices import DEFAULT_INDEX_CONFIG

ROWS = [
    {"author_handle": "@joe", "text": "love it", "channel": "x", "sentiment": 1.0, "reach": 100,
     "likes": 3, "post_type": "post", "published_at": "2026-05-01T00:00:00+00:00"},
    {"author_handle": "@ann", "text": "hate it", "channel": "web", "sentiment": -1.0, "reach": 50,
     "post_type": "reply", "published_at": "2026-05-08T00:00:00+00:00"},
]
PERIOD = {"from": "2026-05-01", "to": "2026-05-31", "channel": None}
TAXONOMY = [{"id": "amore", "name": "Amore", "description": "", "keywords": ["love"]}]
INSIGHT = {"summary": "Sintesi", "themes": [{"title": "T", "detail": "d"}], "anomalies": [],
           "recommendations": [{"title": "R", "detail": "fai X"}], "caveats": []}


def _slides(data: bytes) -> int:
    return len(Presentation(io.BytesIO(data)).slides)


def test_build_deck_full_is_valid_pptx_with_9_slides():
    data = build_deck(ROWS, DEFAULT_INDEX_CONFIG, "Progetto X", PERIOD, insight=INSIGHT, taxonomy=TAXONOMY)
    assert isinstance(data, bytes) and len(data) > 0
    assert _slides(data) == 9  # title+kpi+sentiment+volume+canali+indici+temi+top autori+insight


def test_build_deck_without_conditionals_has_7_slides():
    data = build_deck(ROWS, DEFAULT_INDEX_CONFIG, "Progetto X", PERIOD)
    assert _slides(data) == 7  # niente temi (no taxonomy) né insight


def test_build_deck_empty_rows_is_minimal():
    data = build_deck([], DEFAULT_INDEX_CONFIG, "Vuoto", PERIOD)
    assert _slides(data) == 2  # title + nota "Nessun dato"
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd backend && .venv/bin/python -m pytest tests/test_pptx.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.exports.pptx'`.

- [ ] **Step 4: Implement `app/exports/pptx.py`**

`backend/app/exports/pptx.py`:
```python
from __future__ import annotations

import io

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches, Pt

from app.metrics.aggregate import daily_visibility_components, summarize
from app.metrics.indices import reputational_impact_index, visibility_index
from app.metrics.insights import enriched_top_authors, weekly_volume
from app.metrics.themes import theme_breakdown

_ACCENT = RGBColor(0x7C, 0x3A, 0xED)


def _it(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _blank(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])  # layout vuoto


def _title(slide, text, top=0.4):
    box = slide.shapes.add_textbox(Inches(0.5), Inches(top), Inches(12.3), Inches(0.9))
    p = box.text_frame.paragraphs[0]
    p.text = text
    p.font.size = Pt(28)
    p.font.bold = True
    p.font.color.rgb = _ACCENT


def _bullets(slide, lines, top=1.5, size=18):
    tf = slide.shapes.add_textbox(Inches(0.7), Inches(top), Inches(12), Inches(5.5)).text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.font.size = Pt(size)


def _table(slide, headers, body, top=1.5):
    rows = len(body) + 1
    cols = len(headers)
    tbl = slide.shapes.add_table(rows, cols, Inches(0.7), Inches(top), Inches(12), Inches(0.4 * rows)).table
    for c, h in enumerate(headers):
        tbl.cell(0, c).text = h
    for r, line in enumerate(body, start=1):
        for c, val in enumerate(line):
            tbl.cell(r, c).text = val


def _bar(slide, categories, values, chart_type):
    cd = CategoryChartData()
    cd.categories = categories or ["—"]
    cd.add_series("Serie", tuple(values) or (0,))
    slide.shapes.add_chart(chart_type, Inches(0.7), Inches(1.5), Inches(12), Inches(5.3), cd)


def build_deck(rows, config, project_name, period, insight=None, taxonomy=None):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # 1. Title
    s = _blank(prs)
    _title(s, project_name, top=2.6)
    sub = ["Report di analisi"]
    if period.get("from") or period.get("to"):
        sub.append(f"Periodo: {period.get('from') or '…'} – {period.get('to') or '…'}")
    if period.get("channel"):
        sub.append(f"Canale: {period['channel']}")
    _bullets(s, sub, top=3.6)

    if not rows:
        s = _blank(prs)
        _title(s, "Nessun dato")
        _bullets(s, ["Nessun dato per i filtri selezionati."])
        out = io.BytesIO(); prs.save(out); return out.getvalue()

    summary = summarize(rows)
    sb = summary["sentiment_breakdown"]

    # 2. Panoramica
    s = _blank(prs); _title(s, "Panoramica")
    _bullets(s, [
        f"Mentions: {_it(summary['total_mentions'])}",
        f"Reach totale: {_it(summary['total_reach'])}",
        f"Interazioni: {_it(summary['total_interactions'])}",
        f"Sentiment — Positivo: {sb['positive']} · Neutro: {sb['neutral']} · Negativo: {sb['negative']}",
    ])

    # 3. Sentiment (torta)
    s = _blank(prs); _title(s, "Sentiment")
    cd = CategoryChartData()
    cd.categories = ["Positivo", "Neutro", "Negativo"]
    cd.add_series("Sentiment", (sb["positive"], sb["neutral"], sb["negative"]))
    s.shapes.add_chart(XL_CHART_TYPE.PIE, Inches(2.5), Inches(1.5), Inches(8), Inches(5), cd)

    # 4. Volume nel tempo (barre)
    wv = weekly_volume(rows)
    s = _blank(prs); _title(s, "Volume nel tempo")
    _bar(s, [w["week_start"] for w in wv], [w["volume"] for w in wv], XL_CHART_TYPE.COLUMN_CLUSTERED)

    # 5. Canali (barre)
    ch = summary["channel_breakdown"][:10]
    s = _blank(prs); _title(s, "Mention per canale")
    _bar(s, [str(c["channel"] or "(n/d)") for c in ch], [c["volume"] for c in ch], XL_CHART_TYPE.BAR_CLUSTERED)

    # 6. Indici
    vis = visibility_index(daily_visibility_components(rows), config["visibility_weights"])
    rep = reputational_impact_index(rows, config)
    s = _blank(prs); _title(s, "Indici")
    _bullets(s, [
        f"Indice di Visibilità: {vis['value']:.1f} / 100",
        f"Impatto Reputazionale: {rep['value']:.1f}",
        f"Copertura sentiment: {rep['coverage'] * 100:.0f}%",
    ])

    # 7. Temi (condizionale)
    if taxonomy:
        themes = theme_breakdown(rows, None, taxonomy, config)["themes"][:8]
        s = _blank(prs); _title(s, "Temi principali")
        _table(s, ["Tema", "Volume", "Share", "Sentiment"], [
            [t["name"], str(t["volume"]), f"{t['share'] * 100:.0f}%",
             f"{t['sentiment_score']:.2f}" if t["sentiment_score"] is not None else "—"]
            for t in themes
        ])

    # 8. Top autori
    authors = enriched_top_authors(rows)[:10]
    s = _blank(prs); _title(s, "Top autori")
    _table(s, ["Autore", "Mentions", "Pos/Neg", "Interaz. medie"], [
        [str(a["author_handle"]), str(a["mentions"]), f"{a['pos']}/{a['neg']}", str(a["interactions_avg"])]
        for a in authors
    ])

    # 9. Insight AI (condizionale)
    if insight:
        s = _blank(prs); _title(s, "Insight AI")
        lines = []
        if insight.get("summary"):
            lines.append(insight["summary"])
        for t in insight.get("themes", [])[:4]:
            lines.append(f"• {t.get('title', '')}: {t.get('detail', '')}")
        for r in insight.get("recommendations", [])[:4]:
            lines.append(f"→ {r.get('title', '')}: {r.get('detail', '')}")
        _bullets(s, lines or ["(nessun contenuto)"], size=14)

    out = io.BytesIO(); prs.save(out); return out.getvalue()
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_pptx.py -v`
Expected: PASS (3 tests).

- [ ] **Step 6: Commit**

```bash
git add backend/requirements.txt backend/app/exports/pptx.py backend/tests/test_pptx.py
git commit -m "feat(export): build_deck — deck PPTX con grafici nativi (python-pptx)"
```

---

## Task 2: Endpoint `GET /export.pptx`

**Files:**
- Modify: `backend/app/api/output.py`
- Test: `backend/tests/test_export_api.py` (aggiunge un test)

**Interfaces:**
- Consumes: `build_deck` (Task 1); `_fetch_rows`/`_get_or_seed_config`/`_require_project` (già in output.py); `_latest_taxonomy` (`app.api.themes`); `AiInsight` (già importato); `Project`.
- Produces: `GET /projects/{id}/export.pptx` → `Response` (pptx).

- [ ] **Step 1: Write the failing test**

Append to `backend/tests/test_export_api.py`:
```python
def test_export_pptx(client, db_engine):
    import io
    from pptx import Presentation
    pid = _seed(db_engine)
    r = client.get(f"/projects/{pid}/export.pptx")
    assert r.status_code == 200
    assert "presentationml.presentation" in r.headers["content-type"]
    assert "attachment" in r.headers["content-disposition"]
    prs = Presentation(io.BytesIO(r.content))
    assert len(prs.slides) >= 7  # deck completo senza insight/tassonomia
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_export_api.py::test_export_pptx -v`
Expected: FAIL (404 / no route).

- [ ] **Step 3: Add the endpoint**

In `backend/app/api/output.py`, extend the imports:
```python
from app.api.themes import _latest_taxonomy
from app.exports.pptx import build_deck
from app.models import AiInsight, Project
```
(`AiInsight` is already imported — change that line to `from app.models import AiInsight, Project`.)
Then append (after `export_xlsx`):
```python
@router.get("/projects/{project_id}/export.pptx")
def export_pptx(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> Response:
    project = _require_project(db, project_id)
    config = _get_or_seed_config(db, project_id).config
    rows = _fetch_rows(db, project_id, frm, to, channel)
    insight_row = db.query(AiInsight).filter(AiInsight.project_id == project_id).first()
    tax_row = _latest_taxonomy(db, project_id)
    data = build_deck(
        rows, config, project.name, {"from": frm, "to": to, "channel": channel},
        insight=insight_row.content if insight_row else None,
        taxonomy=tax_row.themes if tax_row else None,
    )
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": f'attachment; filename="project-{project_id}.pptx"'},
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && .venv/bin/python -m pytest tests/test_export_api.py -v`
Expected: PASS.

- [ ] **Step 5: Run the full backend suite (no regressions)**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: all green.

- [ ] **Step 6: Commit**

```bash
git add backend/app/api/output.py backend/tests/test_export_api.py
git commit -m "feat(export): endpoint GET /export.pptx (riusa ultimo insight + tassonomia)"
```

---

## Task 3: Frontend — `exportUrl` pptx + link nel Report

**Files:**
- Modify: `frontend/src/api.ts` (+ `frontend/src/api.test.ts`), `frontend/src/components/report/ExportPanel.tsx`

**Interfaces:**
- Consumes: `exportUrl` (esistente); `Button`/`Card` (esistenti); lucide `Presentation`/`Download`.
- Produces: `exportUrl(projectId, kind: "csv" | "xlsx" | "pptx", filters)`.

- [ ] **Step 1: Write the failing test**

Append to `frontend/src/api.test.ts`:
```typescript
test("exportUrl builds a pptx url with filters", () => {
  expect(exportUrl(7, "pptx", { from: "2026-05-01" })).toBe("/api/projects/7/export.pptx?from=2026-05-01");
});
```
(`exportUrl` is already imported in `api.test.ts`.)

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: FAIL — TS rejects `"pptx"` (the `kind` type is `"csv" | "xlsx"`).

- [ ] **Step 3: Extend the `kind` type in `api.ts`**

In `frontend/src/api.ts`, change the `exportUrl` signature:
```typescript
export function exportUrl(projectId: number, kind: "csv" | "xlsx" | "pptx", filters: AnalyticsFilters = {}): string {
  return `${BASE}/projects/${projectId}/export.${kind}${qs(filters)}`;
}
```

- [ ] **Step 4: Add the PPTX link to `ExportPanel`**

In `frontend/src/components/report/ExportPanel.tsx`, update the lucide import and add a third button:
```typescript
import { Download, Presentation } from "lucide-react";
```
and inside the `<div className="flex gap-2">`, after the CSV button:
```tsx
          <Button asChild variant="outline">
            <a href={exportUrl(projectId, "pptx", filters)}><Presentation className="mr-2 h-4 w-4" /> Esporta PPTX</a>
          </Button>
```

- [ ] **Step 5: Run test + build**

Run: `cd frontend && npx vitest run src/api.test.ts && npm run build`
Expected: test PASS; build clean (strict tsc).

- [ ] **Step 6: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts frontend/src/components/report/ExportPanel.tsx
git commit -m "feat(export): link 'Esporta PPTX' nel tab Report (exportUrl esteso)"
```

---

## Task 4 (verifica): full-suite + build

**Files:** nessuno.

- [ ] **Step 1: Backend full suite** — Run: `cd backend && .venv/bin/python -m pytest -q` → all green.
- [ ] **Step 2: Frontend tests + build** — Run: `cd frontend && npm test && npm run build` → all pass; build clean.

---

## Task 5 (verifica e2e, manuale)

**Files:** nessuno.

- [ ] **Step 1: Ricostruisci il backend di verifica** (deve includere `python-pptx` dal `requirements.txt` aggiornato): `docker compose -f docker-compose.yml -f docker-compose.verify.yml up -d --build backend`.
- [ ] **Step 2: API** — `curl -s -o /tmp/deck.pptx -w "%{http_code} %{content_type}\n" "http://localhost:8001/projects/3/export.pptx"` → 200 + `…presentationml.presentation`; poi `cd backend && .venv/bin/python -c "from pptx import Presentation; print(len(Presentation('/tmp/deck.pptx').slides), 'slide')"` → numero di slide plausibile (≥7).
- [ ] **Step 3: Browser** (frontend :5199) → progetto "test" → tab **Report** → bottone **"Esporta PPTX"** scarica il file; aprilo (o verifica il download). Screenshot del Report con i 3 bottoni di export.

---

## Self-Review (compilata)

**Spec coverage:**
- §2 dep `python-pptx` + `build_deck` puro (riuso funzioni, grafici nativi) → Task 1. ✓
- §2 endpoint `GET /export.pptx` (ultimo insight + tassonomia, no LLM) → Task 2. ✓
- §3 9 slide + condizionali Temi/Insight + empty-data → Task 1 (logica) + test. ✓
- §4 `exportUrl` esteso a pptx + link ExportPanel → Task 3. ✓
- §5 testing (build_deck apre PPTX valido + slide count; endpoint 200/content-type; exportUrl) → Task 1/2/3 + Task 4/5. ✓

**Placeholder scan:** nessun TBD/TODO; codice/comandi concreti. ✓

**Type consistency:** `build_deck(rows, config, project_name, period, insight=None, taxonomy=None) -> bytes` (Task 1) usato in Task 2; `exportUrl(projectId, kind: "csv"|"xlsx"|"pptx", filters)` (Task 3) ↔ ExportPanel. `_latest_taxonomy` (themes) e `AiInsight.content`/`ProjectThemes.themes` consumati correttamente. ✓

**Nota import:** `output.py` importa già `AiInsight` — Task 2 cambia quella riga in `from app.models import AiInsight, Project` (non aggiunge una riga duplicata).
