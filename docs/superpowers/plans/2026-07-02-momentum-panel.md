# Pannello momentum "Cosa sta cambiando" — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Pannello lazy in cima alla Dashboard che mostra il momentum: variazione dei KPI headline (window-over-window) + temi in crescita/calo.

**Architecture:** Endpoint lazy `GET /analytics/momentum` che fetcha periodo corrente + precedente (`previous_window`, stesso pattern del tab Temi), calcola la pura `momentum_kpis` (deltas) e riusa `theme_breakdown` → pura `theme_movers` (rising/falling da `delta_volume_pct`). Frontend: pannello `WhatsChanging` lazy (bottone) con chip KPI + due liste movers, helper puro `momentumFormat`. Deterministico, no LLM, nessuna migrazione.

**Tech Stack:** FastAPI + SQLAlchemy (backend), React + TS + Vite (frontend), pytest + vitest.

## Global Constraints

- DETERMINISTICO, NO LLM; nessuna migrazione DB; nessuna nuova dipendenza. Endpoint **lazy** (nessun costo finché il pannello non è aperto; il summary always-on resta invariato).
- `momentum_kpis` va in `insights.py` (usa `interactions` — GIÀ importato lì; nessun `assign_themes` → niente ciclo con themes). `theme_movers` va in `themes.py` (deriva da `theme_breakdown`, già lì).
- KPI shape: lista di `{key, label, kind, current, previous, delta}`. `kind:"count"` (mentions/interactions) → `delta` = variazione % (`(cur-prev)/prev*100`, None se prev None o ==0). `kind:"share"` (positive_pct/negative_pct) → `delta` = differenza in **punti** (`cur-prev`, None se prev None). Soglie sentiment: pos `>0.33`, neg `<-0.33`.
- `theme_movers`: da `theme_breakdown(...).themes` (ogni tema ha già `delta_volume_pct` [None se prev None/≤0], `id/name/volume/sentiment_score`), `rising`=delta>0 desc, `falling`=delta<0 asc, cap `top_n=5`, esclusi `delta_volume_pct is None`.
- Endpoint: `_require_project` (404 cross-org); fetch corrente+prev con derivazione `eff_start=frm or min(days)`, `eff_end=to or max(days)` (come `app/api/themes.py`); no taxonomy (`_load_taxonomy` falsy) → `{kpis, movers:{rising:[],falling:[]}, needs_generation:true}`.
- **SMOKE POSTGRES** consigliato (doppio fetch datetime via `previous_window`/`_fetch_rows`; aggregazioni PURE su righe, nessun GROUP BY nuovo): driver `postgresql+psycopg://` v3, throwaway :5544.
- Frontend: pannello lazy (bottone), helper puro `momentumFormat` (vitest); NIENTE component-test (no jsdom) → build.
- Trailer commit EXACT: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure

- `backend/app/metrics/insights.py` — **modify**: aggiungi `momentum_kpis`.
- `backend/app/metrics/themes.py` — **modify**: aggiungi `theme_movers`.
- `backend/app/api/analytics.py` — **modify**: import + endpoint `momentum`.
- `backend/tests/test_momentum.py` — **create**: pure + endpoint.
- `frontend/src/api.ts` — **modify**: tipi `MomentumKpi/ThemeMover/Momentum` + `fetchMomentum`.
- `frontend/src/lib/momentumFormat.ts` — **create**: `formatDelta`, `deltaTone`.
- `frontend/src/lib/momentumFormat.test.ts` — **create**.
- `frontend/src/components/dashboard/WhatsChanging.tsx` — **create**.
- `frontend/src/components/dashboard/Dashboard.tsx` — **modify**: monta `<WhatsChanging>`.

---

### Task 1: Backend — `momentum_kpis` + `theme_movers` + endpoint

**Files:**
- Modify: `backend/app/metrics/insights.py`
- Modify: `backend/app/metrics/themes.py`
- Modify: `backend/app/api/analytics.py`
- Test: `backend/tests/test_momentum.py` (create)

