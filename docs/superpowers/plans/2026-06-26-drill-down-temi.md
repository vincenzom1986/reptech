# Drill-down sui cluster (onda ③) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cliccando un tema o un segnale debole nella sezione Temi, aprire un pannello inline con le conversazioni (mention) di quel cluster.

**Architecture:** Backend: helper puro `mentions_for_theme` (riusa i matcher word-boundary di `assign_themes`) + endpoint `GET /themes/{theme_id}/mentions` che pre-filtra i candidati in SQL con `ILIKE` (superset, portabile) e poi applica il filtro Python esatto (cap 50, per data). Frontend: componente `ThemeMentions` + ThemeCard/WeakSignals cliccabili con stato `{id, source}` in ThemesPanel (un solo pannello aperto).

**Tech Stack:** FastAPI, SQLAlchemy 2.0, React + TS + Tailwind, pytest/vitest.

## Global Constraints

- Backend test: `cd backend && .venv/bin/python -m pytest` (bare `python` NON in PATH). Frontend: `cd frontend && npx vitest run`; build `npm run build` (tsc strict + vite, pulita).
- **Match esatto = word-boundary** (riusa `_compile_matchers([theme])` di `app/metrics/themes.py`): `ILIKE` da solo NON basta (matcherebbe "venice" per "eni"). Flusso: SQL `ILIKE` → candidati; Python regex word-boundary → match esatti. `ILIKE` portabile (PG+SQLite via SQLAlchemy `.ilike(..., escape="\\")`); keyword **escapate** per LIKE.
- Endpoint: ultima tassonomia via `_latest_taxonomy`; 404 se tassonomia assente o `theme_id` inesistente; tema senza keyword → `{total:0, mentions:[]}`. Cap `_MENTIONS_CAP = 50`, ordinati per `published_at` **desc** (None in coda). Rispetta i filtri `from/to/channel` (via `_summary_where`). Output: `{theme_id, theme_name, total, mentions:[{id, author_handle, text, channel, sentiment, published_at(ISO|null), url}]}`.
- Funzioni pure esistenti intatte. Nessuna migrazione, nessuna dipendenza nuova. Solo token colore esistenti.
- Conventional Commits + trailer `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

---

### Task 1: Backend — helper puro `mentions_for_theme`

**Files:**
- Modify: `backend/app/metrics/themes.py`
- Test: `backend/tests/test_theme_mentions.py`

**Interfaces:**
- Consumes: `_compile_matchers` (già in themes.py).
- Produces: `mentions_for_theme(rows: list[dict], theme: dict) -> list[dict]` (le righe il cui `text` matcha le keyword del tema a confine di parola, case-insensitive).

- [ ] **Step 1: Write the failing test**

`backend/tests/test_theme_mentions.py`:
```python
from app.metrics.themes import mentions_for_theme

THEME = {"id": "energia", "name": "Energia", "description": "", "keywords": ["eni", "gas"]}


def _rows(*texts):
    return [{"id": i, "text": t} for i, t in enumerate(texts)]


def test_mentions_for_theme_word_boundary():
    rows = _rows("che eni oggi", "ENI spa quota", "prezzo del gas", "venice beach", "elegant", "altro")
    got = mentions_for_theme(rows, THEME)
    texts = [r["text"] for r in got]
    assert texts == ["che eni oggi", "ENI spa quota", "prezzo del gas"]  # 'venice'/'elegant' esclusi (no confine), 'altro' niente


def test_mentions_for_theme_no_keywords_is_empty():
    assert mentions_for_theme(_rows("eni"), {"id": "x", "name": "X", "keywords": []}) == []


