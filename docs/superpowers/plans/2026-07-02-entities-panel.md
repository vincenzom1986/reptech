# Entità & citazioni ricorrenti — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Pannello lazy sulla Dashboard con gli hashtag (#…) e le @menzioni ricorrenti, volume + sentiment.

**Architecture:** Backend — pura `entity_breakdown(rows)` in `insights.py` (regex `#\w+`/`@\w+` sul text, normalizzazione lowercase, volume distinct-post, bucket sentiment) + endpoint lazy `GET /analytics/entities` (specchio di `/wordcloud`). Frontend — tipi/fetch + componente `EntityList` (barra sentiment impilata modellata su `ChannelList` + toggle "Mostra altri") + pannello lazy `EntityPanel` montato in Dashboard. Deterministico, no LLM, nessuna migrazione/dip.

**Tech Stack:** FastAPI + SQLAlchemy (backend), React + TS + Vite (frontend), pytest + vitest.

## Global Constraints

- DETERMINISTICO, NO LLM; nessuna migrazione DB; nessuna nuova dipendenza. Endpoint **lazy** (summary always-on invariato).
- Estrazione entità: `_HASHTAG_RE = re.compile(r"#\w+", re.UNICODE)` (nuovo) + `_MENTION_RE = re.compile(r"@\w+")` (GIÀ in insights.py). Normalizzazione **lowercase**. Volume = **n. post distinti** che citano l'entità (set per riga → un post che ripete l'entità conta 1). Sentiment bucket: pos `>0.33`, neg `<-0.33`, neu in mezzo, **NULL escluso**. Filtro `min_volume=2` poi cap `top_n=25`, ordine volume desc.
- `entity_breakdown(rows, top_n=25, min_volume=2) -> {"hashtags":[{entity,volume,sentiment:{pos,neu,neg}}], "mentions":[…]}`. `Counter`/`defaultdict`/`re` già importati in insights.py.
- Endpoint `GET /projects/{id}/analytics/entities?<filtri>`: `_require_project` (404 cross-org) + `_fetch_rows` + `return entity_breakdown(rows)` (specchio esatto di `analytics_wordcloud`).
- Frontend: `EntityList` riproduce il pattern barra-sentiment di `ChannelList` (total=pos+neu+neg||1, segmenti pct, larghezza barra ∝ volume/max) + toggle expand di `RankedBarList`; `EntityPanel` lazy come `WhatsChanging` (bottone, cache mount, error→messaggio). NIENTE component-test (no jsdom) → vitest (api) + build.
- **SMOKE POSTGRES** (fetch datetime via `_fetch_rows`; estrazione pura su righe, nessun GROUP BY nuovo): driver `postgresql+psycopg://` v3, throwaway :5544.
- Trailer commit EXACT: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure

- `backend/app/metrics/insights.py` — **modify**: `_HASHTAG_RE` + `entity_breakdown`.
- `backend/app/api/analytics.py` — **modify**: import + endpoint `entities`.
- `backend/tests/test_entities.py` — **create**: pure + endpoint.
- `frontend/src/api.ts` — **modify**: tipi `EntitySentiment/EntityItem/Entities` + `fetchEntities`.
- `frontend/src/components/dashboard/EntityList.tsx` — **create**.
- `frontend/src/components/dashboard/EntityPanel.tsx` — **create**.
- `frontend/src/components/dashboard/Dashboard.tsx` — **modify**: monta `<EntityPanel>`.
- `frontend/src/api.test.ts` — **modify**: test `fetchEntities`.

---

### Task 1: Backend — `entity_breakdown` + endpoint

**Files:**
- Modify: `backend/app/metrics/insights.py`
- Modify: `backend/app/api/analytics.py`
- Test: `backend/tests/test_entities.py` (create)