**Interfaces:**
- Consumes: `interactions` (già importato in insights.py), `theme_breakdown` (themes.py), `previous_window` (insights.py), `_fetch_rows`/`_load_taxonomy`/`_get_or_seed_config`/`_require_project` (analytics.py).
- Produces:
  - `momentum_kpis(rows, prev_rows) -> list[dict]` (insights.py)
  - `theme_movers(breakdown, top_n=5) -> {"rising":[...], "falling":[...]}` (themes.py)
  - endpoint `GET /projects/{id}/analytics/momentum` → `{"kpis":[...], "movers":{"rising":[...],"falling":[...]}, "needs_generation":bool}`

- [ ] **Step 1: Write the failing pure tests**

Crea `backend/tests/test_momentum.py`:

```python
from app.metrics.insights import momentum_kpis
from app.metrics.themes import theme_movers


def _row(sent, likes=0):
    return {"sentiment": sent, "likes": likes, "comments": 0, "shares": 0, "engagement": None}


def test_momentum_kpis_deltas():
    cur = [_row(0.9), _row(0.9), _row(-0.9), _row(0.0)]   # 4 mentions, 2 pos, 1 neg
    prev = [_row(0.9), _row(-0.9)]                         # 2 mentions, 1 pos, 1 neg
    k = {d["key"]: d for d in momentum_kpis(cur, prev)}
    assert k["mentions"]["current"] == 4 and k["mentions"]["previous"] == 2
    assert k["mentions"]["delta"] == 100.0                 # (4-2)/2*100
    assert k["mentions"]["kind"] == "count"
    # % positivi: 50.0 ora vs 50.0 prima → 0 punti; % negativi 25.0 vs 50.0 → -25.0 punti
    assert k["positive_pct"]["kind"] == "share"
    assert k["positive_pct"]["delta"] == 0.0
    assert k["negative_pct"]["delta"] == -25.0


def test_momentum_kpis_no_prev():
    k = {d["key"]: d for d in momentum_kpis([_row(0.9)], None)}
    assert k["mentions"]["previous"] is None and k["mentions"]["delta"] is None


def test_momentum_kpis_prev_zero_count():
    # prev vuoto (0 mentions) → delta None (niente divisione per zero)
    k = {d["key"]: d for d in momentum_kpis([_row(0.9)], [])}
    assert k["mentions"]["previous"] == 0 and k["mentions"]["delta"] is None


def test_theme_movers_orders_and_filters():
    bd = {"themes": [
        {"id": "a", "name": "A", "volume": 100, "delta_volume_pct": 40, "sentiment_score": 0.2},
        {"id": "b", "name": "B", "volume": 50, "delta_volume_pct": -30, "sentiment_score": -0.1},
        {"id": "c", "name": "C", "volume": 10, "delta_volume_pct": None, "sentiment_score": None},
        {"id": "d", "name": "D", "volume": 80, "delta_volume_pct": 10, "sentiment_score": 0.0},
    ]}
    m = theme_movers(bd, top_n=5)
    assert [t["id"] for t in m["rising"]] == ["a", "d"]     # 40 desc, 10; None escluso
    assert [t["id"] for t in m["falling"]] == ["b"]         # -30
    assert m["rising"][0]["name"] == "A" and m["rising"][0]["volume"] == 100
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_momentum.py -q`
Expected: FAIL con `ImportError` (`momentum_kpis`/`theme_movers` non definiti).

- [ ] **Step 3: Implement `momentum_kpis` in `insights.py`**

Aggiungi in `backend/app/metrics/insights.py` (in fondo o vicino a `previous_window`; `interactions` è già importato a riga 8):

```python
def momentum_kpis(rows: list[dict], prev_rows: list[dict] | None) -> list[dict]:
    """KPI window-over-window. mentions/interactions (kind 'count') → delta variazione %;
    positive_pct/negative_pct (kind 'share') → delta in punti percentuali. delta None se prev
    assente o (per i count) prev==0."""
    def block(rs):
        n = len(rs)
        inter = round(sum(interactions(r) for r in rs))
        pos = sum(1 for r in rs if r.get("sentiment") is not None and r["sentiment"] > 0.33)
        neg = sum(1 for r in rs if r.get("sentiment") is not None and r["sentiment"] < -0.33)
        return {"mentions": n, "interactions": inter,
                "positive_pct": round(pos / n * 100, 1) if n else 0.0,
                "negative_pct": round(neg / n * 100, 1) if n else 0.0}
    cur = block(rows)
    prev = block(prev_rows) if prev_rows is not None else None

    def ratio_delta(c, p):
        if p is None or p == 0:
            return None
        return round((c - p) / p * 100, 1)

    def point_delta(c, p):
        if p is None:
            return None
        return round(c - p, 1)

    def entry(key, label, kind, fn):
        p = prev[key] if prev is not None else None
        return {"key": key, "label": label, "kind": kind,
                "current": cur[key], "previous": p, "delta": fn(cur[key], p)}

    return [
        entry("mentions", "Mentions", "count", ratio_delta),
        entry("interactions", "Interazioni", "count", ratio_delta),
        entry("positive_pct", "% Positivi", "share", point_delta),
        entry("negative_pct", "% Negativi", "share", point_delta),
    ]
```