def test_mentions_for_theme_handles_none_text():
    rows = [{"id": 1, "text": None}, {"id": 2, "text": "eni"}]
    assert [r["id"] for r in mentions_for_theme(rows, THEME)] == [2]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_theme_mentions.py -v`
Expected: FAIL — `ImportError: cannot import name 'mentions_for_theme'`.

- [ ] **Step 3: Implement `mentions_for_theme`**

In `backend/app/metrics/themes.py`, in fondo:
```python
def mentions_for_theme(rows: list[dict], theme: dict) -> list[dict]:
    """Righe il cui `text` matcha le keyword del tema (stesso match word-boundary di assign_themes)."""
    matchers = _compile_matchers([theme])
    if not matchers:
        return []
    _, pat = matchers[0]
    return [r for r in rows if pat.search(r.get("text") or "")]
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_theme_mentions.py -v`
Expected: PASS (3 test).

- [ ] **Step 5: Commit**

```bash
git add backend/app/metrics/themes.py backend/tests/test_theme_mentions.py
git commit -m "feat(themes): mentions_for_theme — match word-boundary delle mention di un tema"
```

---

### Task 2: Backend — endpoint `GET /themes/{theme_id}/mentions`

**Files:**
- Modify: `backend/app/api/themes.py`
- Test: `backend/tests/test_theme_mentions.py` (aggiunge test endpoint)

**Interfaces:**
- Consumes: `mentions_for_theme` (Task 1); `_latest_taxonomy`/`_require_project` (esistenti); `_summary_where` (`app.metrics.sql_summary`); `Mention`.
- Produces: `GET /projects/{project_id}/themes/{theme_id}/mentions` → dict (vedi Global Constraints).

- [ ] **Step 1: Write the failing test**

Appendi a `backend/tests/test_theme_mentions.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.models import Mention, Project, ProjectThemes


