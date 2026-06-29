# Metrica influencer per impatto reale — Implementation Plan (fase 2 #2)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sostituire la metrica `influencer_score` (≈0) del pannello Influencer con un punteggio di **impatto** composito derivato da base follower (audience) × interazioni (risonanza).

**Architecture:** `top_influencers` (pura + mirror SQL) raggruppa per autore (max follower, somma interazioni, sentiment), poi normalizza follower e interazioni con `normalize_series` (log1p+min-max, smorza outlier) e fonde `0.6·audience + 0.4·risonanza` → impatto 0-100. Normalizzazione/blend/sort fatti in Python su entrambi i lati → parità garantita.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 (backend), React + TS + Vite (frontend), pytest + vitest.

## Global Constraints
- Numeri SEMPRE dal backend, MAI dall'LLM.
- PARITÀ pure==SQL testata (oracolo = pura su `_fetch_rows`, non tautologico) **+ SMOKE su Postgres reale** (`localhost:5432`; SQLite lassista su GROUP BY/booleani → bug Postgres-only già visti due volte).
- Pesi default `w_aud=0.6`, `w_res=0.4` (fissi). `normalize_series` (da `app/metrics/indices.py`) riusato per entrambe le normalizzazioni.
- Rispetta i filtri condivisi (date/canale/exclude_spam/exclude_duplicates) già nei `conds`/`_fetch_rows`; placeholder esclusi (`is_placeholder_handle`).
- Backend `cd backend && .venv/bin/python -m pytest` (parte da 298 verde); frontend `cd frontend && npx vitest run` + `npm run build` (50).
- Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/insights.py` — riscrive la pura `top_influencers` (impatto composito).
- `backend/app/metrics/sql_summary.py` — riscrive `sql_top_influencers` (mirror, normalizzazione in Python).
- `backend/tests/test_summary_enrichment.py` — aggiorna/estende il test di parità top_influencers.
- `frontend/src/api.ts` — `interface InfluencerRow` aggiornata.
- `frontend/src/components/dashboard/TopInfluencers.tsx` — colonne nuove.
- `frontend/src/api.test.ts` — (nessun cambio funzionale necessario; verificare che i test esistenti restino verdi).

---

### Task 1: Backend — `top_influencers` impatto composito (pura + SQL + parità)

**Files:**
- Modify: `backend/app/metrics/insights.py` (`top_influencers`)
- Modify: `backend/app/metrics/sql_summary.py` (`sql_top_influencers`)
- Test: `backend/tests/test_summary_enrichment.py` (aggiorna il test di parità + i campi attesi)

**Interfaces:**
- Consumes: `is_placeholder_handle` (insights.py), `interactions(row)` (`app/metrics/aggregate.py`), `normalize_series` (`app/metrics/indices.py`), `_INTERACTIONS` + sentiment `case` (sql_summary.py).
- Produces: `top_influencers(rows, top_n=10)` e `sql_top_influencers(db, conds, top_n=10)` che ritornano righe `{author_handle, impact, followers, posts, interactions, engagement_rate, pos, neg, neu}` ordinate per `(-impact, -interactions, author_handle)`.

- [ ] **Step 1: Aggiorna il test di parità** — in `backend/tests/test_summary_enrichment.py`, il test su `top_influencers` deve: (a) seed con autori a follower/interazioni diversi (uno con follower senza interazioni, uno con interazioni senza follower, un placeholder "Instagram User" da escludere, uno normale); (b) asserire parità `sql_summary[...]["top_influencers"] == top_influencers(_fetch_rows(...))`; (c) asserire che le righe abbiano le chiavi nuove (`impact`, `followers`, `interactions`, `engagement_rate`) e che "Instagram User" sia assente. Esempio del blocco autori nel seed:
```python
Mention(project_id=p.id, author_handle="big", author_followers=1000000, likes=1, sentiment=1.0, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
Mention(project_id=p.id, author_handle="resonant", author_followers=None, likes=50, comments=10, sentiment=1.0, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
Mention(project_id=p.id, author_handle="quiet", author_followers=500, sentiment=0.0, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
Mention(project_id=p.id, author_handle="Instagram User", author_followers=0, likes=999, sentiment=1.0, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
```
Asserzioni: `got = sql_summary(db,pid,None,None,None,DEFAULT_INDEX_CONFIG); assert got["top_influencers"] == top_influencers(_fetch_rows(db,pid,None,None,None)); assert "Instagram User" not in [r["author_handle"] for r in got["top_influencers"]]; assert all({"impact","followers","interactions","engagement_rate"} <= set(r) for r in got["top_influencers"])`.

- [ ] **Step 2: Run, expect FAIL** — `cd backend && .venv/bin/python -m pytest tests/test_summary_enrichment.py -v` (KeyError impact / dict mismatch).

- [ ] **Step 3: Pura** — sostituisci `top_influencers` in `insights.py` con:
```python
def top_influencers(rows, top_n: int = 10, w_aud: float = 0.6, w_res: float = 0.4):
    by: dict[str, dict] = {}
    for r in rows:
        h = r.get("author_handle") or "(sconosciuto)"
        if is_placeholder_handle(h):
            continue
        a = by.setdefault(h, {"followers": 0.0, "interactions": 0.0, "posts": 0, "pos": 0, "neg": 0, "neu": 0})
        f = r.get("author_followers")
        if f is not None:
            a["followers"] = max(a["followers"], max(0.0, float(f)))
        a["interactions"] += interactions(r)
        a["posts"] += 1
        b = _bucket_sentiment(r.get("sentiment"))
        if b == "positive":
            a["pos"] += 1
        elif b == "negative":
            a["neg"] += 1
        elif b == "neutral":
            a["neu"] += 1
    handles = list(by.keys())
    norm_f = normalize_series([by[h]["followers"] for h in handles])
    norm_i = normalize_series([by[h]["interactions"] for h in handles])
    out = []
    for i, h in enumerate(handles):
        a = by[h]
        impact = round(100.0 * (w_aud * norm_f[i] + w_res * norm_i[i]), 1)
        er = round(a["interactions"] / a["followers"], 4) if a["followers"] > 0 else None
        out.append({"author_handle": h, "impact": impact, "followers": round(a["followers"]),
                    "posts": a["posts"], "interactions": round(a["interactions"]),
                    "engagement_rate": er, "pos": a["pos"], "neg": a["neg"], "neu": a["neu"]})
    out.sort(key=lambda x: (-x["impact"], -x["interactions"], x["author_handle"]))
    return out[:top_n]
```
Import in cima a `insights.py`: `from app.metrics.aggregate import interactions` e `from app.metrics.indices import normalize_series`. **Se questo crea un import circolare** (insights ↔ indices/aggregate), usa un import LOCALE dentro la funzione (`from app.metrics.indices import normalize_series` come prima riga del corpo). Verifica con `.venv/bin/python -c "import app.metrics.insights"`.

- [ ] **Step 4: SQL mirror** — sostituisci `sql_top_influencers` in `sql_summary.py` così che faccia `GROUP BY author_handle` con `func.max(case((Mention.author_followers > 0, Mention.author_followers), else_=0))` (follower clampati), `func.coalesce(func.sum(_INTERACTIONS), 0.0)`, `func.count()`, e i tre `case` sentiment (pos/neg/neu — riusa esattamente quelli di `enriched_top_authors`). Dopo il fetch: filtra in Python le righe con `is_placeholder_handle`, poi calcola `norm_f`/`norm_i` con `normalize_series` e l'impact/engagement_rate/sort con codice IDENTICO carattere-per-carattere a quello della pura (stesso `w_aud/w_res`, stesso `round`, stesso `engagement_rate`, stessa sort key). Importa `normalize_series` e `is_placeholder_handle` in `sql_summary.py` (quest'ultimo già importato dal Task 1 della mini-ondata precedente). La chiave `"top_influencers"` nel payload di `sql_summary` resta invariata.

- [ ] **Step 5: Run, expect PASS** — `cd backend && .venv/bin/python -m pytest tests/test_summary_enrichment.py -v` + full suite (`.venv/bin/python -m pytest`) verde (le altre asserzioni di parità del summary devono restare verdi; se `_oracle_full`/altri test referenziano i vecchi campi `influence`/`mentions` di top_influencers, aggiornali ai nuovi campi).

- [ ] **Step 6: Smoke Postgres** (obbligatorio):
```bash
cd backend && DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/research_insight" .venv/bin/python -c "
from sqlalchemy import create_engine; from sqlalchemy.orm import Session
from app.metrics.sql_summary import sql_summary; from app.metrics.indices import DEFAULT_INDEX_CONFIG
e=create_engine('postgresql+psycopg://postgres:postgres@localhost:5432/research_insight')
with Session(e) as db:
    ti=sql_summary(db,44,None,None,None,DEFAULT_INDEX_CONFIG)['top_influencers']
    print('OK n=',len(ti),'top=',ti[0]['author_handle'],'impact=',ti[0]['impact'],'no IG User:',all(r['author_handle']!='Instagram User' for r in ti),'impact 0-100:',all(0<=r['impact']<=100 for r in ti))
"
```
Atteso: stampa OK, impact in [0,100], `no IG User: True`, nessun ProgrammingError. Riporta l'output esatto.

- [ ] **Step 7: Commit**
```bash
git add backend/app/metrics/insights.py backend/app/metrics/sql_summary.py backend/tests/test_summary_enrichment.py
git commit -m "feat(influencer): impatto composito (audience follower x risonanza interazioni) al posto di influencer_score"
```

---

### Task 2: Frontend — pannello Influencer (Impatto + colonne)

**Files:**
- Modify: `frontend/src/api.ts` (`interface InfluencerRow`)
- Modify: `frontend/src/components/dashboard/TopInfluencers.tsx`
- Test: `frontend/src/api.test.ts` (verifica restino verdi; nessun nuovo test richiesto se i test summary non asseriscono i campi influencer)

**Interfaces:**
- Consumes: payload `top_influencers` con `{author_handle, impact, followers, posts, interactions, engagement_rate, pos, neg, neu}` (Task 1).
- Produces: `InfluencerRow` aggiornata; pannello con colonna Impatto + follower/post/interazioni/engagement-rate/sentiment.

- [ ] **Step 1: api.ts** — sostituisci `interface InfluencerRow` con:
```typescript
export interface InfluencerRow {
  author_handle: string | null;
  impact: number;
  followers: number;
  posts: number;
  interactions: number;
  engagement_rate: number | null;
  pos: number;
  neg: number;
  neu: number;
}
```
(rimuovi i vecchi campi `influence`/`mentions`). Verifica che nessun altro punto di `api.ts`/componenti referenzi i vecchi campi (TopInfluencers li userà).

- [ ] **Step 2: TopInfluencers.tsx** — aggiorna la tabella: colonne **Autore**, **Impatto** (mostra `row.impact.toFixed(1)` con una barra proporzionale larghezza `${row.impact}%` usando `bg-chart` come `ChannelList`), **Follower** (`row.followers.toLocaleString("it-IT")`), **Post** (`row.posts`), **Interazioni** (`row.interactions.toLocaleString("it-IT")`), **Eng.rate** (`row.engagement_rate == null ? "—" : (row.engagement_rate*100).toFixed(1)+"%"`), **P/N/Neu** (come ora). Empty-state "nessun dato" invariato (aggiorna `colSpan`).

- [ ] **Step 3: Run** — `cd frontend && npx vitest run` (verde; era 50) e `npm run build` (pulita, 0 errori TS). Se un test in `api.test.ts` referenzia i vecchi campi influencer, aggiornalo; altrimenti nessun nuovo test.

- [ ] **Step 4: Commit**
```bash
git add frontend/src/
git commit -m "feat(ui): pannello Influencer con Impatto + follower/interazioni/engagement-rate"
```

---

## Self-Review (compilata)
**Spec coverage:** §1 backend top_influencers impatto composito (pura+SQL, normalize_series, drop influencer_score) → Task 1; §2 frontend pannello → Task 2; §3 testing (parità+edge+smoke Postgres) → Task 1 step 1/5/6 + Task 2 step 3. Rimandati (pesi configurabili, #4) NON in alcun task ✓.

**Placeholder scan:** codice completo per la pura (il cuore); il mirror SQL è "GROUP BY + STESSO codice Python della pura" con riferimento al pattern esistente `enriched_top_authors` (l'oracolo di parità + lo smoke Postgres sono la rete). Nessun TODO/TBD.

**Type consistency:** `InfluencerRow` (impact/followers/posts/interactions/engagement_rate) coerente backend(payload)↔frontend; `top_influencers`/`sql_top_influencers` stessa firma/output; `normalize_series` log1p+min-max usato identico su entrambi i lati; sort key `(-impact,-interactions,author_handle)` identica.

**Rischio #1 (parità):** la normalizzazione deve essere identica pure↔SQL — entrambe la fanno in Python sul risultato del GROUP BY con `normalize_series`; il valore di impatto di ciascun autore dipende solo da (suo valore, min, max del set) → indipendente dall'ordine dei gruppi; l'oracolo non-tautologico lo verifica.
**Rischio #2 (import circolare):** `insights.py` importa `normalize_series` da `indices.py`; se circolare, import locale nella funzione (Step 3 lo dice). `sql_indices`/`sql_summary` già importano da insights, quindi `insights → indices` potrebbe essere nuovo: verificare con `python -c "import app.metrics.insights"`.
**Nota:** se `_oracle_full` o altri test asseriscono i vecchi campi `influence`/`mentions` di top_influencers, vanno aggiornati ai nuovi campi (Task 1 step 5).