**Interfaces:**
- Consumes: `_MENTION_RE`, `Counter`, `defaultdict`, `re` (già in insights.py); `_fetch_rows`/`_require_project` (analytics.py).
- Produces: `entity_breakdown(rows, top_n=25, min_volume=2) -> dict`; endpoint `GET /projects/{id}/analytics/entities` → `{"hashtags":[…], "mentions":[…]}`.

- [ ] **Step 1: Write the failing pure tests**

Crea `backend/tests/test_entities.py`:

```python
from app.metrics.insights import entity_breakdown


def _row(text, sent=None):
    return {"text": text, "sentiment": sent}


def test_entity_breakdown_extracts_normalizes_counts():
    rows = [
        _row("Buona #Colazione con @BarMario", 0.9),
        _row("altra #colazione @barmario", 0.5),          # lowercase dup → stessa entità
        _row("#colazione ma cara", -0.9),
        _row("solo testo senza entità", 0.1),
    ]
    r = entity_breakdown(rows, top_n=25, min_volume=1)
    hh = {h["entity"]: h for h in r["hashtags"]}
    mm = {m["entity"]: m for m in r["mentions"]}
    assert hh["#colazione"]["volume"] == 3                 # 3 post distinti
    assert hh["#colazione"]["sentiment"] == {"pos": 2, "neu": 0, "neg": 1}
    assert mm["@barmario"]["volume"] == 2                  # @BarMario==@barmario
    assert "#colazione" not in mm and "@barmario" not in hh  # separati


def test_entity_breakdown_distinct_post_and_min_volume():
    rows = [_row("#x #x #x tanti", 0.0), _row("#y una volta", 0.0)]  # #x ripetuto in 1 post → volume 1
    r = entity_breakdown(rows, top_n=25, min_volume=2)
    ents = {h["entity"] for h in r["hashtags"]}
    assert ents == set()                                   # #x volume 1, #y volume 1 → sotto min_volume 2
    r2 = entity_breakdown(rows, top_n=25, min_volume=1)
    assert {h["entity"]: h["volume"] for h in r2["hashtags"]} == {"#x": 1, "#y": 1}


def test_entity_breakdown_null_sentiment_excluded_from_buckets():
    rows = [_row("#z", None), _row("#z", 0.9)]
    r = entity_breakdown(rows, min_volume=1)
    z = {h["entity"]: h for h in r["hashtags"]}["#z"]
    assert z["volume"] == 2 and z["sentiment"] == {"pos": 1, "neu": 0, "neg": 0}   # NULL non nei bucket
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd backend && .venv/bin/python -m pytest tests/test_entities.py -q`
Expected: FAIL con `ImportError` (`entity_breakdown` non definito).

- [ ] **Step 3: Implement `_HASHTAG_RE` + `entity_breakdown` in `insights.py`**

Aggiungi il regex accanto agli altri (`_MENTION_RE = re.compile(r"@\w+")` è già lì):
```python
_HASHTAG_RE = re.compile(r"#\w+", re.UNICODE)
```
E la funzione (vicino a `word_cloud`):
```python
def entity_breakdown(rows: list[dict], top_n: int = 25, min_volume: int = 2) -> dict:
    """Hashtag e @menzioni ricorrenti dal testo, con volume (post distinti) e sentiment.
    Normalizzazione lowercase; NULL sentiment escluso dai bucket."""
    def collect(pattern):
        vol: Counter = Counter()
        sent: dict[str, dict] = defaultdict(lambda: {"pos": 0, "neu": 0, "neg": 0})
        for r in rows:
            text = r.get("text") or ""
            found = {m.lower() for m in pattern.findall(text)}
            if not found:
                continue
            s = r.get("sentiment")
            bucket = None
            if s is not None:
                bucket = "pos" if s > 0.33 else "neg" if s < -0.33 else "neu"
            for e in found:
                vol[e] += 1
                if bucket:
                    sent[e][bucket] += 1
        ranked = [(e, v) for e, v in vol.most_common() if v >= min_volume][:top_n]
        return [{"entity": e, "volume": v, "sentiment": sent[e]} for e, v in ranked]
    return {"hashtags": collect(_HASHTAG_RE), "mentions": collect(_MENTION_RE)}
```