def _seed(db_engine):
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="P"); s.add(p); s.flush()
        s.add(ProjectThemes(project_id=p.id, themes=[
            {"id": "energia", "name": "Energia", "description": "", "keywords": ["eni"]},
        ]))
        rows = [
            Mention(project_id=p.id, channel="x", text="che eni oggi", sentiment=1.0,
                    published_at=datetime(2026, 5, 3, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", text="ENI spa", sentiment=-1.0,
                    published_at=datetime(2026, 5, 1, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="x", text="venice beach", sentiment=0.0,  # sottostringa, NON match
                    published_at=datetime(2026, 5, 2, tzinfo=timezone.utc)),
            Mention(project_id=p.id, channel="y", text="eni in altro canale", sentiment=0.0,
                    published_at=datetime(2026, 5, 4, tzinfo=timezone.utc)),
        ]
        s.add_all(rows); s.commit()
        return p.id


def test_theme_mentions_endpoint(client, db_engine):
    pid = _seed(db_engine)
    body = client.get(f"/projects/{pid}/themes/energia/mentions").json()
    assert body["theme_id"] == "energia" and body["theme_name"] == "Energia"
    assert body["total"] == 3  # i 3 'eni' veri; 'venice' escluso
    # ordinate per data desc: 05-04, 05-03, 05-01
    assert [m["text"] for m in body["mentions"]] == ["eni in altro canale", "che eni oggi", "ENI spa"]


def test_theme_mentions_respects_channel_filter(client, db_engine):
    pid = _seed(db_engine)
    body = client.get(f"/projects/{pid}/themes/energia/mentions?channel=y").json()
    assert body["total"] == 1 and body["mentions"][0]["text"] == "eni in altro canale"


def test_theme_mentions_404_unknown_theme(client, db_engine):
    pid = _seed(db_engine)
    assert client.get(f"/projects/{pid}/themes/nope/mentions").status_code == 404


def test_theme_mentions_404_no_taxonomy(client, db_engine):
    from sqlalchemy.orm import sessionmaker
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        p = Project(name="NT"); s.add(p); s.commit(); pid = p.id
    assert client.get(f"/projects/{pid}/themes/x/mentions").status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_theme_mentions.py -v`
Expected: FAIL (404 / no route).

- [ ] **Step 3: Add the endpoint**

In `backend/app/api/themes.py`, estendi gli import in cima:
```python
from sqlalchemy import or_, select
from app.models import Mention, ProjectThemes  # ProjectThemes già importato — aggiungi Mention
from app.metrics.sql_summary import _summary_where
from app.metrics.themes import mentions_for_theme, theme_breakdown  # theme_breakdown già importato — aggiungi mentions_for_theme
```
(Se `Mention`/`mentions_for_theme` risultassero già importati per altro, non duplicare.)
Poi, dopo le funzioni esistenti, aggiungi:
```python
_MENTIONS_CAP = 50
_MENTION_COLS = ("id", "author_handle", "text", "channel", "sentiment", "published_at", "url")


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/projects/{project_id}/themes/{theme_id}/mentions")
def theme_mentions(
    project_id: int,
    theme_id: str,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    db: Session = Depends(get_db),
) -> dict:
    _require_project(db, project_id)
    tax_row = _latest_taxonomy(db, project_id)
    if tax_row is None:
        raise HTTPException(status_code=404, detail="Nessuna tassonomia per il progetto.")
    theme = next((t for t in tax_row.themes if t.get("id") == theme_id), None)
    if theme is None:
        raise HTTPException(status_code=404, detail="Tema non trovato.")
    name = theme.get("name", theme_id)
    keywords = [k for k in theme.get("keywords", []) if k]
    if not keywords:
        return {"theme_id": theme_id, "theme_name": name, "total": 0, "mentions": []}

    conds = _summary_where(project_id, frm, to, channel)
    like = or_(*[Mention.text.ilike(f"%{_escape_like(kw)}%", escape="\\") for kw in keywords])
    cols = [getattr(Mention, c) for c in _MENTION_COLS]
    candidates: list[dict] = []
    for rec in db.execute(select(*cols).where(*conds, like)):
        r = dict(zip(_MENTION_COLS, rec))
        r["published_at"] = r["published_at"].isoformat() if r["published_at"] is not None else None
        candidates.append(r)

    matched = mentions_for_theme(candidates, theme)
    matched.sort(key=lambda m: m["published_at"] or "", reverse=True)
    return {"theme_id": theme_id, "theme_name": name, "total": len(matched), "mentions": matched[:_MENTIONS_CAP]}
```
NB: `_summary_where` non crea cicli di import (sql_summary legge ProjectThemes diretto, non importa app.api). `Mention.text.ilike(..., escape="\\")` è portabile (Postgres ILIKE / SQLite lower-LIKE).

- [ ] **Step 4: Run tests + full suite**

Run: `cd backend && .venv/bin/python -m pytest tests/test_theme_mentions.py -v`
Expected: PASS (3 pure + 4 endpoint).
Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: tutto verde.

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/themes.py backend/tests/test_theme_mentions.py
git commit -m "feat(themes): endpoint GET /themes/{id}/mentions (ILIKE+word-boundary, cap 50)"
```

---

### Task 3: Frontend — API + componente `ThemeMentions`

**Files:**
- Modify: `frontend/src/api.ts` (+ `frontend/src/api.test.ts`)
- Create: `frontend/src/components/themes/ThemeMentions.tsx`

**Interfaces:**
- Consumes: `qs`/`BASE` (api.ts), `sentimentTone` (`@/lib/sentimentTone`).
- Produces: `ThemeMention`, `ThemeMentionsResult`, `getThemeMentions(projectId, themeId, filters) -> Promise<ThemeMentionsResult>`; componente `ThemeMentions`.

- [ ] **Step 1: Write the failing test**

Appendi a `frontend/src/api.test.ts`:
```typescript
import { getThemeMentions } from "./api";

test("getThemeMentions GETs the theme mentions endpoint with filters", async () => {
  const fake = { theme_id: "energia", theme_name: "Energia", total: 3, mentions: [] };
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(fake), { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  const out = await getThemeMentions(7, "energia", { channel: "x" });
  expect(out.total).toBe(3);
  expect(spy).toHaveBeenCalledWith("/api/projects/7/themes/energia/mentions?channel=x");
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: FAIL — `getThemeMentions` non esiste.

- [ ] **Step 3: Add types + function in `api.ts`**

In coda a `frontend/src/api.ts`:
```typescript
export interface ThemeMention {
  id: number;
  author_handle: string | null;
  text: string | null;
  channel: string | null;
  sentiment: number | null;
  published_at: string | null;
  url: string | null;
}

export interface ThemeMentionsResult {
  theme_id: string;
  theme_name: string;
  total: number;
  mentions: ThemeMention[];
}

export async function getThemeMentions(projectId: number, themeId: string, filters: AnalyticsFilters = {}): Promise<ThemeMentionsResult> {
  const r = await fetch(`${BASE}/projects/${projectId}/themes/${themeId}/mentions${qs(filters)}`);
  if (!r.ok) throw new Error(`getThemeMentions failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 4: Run the API test (passes)**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: PASS.

- [ ] **Step 5: Create `ThemeMentions.tsx`**

`frontend/src/components/themes/ThemeMentions.tsx`:
```tsx
import { useEffect, useState } from "react";
import { AnalyticsFilters, ThemeMentionsResult, getThemeMentions } from "@/api";
import { sentimentTone } from "@/lib/sentimentTone";

const TONE: Record<string, string> = {
  pos: "bg-pos/15 text-pos", neg: "bg-neg/15 text-neg",
  neu: "bg-muted text-muted-foreground", na: "text-muted-foreground",
};

export function ThemeMentions({ projectId, themeId, filters }: { projectId: number; themeId: string; filters: AnalyticsFilters }) {
  const [data, setData] = useState<ThemeMentionsResult | null>(null);
  useEffect(() => {
    setData(null);
    getThemeMentions(projectId, themeId, filters).then(setData).catch(() => setData(null));
  }, [projectId, themeId, filters]);

  if (!data) return <p className="mt-3 border-t border-border pt-3 text-xs text-muted-foreground">Caricamento conversazioni…</p>;
  if (data.mentions.length === 0) return <p className="mt-3 border-t border-border pt-3 text-xs text-muted-foreground">Nessuna conversazione per questo tema.</p>;
  return (
    <div className="mt-3 space-y-2 border-t border-border pt-3">
      <div className="text-[11px] font-medium text-muted-foreground">{data.mentions.length} di {data.total} conversazioni</div>
      <div className="max-h-80 space-y-2 overflow-y-auto pr-1">
        {data.mentions.map((m) => {
          const t = sentimentTone(m.sentiment);
          return (
            <div key={m.id} className="rounded-md border border-border/60 p-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium">{m.author_handle ?? "(n/d)"}</span>
                <span className="flex items-center gap-1.5 text-[10px] text-muted-foreground">
                  {m.channel ?? "—"}{m.published_at ? ` · ${m.published_at.slice(0, 10)}` : ""}
                  <span className={`rounded-full px-1.5 py-0.5 ${TONE[t.tone]}`}>{t.label}</span>
                </span>
              </div>
              <p className="mt-1 line-clamp-3 text-muted-foreground">{m.text ?? ""}</p>
            </div>
          );
        })}
      </div>
    </div>
  );
}
```

- [ ] **Step 6: Build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde (incl. il nuovo `getThemeMentions`); build pulita.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts frontend/src/components/themes/ThemeMentions.tsx
git commit -m "feat(themes): API getThemeMentions + componente ThemeMentions"
```

---

### Task 4: Frontend — drill-down cliccabile (ThemeCard + WeakSignals + ThemesPanel)

**Files:**
- Modify: `frontend/src/components/themes/ThemeCard.tsx`, `frontend/src/components/themes/WeakSignals.tsx`, `frontend/src/components/themes/ThemesPanel.tsx`

**Interfaces:**
- Consumes: `ThemeMentions` (Task 3); `AnalyticsFilters`, `Theme`.
- Produces: card/segnali cliccabili che aprono `ThemeMentions` inline; stato `{id, source}` in ThemesPanel.

- [ ] **Step 1: ThemeCard cliccabile + pannello inline**

In `frontend/src/components/themes/ThemeCard.tsx`: estendi le props e rendi il contenuto un bottone; mostra `ThemeMentions` quando `open`. Aggiungi import:
```tsx
import { AnalyticsFilters } from "@/api";
import { ThemeMentions } from "./ThemeMentions";
```
Cambia la firma e il markup:
```tsx
export function ThemeCard({ theme, projectId, filters, open, onToggle }: {
  theme: Theme; projectId: number; filters: AnalyticsFilters; open: boolean; onToggle: () => void;
}) {
  const d = deltaLabel(theme.delta_volume_pct);
  const total = theme.sentiment.pos + theme.sentiment.neu + theme.sentiment.neg || 1;
  const pct = (n: number) => `${Math.round((n / total) * 100)}%`;
  return (
    <Card className={open ? "ring-2 ring-primary/40" : ""}>
      <CardContent className="p-4">
        <button type="button" onClick={onToggle} className="w-full text-left" aria-expanded={open}>
          <div className="flex items-start justify-between gap-2">
            <div>
              <div className="text-sm font-semibold">{theme.name}</div>
              {theme.description && <p className="text-xs text-muted-foreground">{theme.description}</p>}
            </div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-bold tabular-nums">{theme.volume}</span>
              {d && <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${DELTA_TONE[d.tone]}`} title="crescita vs periodo precedente">{d.text}</span>}
            </div>
          </div>
          <div className="mt-3 flex h-2 overflow-hidden rounded-full bg-muted">
            <span className="bg-pos" style={{ width: pct(theme.sentiment.pos) }} />
            <span className="bg-neu" style={{ width: pct(theme.sentiment.neu) }} />
            <span className="bg-neg" style={{ width: pct(theme.sentiment.neg) }} />
          </div>
          <div className="mt-2 flex items-center justify-between text-[11px] text-muted-foreground">
            <span>{theme.top_channel ?? "—"}</span>
            <span>{pct(theme.sentiment.pos)} pos · {pct(theme.sentiment.neg)} neg</span>
          </div>
        </button>
        {open && <ThemeMentions projectId={projectId} themeId={theme.id} filters={filters} />}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 2: WeakSignals items cliccabili + pannello inline**

In `frontend/src/components/themes/WeakSignals.tsx`: aggiungi import e props, rendi ogni item cliccabile, mostra `ThemeMentions` per l'item aperto.
```tsx
import { AnalyticsFilters, Theme } from "@/api";
import { ThemeMentions } from "./ThemeMentions";
```
Firma + item:
```tsx
export function WeakSignals({ themes, focus, projectId, filters, openId, onToggle }: {
  themes: Theme[]; focus: string; projectId: number; filters: AnalyticsFilters; openId: string | null; onToggle: (id: string) => void;
}) {
  const flagged = sortByFocus(weakSignals(themes), focus).slice(0, 5);
  if (flagged.length === 0) return null;
  return (
    <Card>
      <CardContent className="p-4">
        <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Segnali deboli</div>
        <div className="mt-3 grid gap-2 md:grid-cols-2">
          {flagged.map((t) => (
            <div key={t.id} className={`rounded-lg border p-3 ${openId === t.id ? "border-primary/50 ring-2 ring-primary/30" : "border-border"}`}>
              <button type="button" onClick={() => onToggle(t.id)} className="w-full text-left" aria-expanded={openId === t.id}>
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold">{t.name}</span>
                  <span className="text-xs text-muted-foreground tabular-nums">{t.volume} menzioni</span>
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {t.weak_signal.reasons.map((r) => (
                    <span key={r} className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${REASON_TONE[r] ?? "bg-muted text-muted-foreground"}`}>
                      {weakSignalLabel(r)}
                    </span>
                  ))}
                </div>
              </button>
              {openId === t.id && <ThemeMentions projectId={projectId} themeId={t.id} filters={filters} />}
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
```
(`Theme` ora è importato esplicitamente; rimuovi l'eventuale import duplicato se `Theme` era già importato.)

- [ ] **Step 3: ThemesPanel — stato `{id, source}` e prop passate**

In `frontend/src/components/themes/ThemesPanel.tsx`: aggiungi lo stato e azzeralo al cambio filtri; passa le props a WeakSignals/ThemeCard.
1. Stato (dopo gli altri `useState`):
```tsx
  const [open, setOpen] = useState<{ id: string; source: "grid" | "weak" } | null>(null);
  const toggle = (id: string, source: "grid" | "weak") =>
    setOpen((o) => (o && o.id === id && o.source === source ? null : { id, source }));