- [ ] **Step 4: Implement `theme_movers` in `themes.py`**

Aggiungi in `backend/app/metrics/themes.py` (dopo `theme_breakdown`):

```python
def theme_movers(breakdown: dict, top_n: int = 5) -> dict:
    """Temi in crescita/calo dall'output di theme_breakdown (delta_volume_pct già calcolato).
    Esclude i temi con delta_volume_pct None (prev assente/base zero)."""
    scored = [t for t in breakdown.get("themes", []) if t.get("delta_volume_pct") is not None]

    def view(t):
        return {"id": t.get("id"), "name": t.get("name"), "volume": t.get("volume"),
                "delta_volume_pct": t.get("delta_volume_pct"),
                "sentiment_score": t.get("sentiment_score")}

    rising = sorted([t for t in scored if t["delta_volume_pct"] > 0],
                    key=lambda t: -t["delta_volume_pct"])[:top_n]
    falling = sorted([t for t in scored if t["delta_volume_pct"] < 0],
                     key=lambda t: t["delta_volume_pct"])[:top_n]
    return {"rising": [view(t) for t in rising], "falling": [view(t) for t in falling]}
```

- [ ] **Step 5: Run the pure tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_momentum.py -q`
Expected: PASS (i 4 test pura).

- [ ] **Step 6: Add the endpoint in `analytics.py`**

In `backend/app/api/analytics.py`:
1. Estendi gli import: a riga 10 aggiungi `momentum_kpis, previous_window` all'import da `app.metrics.insights` (→ `from app.metrics.insights import word_cloud, momentum_kpis, previous_window`); a riga 13 aggiungi `theme_breakdown, theme_movers` all'import da `app.metrics.themes` (→ `from app.metrics.themes import theme_network, theme_breakdown, theme_movers`).
2. Aggiungi l'endpoint (accanto agli altri analytics, es. dopo `analytics_theme_network`):

```python
@router.get("/projects/{project_id}/analytics/momentum")
def analytics_momentum(
    project_id: int,
    frm: str | None = Query(None, alias="from"),
    to: str | None = Query(None),
    channel: str | None = Query(None),
    exclude_spam: bool = Query(True),
    exclude_duplicates: bool = Query(True),
    db: Session = Depends(get_db),
    ctx: AuthCtx = Depends(get_current_user),
) -> dict:
    _require_project(db, project_id, ctx)
    rows = _fetch_rows(db, project_id, frm, to, channel, exclude_spam=exclude_spam, exclude_duplicates=exclude_duplicates)
    days = [r["published_at"][:10] for r in rows if r.get("published_at")]
    eff_start = frm or (min(days) if days else None)
    eff_end = to or (max(days) if days else None)
    prev_rows = None
    if eff_start and eff_end:
        pf, pt = previous_window(eff_start, eff_end)
        prev_rows = _fetch_rows(db, project_id, pf, pt, channel, exclude_spam=exclude_spam, exclude_duplicates=exclude_duplicates)
    kpis = momentum_kpis(rows, prev_rows)
    taxonomy, _ = _load_taxonomy(db, project_id)
    if not taxonomy:
        return {"kpis": kpis, "movers": {"rising": [], "falling": []}, "needs_generation": True}
    config = _get_or_seed_config(db, project_id).config
    bd = theme_breakdown(rows, prev_rows, taxonomy, config)
    return {"kpis": kpis, "movers": theme_movers(bd), "needs_generation": False}