- [ ] **Step 4: Run the pure tests to verify they pass**

Run: `cd backend && .venv/bin/python -m pytest tests/test_entities.py -q`
Expected: PASS (i 3 test pura).

- [ ] **Step 5: Add the endpoint in `analytics.py`**

Estendi l'import di `insights` per includere `entity_breakdown` (accanto a `word_cloud`, riga ~10). Aggiungi l'endpoint accanto a `analytics_wordcloud`:
```python
@router.get("/projects/{project_id}/analytics/entities")
def analytics_entities(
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
    return entity_breakdown(rows)
```

- [ ] **Step 6: Write the endpoint tests**

Aggiungi a `backend/tests/test_entities.py` i test endpoint. Usa il fixture `client` + il pattern di seed di `tests/test_interaction_peak.py`/`tests/test_sentiment_peak.py` (leggi per i nomi reali: progetto/org, come creare Mention con `text`/`sentiment`; cross-org). Struttura:

```python
def test_entities_endpoint(client, seeded_project_entities):
    # seed: post con "#Promo @brand" e sentiment vari
    pid = seeded_project_entities
    r = client.get(f"/projects/{pid}/analytics/entities", params={"exclude_spam": "false"})
    assert r.status_code == 200
    body = r.json()
    assert "hashtags" in body and "mentions" in body
    assert any(h["entity"] == "#promo" for h in body["hashtags"])


def test_entities_cross_org_404(client_other_org, seeded_project_entities):
    pid = seeded_project_entities
    r = client_other_org.get(f"/projects/{pid}/analytics/entities")
    assert r.status_code == 404
```

(Adatta `seeded_project_entities`/`client_other_org` ai fixture reali; se serve, crea un fixture che seeda ≥2 post con lo stesso hashtag `#Promo` così supera `min_volume=2`. Se il seed di un hashtag ripetuto è oneroso, chiama l'endpoint con `min_volume` di default e seeda 2 post con `#Promo` — il default richiede volume≥2.)

- [ ] **Step 7: Run backend suite (SQLite)**

Run: `cd backend && .venv/bin/python -m pytest -q`
Expected: PASS (nuovi test + resto suite).

- [ ] **Step 8: MANDATORY Postgres smoke**

```bash
docker rm -f ri-citest-db 2>/dev/null; docker run -d --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_DB=citest -p 5544:5432 postgres:16
for i in $(seq 1 20); do docker exec ri-citest-db pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done
cd backend && TEST_DATABASE_URL="postgresql+psycopg://postgres:pg@localhost:5544/citest" .venv/bin/python -m pytest tests/test_entities.py -q
docker rm -f ri-citest-db
```
Expected: PASS su Postgres (fetch datetime). (NB: usare `pg_isready` per la readiness, non un `sleep` fisso.)

- [ ] **Step 9: Commit**

```bash
git add backend/app/metrics/insights.py backend/app/api/analytics.py backend/tests/test_entities.py
git commit -m "$(printf 'feat(analytics): endpoint entities (hashtag+menzioni ricorrenti, volume+sentiment)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: Frontend — tipi/fetch + `EntityList` + `EntityPanel`

**Files:**
- Modify: `frontend/src/api.ts`
- Create: `frontend/src/components/dashboard/EntityList.tsx`
- Create: `frontend/src/components/dashboard/EntityPanel.tsx`
- Modify: `frontend/src/components/dashboard/Dashboard.tsx`
- Test: `frontend/src/api.test.ts`

**Interfaces:**
- Consumes: endpoint `GET /analytics/entities` → `{hashtags: EntityItem[], mentions: EntityItem[]}`.
- Produces: `fetchEntities`, `<EntityList>`, `<EntityPanel>`.

- [ ] **Step 1: Write the failing api test**

In `frontend/src/api.test.ts` append (mock `globalThis.fetch` via `vi.spyOn` come i test esistenti). Importa `fetchEntities` da `./api`:

```ts
import { fetchEntities } from "./api";

test("fetchEntities builds URL with filters", async () => {
  const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify({ hashtags: [], mentions: [] }),
      { status: 200, headers: { "Content-Type": "application/json" } }),
  );
  await fetchEntities(7, { channel: "x" });
  const url = String(spy.mock.calls[0][0]);
  expect(url).toContain("/projects/7/analytics/entities");
  expect(url).toContain("channel=x");
  spy.mockRestore();
});
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: FAIL (`fetchEntities` non esportata).