```
2. Nel `useEffect` che carica i temi, azzera `open` quando ricarichi:
```tsx
  useEffect(() => { setData(null); setOpen(null); getThemes(projectId, filters).then(setData).catch(() => setData(null)); }, [projectId, filters]);
```
3. Passa le props a `WeakSignals` e a `ThemeCard`:
```tsx
      <WeakSignals themes={data.themes} focus={data.meta?.focus ?? "emergent"}
        projectId={projectId} filters={filters}
        openId={open?.source === "weak" ? open.id : null} onToggle={(id) => toggle(id, "weak")} />
      <div className="grid gap-4 md:grid-cols-2">
        {data.themes.map((t) => (
          <ThemeCard key={t.id} theme={t} projectId={projectId} filters={filters}
            open={open?.source === "grid" && open.id === t.id} onToggle={() => toggle(t.id, "grid")} />
        ))}
      </div>
```

- [ ] **Step 4: Test + build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde; build pulita (tsc strict — le nuove props sono tutte tipizzate).

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/themes/ThemeCard.tsx frontend/src/components/themes/WeakSignals.tsx frontend/src/components/themes/ThemesPanel.tsx
git commit -m "feat(themes): drill-down inline cliccando tema/segnale debole (un pannello per volta)"
```

---

### Task 5 (verifica): full-suite + build