```

- [ ] **Step 7: Write the failing endpoint tests**

Aggiungi a `backend/tests/test_momentum.py` i test endpoint. Usa il fixture `client` + il pattern di seed di `tests/test_interaction_peak.py`/`tests/test_sentiment_peak.py` (leggi per i nomi reali dei fixture: progetto, org, come si creano Mention con `published_at`/`sentiment`; e come si crea una tassonomia `ProjectThemes` — vedi `tests/` esistenti che testano `/themes`). Struttura:

```python
def test_momentum_endpoint_no_taxonomy(client, seeded_two_windows):
    # progetto SENZA tassonomia → kpis presenti, movers vuoti, needs_generation True
    pid = seeded_two_windows
    r = client.get(f"/projects/{pid}/analytics/momentum")
    assert r.status_code == 200
    body = r.json()
    assert body["needs_generation"] is True
    assert body["movers"] == {"rising": [], "falling": []}
    assert any(k["key"] == "mentions" for k in body["kpis"])


def test_momentum_endpoint_cross_org_404(client_other_org, seeded_two_windows):
    pid = seeded_two_windows
    r = client_other_org.get(f"/projects/{pid}/analytics/momentum")
    assert r.status_code == 404
```

(Se un fixture con tassonomia è facile da costruire riusando i fixture esistenti che generano `ProjectThemes`, aggiungi anche un test che asserisce `needs_generation False` + `movers` popolati con un periodo corrente a volume maggiore del precedente. Se creare la tassonomia nel test è oneroso, il caso "with taxonomy" è coperto dallo smoke live; NON forzare un fixture fragile.)

- [ ] **Step 8: Run to verify endpoint tests fail then pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_momentum.py -q`
Expected: prima FAIL (route mancante) → dopo Step 6 già presente → PASS. Poi la suite intera: `cd backend && .venv/bin/python -m pytest -q` → PASS.

- [ ] **Step 9: MANDATORY-ish Postgres smoke**

```bash
docker rm -f ri-citest-db 2>/dev/null; docker run -d --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_DB=citest -p 5544:5432 postgres:16
sleep 4
cd backend && TEST_DATABASE_URL="postgresql+psycopg://postgres:pg@localhost:5544/citest" .venv/bin/python -m pytest tests/test_momentum.py -q
docker rm -f ri-citest-db
```
Expected: PASS su Postgres (doppio fetch datetime via previous_window). Se emerge una discrepanza datetime, allinea nel fetch e rilancia SQLite + Postgres.

- [ ] **Step 10: Commit**

```bash
git add backend/app/metrics/insights.py backend/app/metrics/themes.py backend/app/api/analytics.py backend/tests/test_momentum.py
git commit -m "$(printf 'feat(analytics): endpoint momentum (KPI window-over-window + temi movers)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: Frontend — tipi/fetch + helper `momentumFormat` + pannello `WhatsChanging`

**Files:**
- Modify: `frontend/src/api.ts`
- Create: `frontend/src/lib/momentumFormat.ts`
- Create: `frontend/src/lib/momentumFormat.test.ts`
- Create: `frontend/src/components/dashboard/WhatsChanging.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`

**Interfaces:**
- Consumes: endpoint `GET /analytics/momentum` → `{kpis: MomentumKpi[], movers:{rising:ThemeMover[], falling:ThemeMover[]}, needs_generation:boolean}`.
- Produces: `fetchMomentum`, `formatDelta`, `deltaTone`, `<WhatsChanging projectId filters />`.

- [ ] **Step 1: Write the failing helper test**

Crea `frontend/src/lib/momentumFormat.test.ts`:

```ts
import { test, expect } from "vitest";
import { formatDelta, deltaTone } from "./momentumFormat";

test("formatDelta count vs share vs null", () => {
  expect(formatDelta("count", 12.3)).toBe("+12,3%");
  expect(formatDelta("count", -5)).toBe("-5%");
  expect(formatDelta("share", 3.2)).toBe("+3,2 pp");
  expect(formatDelta("count", null)).toBe("—");
});