- [ ] **Step 3: Add types + fetch in `api.ts`**

Aggiungi (accanto agli altri tipi/fetch analytics):
```ts
export interface EntitySentiment { pos: number; neu: number; neg: number }
export interface EntityItem { entity: string; volume: number; sentiment: EntitySentiment }
export interface Entities { hashtags: EntityItem[]; mentions: EntityItem[] }

export async function fetchEntities(projectId: number, filters: AnalyticsFilters = {}): Promise<Entities> {
  const r = await apiFetch(`/projects/${projectId}/analytics/entities${qs(filters)}`);
  if (!r.ok) throw new Error(`fetchEntities failed: ${r.status}`);
  return r.json();
}
```

- [ ] **Step 4: Run api test to verify it passes**

Run: `cd frontend && npx vitest run src/api.test.ts`
Expected: PASS.

- [ ] **Step 5: Create `EntityList.tsx`** (barra sentiment impilata + expand)

Crea `frontend/src/components/dashboard/EntityList.tsx` (pattern barra da `ChannelList`, toggle da `RankedBarList`):
```tsx
import { useState } from "react";
import { EntityItem } from "@/api";

export function EntityList({ title, items }: { title: string; items: EntityItem[] }) {
  const [expanded, setExpanded] = useState(false);
  const max = Math.max(1, ...items.map((i) => i.volume));
  const shown = expanded ? items : items.slice(0, 8);
  const rest = items.length - 8;
  return (
    <div className="rounded-lg border border-border p-3">
      <div className="mb-2 text-xs font-medium text-muted-foreground">{title}</div>
      <ul className="space-y-1.5 text-sm">
        {items.length === 0 && <li className="text-muted-foreground">nessuna entità</li>}
        {shown.map((it, i) => {
          const t = it.sentiment.pos + it.sentiment.neu + it.sentiment.neg || 1;
          const pct = (n: number) => `${(n / t) * 100}%`;
          return (
            <li key={i} className="flex items-center gap-2">
              <span className="w-28 shrink-0 truncate">{it.entity}</span>
              <span className="flex h-2 overflow-hidden rounded-full bg-muted" style={{ width: `${(it.volume / max) * 100}%`, minWidth: 8 }}>
                <span className="bg-pos" style={{ width: pct(it.sentiment.pos) }} />
                <span className="bg-neu" style={{ width: pct(it.sentiment.neu) }} />
                <span className="bg-neg" style={{ width: pct(it.sentiment.neg) }} />
              </span>
              <span className="ml-auto shrink-0 text-xs text-muted-foreground">{it.volume.toLocaleString("it-IT")}</span>
            </li>
          );
        })}
      </ul>
      {rest > 0 && (
        <button onClick={() => setExpanded(!expanded)} className="mt-2 text-xs font-medium text-primary hover:underline">
          {expanded ? "Mostra meno ▴" : `Mostra altri (${rest}) ▾`}
        </button>
      )}
    </div>
  );
}
```

- [ ] **Step 6: Create `EntityPanel.tsx`** (lazy, come `WhatsChanging`)