**Files:** nessuno.

- [ ] **Step 1: Backend** — Run: `cd backend && .venv/bin/python -m pytest -q` → all green.
- [ ] **Step 2: Frontend** — Run: `cd frontend && npm test && npm run build` → all pass; build pulita.

---

### Task 6 (verifica e2e, manuale — Docker su)

**Files:** nessuno.

- [ ] **Step 1:** Ricostruisci il backend di verifica col codice nuovo: `docker compose -f docker-compose.yml -f <override-alt> up -d --build backend` (porte alt 8002/5434); il dev frontend :5200 ricarica da solo.
- [ ] **Step 2: API** — `curl -s "http://localhost:8002/projects/9/themes" | python3 -c "import sys,json;d=json.load(sys.stdin);print([t['id'] for t in d.get('themes',[])][:5])"` per un `theme_id` reale, poi `curl -s "http://localhost:8002/projects/9/themes/<id>/mentions" | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['theme_name'],'total',d['total'],'mostrate',len(d['mentions']))"` → 200, total>0, mention coerenti (cap ≤50), nessun falso positivo di sottostringa.
- [ ] **Step 3: Browser** (project 9, con tassonomia) → tab **Temi** → click su una **card tema** → si apre il pannello con le conversazioni (autore · testo · canale · chip sentiment · data); ricliccare richiude; click su un **segnale debole** → idem; un solo pannello aperto per volta. Screenshot.