test("deltaTone: up-is-good tranne negative_pct", () => {
  expect(deltaTone("mentions", 10)).toBe("pos");
  expect(deltaTone("mentions", -10)).toBe("neg");
  expect(deltaTone("negative_pct", 5)).toBe("neg");   // più negativi = male
  expect(deltaTone("negative_pct", -5)).toBe("pos");
  expect(deltaTone("mentions", null)).toBe("neutral");
  expect(deltaTone("mentions", 0)).toBe("neutral");
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && npx vitest run src/lib/momentumFormat.test.ts`
Expected: FAIL (modulo inesistente).

- [ ] **Step 3: Implement `momentumFormat.ts`**

Crea `frontend/src/lib/momentumFormat.ts`:

```ts
export function formatDelta(kind: "count" | "share", delta: number | null): string {
  if (delta === null) return "—";
  const sign = delta > 0 ? "+" : "";
  const n = delta.toLocaleString("it-IT");
  return kind === "share" ? `${sign}${n} pp` : `${sign}${n}%`;
}

export function deltaTone(key: string, delta: number | null): "pos" | "neg" | "neutral" {
  if (delta === null || delta === 0) return "neutral";
  const upIsGood = key !== "negative_pct";
  return delta > 0 === upIsGood ? "pos" : "neg";
}
```

- [ ] **Step 4: Run the helper test to verify it passes**

Run: `cd frontend && npx vitest run src/lib/momentumFormat.test.ts`
Expected: PASS.

- [ ] **Step 5: Add types + fetch in `api.ts`**

Aggiungi (accanto agli altri tipi/fetch analytics):

```ts
export interface MomentumKpi { key: string; label: string; kind: "count" | "share"; current: number; previous: number | null; delta: number | null }
export interface ThemeMover { id: string; name: string; volume: number; delta_volume_pct: number; sentiment_score: number | null }
export interface Momentum { kpis: MomentumKpi[]; movers: { rising: ThemeMover[]; falling: ThemeMover[] }; needs_generation: boolean }

export async function fetchMomentum(projectId: number, filters: AnalyticsFilters = {}): Promise<Momentum> {
  const r = await apiFetch(`/projects/${projectId}/analytics/momentum${qs(filters)}`);
  if (!r.ok) throw new Error(`fetchMomentum failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 6: Append the `fetchMomentum` URL test in `api.test.ts`**

In `frontend/src/api.test.ts` aggiungi (mock `globalThis.fetch` via `vi.spyOn`, come i test esistenti):

```ts
import { fetchMomentum } from "./api";

test("fetchMomentum builds URL with filters", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ kpis: [], movers: { rising: [], falling: [] }, needs_generation: true }),
      { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await fetchMomentum(7, { channel: "x" });
  const url = String(spy.mock.calls[0][0]);
  expect(url).toContain("/projects/7/analytics/momentum");
  expect(url).toContain("channel=x");
  spy.mockRestore();
});
```

- [ ] **Step 7: Create `WhatsChanging.tsx` (lazy panel)**

Crea `frontend/src/components/dashboard/WhatsChanging.tsx`. Lazy on-demand (bottone), cache per mount. Riusa `Card`/`CardHeader`/`CardTitle`/`CardContent`. Usa `formatDelta`/`deltaTone`. Mappa tono→classi: `pos`→`text-pos`, `neg`→`text-neg`, `neutral`→`text-muted-foreground`.

```tsx
import { useState } from "react";
import { AnalyticsFilters, Momentum, fetchMomentum } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatDelta, deltaTone } from "@/lib/momentumFormat";

const TONE: Record<string, string> = { pos: "text-pos", neg: "text-neg", neutral: "text-muted-foreground" };

export function WhatsChanging({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [data, setData] = useState<Momentum | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  function load() {
    setLoading(true); setError(false);
    fetchMomentum(projectId, filters)
      .then((d) => setData(d))
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }

  return (
    <Card>
      <CardHeader className="pb-2 flex flex-row items-center justify-between">
        <CardTitle className="text-sm font-medium">Cosa sta cambiando</CardTitle>
        {!data && (
          <button onClick={load} disabled={loading}
            className="text-xs rounded-md border border-border px-2 py-1 hover:bg-muted disabled:opacity-50">
            {loading ? "Carico…" : "Mostra cosa sta cambiando"}
          </button>
        )}
      </CardHeader>
      <CardContent>
        {error && <p className="text-sm text-muted-foreground">Dati non disponibili.</p>}
        {!data && !error && <p className="text-xs text-muted-foreground">Confronto col periodo precedente di pari durata.</p>}
        {data && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {data.kpis.map((k) => (
                <div key={k.key} className="rounded-lg border border-border p-2">
                  <div className="text-xs text-muted-foreground">{k.label}</div>
                  <div className="text-lg font-semibold">
                    {k.kind === "share" ? `${k.current.toLocaleString("it-IT")}%` : k.current.toLocaleString("it-IT")}
                  </div>
                  <div className={`text-xs ${TONE[deltaTone(k.key, k.delta)]}`}>{formatDelta(k.kind, k.delta)}</div>
                </div>
              ))}
            </div>
            {data.needs_generation ? (
              <p className="text-xs text-muted-foreground">Genera la tassonomia (tab Temi) per vedere i temi in crescita/calo.</p>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2">
                <MoverList title="▲ In crescita" tone="text-pos" items={data.movers.rising} />
                <MoverList title="▼ In calo" tone="text-neg" items={data.movers.falling} />
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function MoverList({ title, tone, items }: { title: string; tone: string; items: Momentum["movers"]["rising"] }) {
  return (
    <div className="rounded-lg border border-border p-3">
      <div className={`text-xs font-medium ${tone}`}>{title}</div>
      {items.length === 0 ? (
        <p className="mt-1 text-xs text-muted-foreground">Nessuna variazione rilevante.</p>
      ) : (
        <ul className="mt-1 space-y-1">
          {items.map((t) => (
            <li key={t.id} className="flex items-center justify-between text-xs">
              <span className="truncate">{t.name}</span>
              <span className="ml-2 shrink-0 text-muted-foreground">
                <span className={tone}>{t.delta_volume_pct > 0 ? "+" : ""}{t.delta_volume_pct.toLocaleString("it-IT")}%</span> · {t.volume.toLocaleString("it-IT")}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
```

- [ ] **Step 8: Mount `<WhatsChanging>` in `Dashboard.tsx`**

In `frontend/src/components/dashboard/Dashboard.tsx`: aggiungi l'import `import { WhatsChanging } from "./WhatsChanging";` (accanto agli altri) e monta il pannello **subito dopo il blocco dei KPI** (la griglia di `<Kpi .../>` che finisce prima del blocco Indici, intorno alla riga ~84) e prima del blocco Indici:

```tsx
      <WhatsChanging projectId={projectId} filters={filters} />
```

(L'implementer individua la riga esatta: dopo la chiusura del `</div>` della griglia KPI, prima di `{indices && (`.)

- [ ] **Step 9: Run vitest + build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde (helper + fetchMomentum + esistenti) + build tsc pulito.

- [ ] **Step 10: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts frontend/src/lib/momentumFormat.ts frontend/src/lib/momentumFormat.test.ts frontend/src/components/dashboard/WhatsChanging.tsx frontend/src/components/dashboard/Dashboard.tsx
git commit -m "$(printf 'feat(dashboard): pannello \"Cosa sta cambiando\" (KPI window-over-window + temi movers)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (controller)

**Spec coverage:** §1 momentum_kpis → Task 1 Step 3 ✓; §2 theme_movers → Step 4 ✓; §3 endpoint (eff_start/eff_end + previous_window + no-taxonomy needs_generation + 404) → Step 6 ✓; §4 tipi/fetch → Task 2 Step 5 ✓; §5 pannello WhatsChanging (chip KPI + movers + needs_generation + lazy) + momentumFormat → Step 3/7 ✓; testing (pura+endpoint+Postgres+helper+api) → Task 1 Step 1/7/9 + Task 2 Step 1/6 ✓; edge cases (prev None/0, no-taxonomy, liste vuote) coperti ✓.

**Placeholder scan:** nessun TODO/TBD. I fixture endpoint (`seeded_two_windows`, `client_other_org`) sono rinvii ai fixture reali (l'implementer legge test_interaction_peak/test_sentiment_peak/conftest); il caso "with taxonomy" è opzionale (non forzare fixture fragile) → coperto da smoke live.

**Type consistency:** `MomentumKpi{key,label,kind,current,previous,delta}` coerente pura↔tipo↔pannello; `ThemeMover{id,name,volume,delta_volume_pct,sentiment_score}` = chiavi reali di `_theme_metrics`; `kind` "count"/"share" guida `formatDelta`; `deltaTone` gestisce null/0/negative_pct. Endpoint shape = tipo `Momentum`.