Crea `frontend/src/components/dashboard/EntityPanel.tsx`:
```tsx
import { useState } from "react";
import { AnalyticsFilters, Entities, fetchEntities } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EntityList } from "./EntityList";

export function EntityPanel({ projectId, filters }: { projectId: number; filters: AnalyticsFilters }) {
  const [data, setData] = useState<Entities | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  function load() {
    setLoading(true); setError(false);
    fetchEntities(projectId, filters)
      .then((d) => setData(d))
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }
  return (
    <Card>
      <CardHeader className="pb-2 flex flex-row items-center justify-between">
        <CardTitle className="text-sm font-medium">Entità ricorrenti</CardTitle>
        {!data && (
          <button onClick={load} disabled={loading}
            className="text-xs rounded-md border border-border px-2 py-1 hover:bg-muted disabled:opacity-50">
            {loading ? "Carico…" : "Mostra entità ricorrenti"}
          </button>
        )}
      </CardHeader>
      <CardContent>
        {error && <p className="text-sm text-muted-foreground">Dati non disponibili.</p>}
        {!data && !error && <p className="text-xs text-muted-foreground">Hashtag e @menzioni citati nei post (case-insensitive), con volume e sentiment.</p>}
        {data && (
          <div className="grid gap-3 sm:grid-cols-2">
            <EntityList title="▤ Hashtag" items={data.hashtags} />
            <EntityList title="@ Menzioni" items={data.mentions} />
          </div>
        )}
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 7: Mount `<EntityPanel>` in `Dashboard.tsx`**

Aggiungi l'import `import { EntityPanel } from "./EntityPanel";` e monta il pannello **vicino al WordCloud** (es. subito prima o dopo `<WordCloud .../>`):
```tsx
      <EntityPanel projectId={projectId} filters={filters} />
```
(L'implementer individua la riga esatta del WordCloud e mette EntityPanel adiacente.)

- [ ] **Step 8: Run vitest + build**

Run: `cd frontend && npx vitest run && npm run build`
Expected: vitest verde (incl. `fetchEntities`) + build tsc pulito.

- [ ] **Step 9: Commit**

```bash
git add frontend/src/api.ts frontend/src/api.test.ts frontend/src/components/dashboard/EntityList.tsx frontend/src/components/dashboard/EntityPanel.tsx frontend/src/components/dashboard/Dashboard.tsx
git commit -m "$(printf 'feat(dashboard): pannello entita ricorrenti (hashtag+menzioni, barra sentiment, lazy)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (controller)

**Spec coverage:** §1 entity_breakdown (regex #/@ lowercase, volume distinct-post, bucket sentiment, min_volume/top_n) → Task 1 Step 3 ✓; §2 endpoint lazy → Step 5 ✓; §3 tipi/fetch → Task 2 Step 3 ✓; §4 EntityList barra sentiment + expand → Step 5 ✓; §5 EntityPanel lazy + due sezioni + mount → Step 6-7 ✓; testing (pura+endpoint+Postgres+api) → Task 1 Step 1/6/8 + Task 2 Step 1 ✓; edge cases (NULL sentiment, distinct-post, min_volume, lowercase) coperti ✓.

**Placeholder scan:** nessun TODO/TBD. I fixture endpoint (`seeded_project_entities`, `client_other_org`) sono rinvii ai fixture reali (l'implementer legge test_interaction_peak/test_sentiment_peak). Test non tautologici (#colazione vol 3 sent {2,0,1}, @barmario vol 2, separazione hashtags/mentions).

**Type consistency:** `EntityItem{entity,volume,sentiment{pos,neu,neg}}` coerente pura↔tipo↔EntityList; `Entities{hashtags,mentions}` = ritorno endpoint (diretto, non wrappato come /wordcloud→{terms}); `fetchEntities` ritorna `r.json()` diretto. Barra sentiment identica a ChannelList (total||1, pct segmenti).