---

### Task 7 (rifinitura post-e2e): tasto "Mostra conversazioni" esplicito + link al post originale

**Contesto:** dopo l'e2e, l'utente ha scelto: NON tutta la card cliccabile, ma un **tasto/chevron esplicito** «Mostra/Nascondi conversazioni» che apre il box scrollabile (già `max-h-80 overflow-y-auto`), così la lista temi resta compatta; e ogni conversazione deve avere un **link al post originale** (campo `url`, già servito dall'endpoint e già nel tipo `ThemeMention`). Solo frontend, nessuna dipendenza nuova (`lucide-react` già presente: `ChevronDown`, `ExternalLink`).

**Files:**
- Modify: `frontend/src/components/themes/ThemeMentions.tsx` (link `url` per riga)
- Modify: `frontend/src/components/themes/ThemeCard.tsx` (tasto esplicito al posto della card-bottone)
- Modify: `frontend/src/components/themes/WeakSignals.tsx` (tasto esplicito per item)

**Interfaces:** props invariate (`open`/`onToggle`/`openId` restano); cambia solo il markup interno. `m.url: string | null` già nel tipo `ThemeMention`.

- [ ] **Step 1: `ThemeMentions.tsx` — link al post originale (file completo)**

```tsx
import { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { AnalyticsFilters, ThemeMentionsResult, getThemeMentions } from "@/api";
import { sentimentTone } from "@/lib/sentimentTone";

const TONE: Record<string, string> = {
  pos: "bg-pos/15 text-pos", neg: "bg-neg/15 text-neg",
  neu: "bg-muted text-muted-foreground", na: "text-muted-foreground",
};

export function ThemeMentions({ projectId, themeId, filters }: { projectId: number; themeId: string; filters: AnalyticsFilters }) {
  const [data, setData] = useState<ThemeMentionsResult | null>(null);
  useEffect(() => {
    setData(null);
    getThemeMentions(projectId, themeId, filters).then(setData).catch(() => setData(null));
  }, [projectId, themeId, filters]);

  if (!data) return <p className="mt-3 border-t border-border pt-3 text-xs text-muted-foreground">Caricamento conversazioni…</p>;
  if (data.mentions.length === 0) return <p className="mt-3 border-t border-border pt-3 text-xs text-muted-foreground">Nessuna conversazione per questo tema.</p>;
  return (
    <div className="mt-3 space-y-2 border-t border-border pt-3">
      <div className="text-[11px] font-medium text-muted-foreground">{data.mentions.length} di {data.total} conversazioni</div>
      <div className="max-h-80 space-y-2 overflow-y-auto pr-1">
        {data.mentions.map((m) => {
          const t = sentimentTone(m.sentiment);
          return (
            <div key={m.id} className="rounded-md border border-border/60 p-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium">{m.author_handle ?? "(n/d)"}</span>
                <span className="flex items-center gap-1.5 text-[10px] text-muted-foreground">
                  {m.channel ?? "—"}{m.published_at ? ` · ${m.published_at.slice(0, 10)}` : ""}
                  <span className={`rounded-full px-1.5 py-0.5 ${TONE[t.tone]}`}>{t.label}</span>
                  {m.url && (
                    <a href={m.url} target="_blank" rel="noopener noreferrer" title="Apri il post originale" className="text-primary hover:text-primary/80">
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </span>
              </div>
              <p className="mt-1 line-clamp-3 text-muted-foreground">{m.text ?? ""}</p>
            </div>
          );
        })}
      </div>
    </div>
  );
}
```

- [ ] **Step 2: `ThemeCard.tsx` — tasto esplicito (file completo)**

```tsx
import { ChevronDown } from "lucide-react";
import { AnalyticsFilters, Theme } from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { deltaLabel } from "@/lib/deltaFormat";
import { ThemeMentions } from "./ThemeMentions";

const DELTA_TONE: Record<string, string> = {
  up: "bg-pos/15 text-pos",
  down: "bg-neg/15 text-neg",
  flat: "bg-muted text-muted-foreground",
};

export function ThemeCard({ theme, projectId, filters, open, onToggle }: {
  theme: Theme; projectId: number; filters: AnalyticsFilters; open: boolean; onToggle: () => void;
}) {
  const d = deltaLabel(theme.delta_volume_pct);
  const total = theme.sentiment.pos + theme.sentiment.neu + theme.sentiment.neg || 1;
  const pct = (n: number) => `${Math.round((n / total) * 100)}%`;
  return (
    <Card className={open ? "ring-2 ring-primary/40" : ""}>
      <CardContent className="p-4">
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="text-sm font-semibold">{theme.name}</div>
            {theme.description && <p className="text-xs text-muted-foreground">{theme.description}</p>}
          </div>
          <div className="flex items-center gap-2">
            <span className="text-sm font-bold tabular-nums">{theme.volume}</span>
            {d && <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${DELTA_TONE[d.tone]}`} title="crescita vs periodo precedente">{d.text}</span>}
          </div>
        </div>
        <div className="mt-3 flex h-2 overflow-hidden rounded-full bg-muted">
          <span className="bg-pos" style={{ width: pct(theme.sentiment.pos) }} />
          <span className="bg-neu" style={{ width: pct(theme.sentiment.neu) }} />
          <span className="bg-neg" style={{ width: pct(theme.sentiment.neg) }} />
        </div>
        <div className="mt-2 flex items-center justify-between text-[11px] text-muted-foreground">
          <span>{theme.top_channel ?? "—"}</span>
          <span>{pct(theme.sentiment.pos)} pos · {pct(theme.sentiment.neg)} neg</span>
        </div>
        <button type="button" onClick={onToggle} aria-expanded={open} className="mt-3 flex items-center gap-1 text-xs font-medium text-primary hover:underline">
          <ChevronDown className={`h-3.5 w-3.5 transition-transform ${open ? "rotate-180" : ""}`} />
          {open ? "Nascondi conversazioni" : "Mostra conversazioni"}
        </button>
        {open && <ThemeMentions projectId={projectId} themeId={theme.id} filters={filters} />}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 3: `WeakSignals.tsx` — tasto esplicito per item (file completo)**

```tsx
import { ChevronDown } from "lucide-react";
import { AnalyticsFilters, Theme } from "@/api";
import { Card, CardContent } from "@/components/ui/card";
import { sortByFocus, weakSignalLabel, weakSignals } from "@/lib/themesView";
import { ThemeMentions } from "./ThemeMentions";

const REASON_TONE: Record<string, string> = {
  emerging: "bg-primary/15 text-primary",
  very_negative: "bg-neg/15 text-neg",
  high_engagement: "bg-amber-500/15 text-amber-700",
};

export function WeakSignals({ themes, focus, projectId, filters, openId, onToggle }: {
  themes: Theme[]; focus: string; projectId: number; filters: AnalyticsFilters; openId: string | null; onToggle: (id: string) => void;
}) {
  const flagged = sortByFocus(weakSignals(themes), focus).slice(0, 5);
  if (flagged.length === 0) return null;
  return (
    <Card>
      <CardContent className="p-4">
        <div className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Segnali deboli</div>
        <div className="mt-3 grid gap-2 md:grid-cols-2">
          {flagged.map((t) => (
            <div key={t.id} className={`rounded-lg border p-3 ${openId === t.id ? "border-primary/50 ring-2 ring-primary/30" : "border-border"}`}>
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold">{t.name}</span>
                <span className="text-xs text-muted-foreground tabular-nums">{t.volume} menzioni</span>
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {t.weak_signal.reasons.map((r) => (
                  <span key={r} className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${REASON_TONE[r] ?? "bg-muted text-muted-foreground"}`}>
                    {weakSignalLabel(r)}
                  </span>
                ))}
              </div>
              <button type="button" onClick={() => onToggle(t.id)} aria-expanded={openId === t.id} className="mt-2 flex items-center gap-1 text-xs font-medium text-primary hover:underline">
                <ChevronDown className={`h-3.5 w-3.5 transition-transform ${openId === t.id ? "rotate-180" : ""}`} />
                {openId === t.id ? "Nascondi conversazioni" : "Mostra conversazioni"}
              </button>
              {openId === t.id && <ThemeMentions projectId={projectId} themeId={t.id} filters={filters} />}
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 4: Test + build** — Run: `cd frontend && npx vitest run && npm run build` → vitest verde (41); build pulita (tsc strict).

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/themes/ThemeMentions.tsx frontend/src/components/themes/ThemeCard.tsx frontend/src/components/themes/WeakSignals.tsx
git commit -m "feat(themes): tasto Mostra conversazioni esplicito + link al post originale"
```

---

## Self-Review (compilata)

**Spec coverage:**
- §3 `mentions_for_theme` puro → Task 1; endpoint `GET /themes/{id}/mentions` (ILIKE candidati + filtro word-boundary + cap 50 + ordinamento data desc + 404 + filtri) → Task 2. ✓
- §4 `getThemeMentions` + `ThemeMentions` → Task 3; ThemeCard/WeakSignals cliccabili + ThemesPanel `{id, source}` (un pannello per volta, no doppio render) → Task 4. ✓
- §5 test: pure word-boundary + endpoint (parità/filtri/404/cap) + api.test + build + e2e → Task 1/2/3/5/6. ✓
- §6 escaping LIKE (`_escape_like` + `escape="\\"`) → Task 2; cap 50, "primi per data" → Task 2. ✓

**Placeholder scan:** nessun TBD/TODO; codice completo in ogni step.

**Type consistency:** `mentions_for_theme(rows, theme)` (T1) usato dall'endpoint (T2); `getThemeMentions(projectId, themeId, filters)` + `ThemeMention`/`ThemeMentionsResult` (T3) usati da `ThemeMentions` (T3) e dalle card (T4); le nuove props di `ThemeCard`(open/onToggle/projectId/filters) e `WeakSignals`(openId/onToggle/projectId/filters) combaciano con ciò che passa `ThemesPanel` (T4) tramite lo stato `{id, source}`. ✓

**Nota cicli import:** `app/api/themes.py` importa `_summary_where` da `app/metrics/sql_summary.py` (metrics, non api) → nessun ciclo. `Mention`/`mentions_for_theme` aggiunti agli import esistenti senza duplicati.
