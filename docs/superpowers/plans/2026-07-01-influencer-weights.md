# Pesi influencer configurabili da UI — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rendere configurabili da UI i pesi dell'Impatto influencer (oggi fissi 60/40 follower/interazioni), via un campo `influencer_weights` nella config indici + uno slider.

**Architecture:** `top_influencers`/`sql_top_influencers` accettano già `w_aud`/`w_res`; basta aggiungere `influencer_weights={followers,interactions}` alla config (default 60/40), validarla, farla leggere da `sql_summary`, ed esporre uno slider. Nessuna migrazione (config è JSON).

**Tech Stack:** FastAPI, SQLAlchemy, React+TS, pytest, vitest.

## Global Constraints
- **Retro-compat**: `influencer_weights` assente → default `followers=0.6, interactions=0.4` (config esistenti invariate).
- Config shape = dict `{"followers": <num>, "interactions": <num>}`, validato somma 1.0 (±0.01), come `visibility_weights`.
- Solo il pannello Influencer cambia; indici, `enriched_top_authors`/PPTX e altri consumer INVARIATI. Parità pura==SQL (stesso blend Python, già parametrizzato).
- Nessuna migrazione; nessuna nuova dipendenza.
- Frontend: UI = **uno slider** (peso follower 0-100%; interazioni = complemento); il frontend invia sempre il dict che somma 1. NIENTE component-test (no jsdom) → `vitest`+`build`.
- Verifica: backend `cd backend && .venv/bin/python -m pytest`; frontend `cd frontend && npx vitest run && npm run build`.
- Smoke Postgres consigliato (tocca `sql_summary`) ma il GROUP BY di `sql_top_influencers` è INVARIATO (cambiano solo i coefficienti Python) → non obbligatorio.
- Trailer commit ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/indices.py` — default config (Task 1).
- `backend/app/api/analytics.py` — `_validate_config` (Task 1).
- `backend/app/metrics/sql_summary.py` — threading in `sql_summary` (Task 1).
- `backend/tests/{test_index_config_api.py (append), test_influencer_weights.py (new)}` (Task 1).
- `frontend/src/api.ts` + `frontend/src/components/dashboard/IndexSettings.tsx` (Task 2).

---

### Task 1: backend — config default + validazione + threading + test

**Files:**
- Modify: `backend/app/metrics/indices.py`
- Modify: `backend/app/api/analytics.py` (`_validate_config`)
- Modify: `backend/app/metrics/sql_summary.py` (`sql_summary`)
- Test: `backend/tests/test_index_config_api.py` (append), `backend/tests/test_influencer_weights.py` (create)

**Interfaces:**
- Produces: config key `influencer_weights: {"followers": float, "interactions": float}` (default 0.6/0.4); `sql_summary` passa i pesi a `sql_top_influencers(..., w_aud, w_res)`.
- Consumes: `top_influencers(rows, top_n, w_aud, w_res)` e `sql_top_influencers(db, conds, top_n, w_aud, w_res)` (già esistenti, invariati).

- [ ] **Step 1: test** — crea `backend/tests/test_influencer_weights.py`:
```python
from datetime import datetime, timezone

from sqlalchemy.orm import sessionmaker

from app.api.analytics import _fetch_rows
from app.metrics.insights import top_influencers
from app.metrics.sql_summary import sql_top_influencers, sql_summary, _summary_where
from app.models import Project, Mention


def _seed(db_engine, org_id):
    # A: molti follower / poche interazioni; B: pochi follower / molte interazioni
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="IW", org_id=org_id); s.add(p); s.flush()
        s.add(Mention(project_id=p.id, author_handle="bigfollow", author_followers=1_000_000,
                      likes=0, comments=0, shares=0, text="a", channel="tw",
                      published_at=datetime(2026, 1, 7, tzinfo=timezone.utc)))
        s.add(Mention(project_id=p.id, author_handle="engaged", author_followers=100,
                      likes=5000, comments=0, shares=0, text="b", channel="tw",
                      published_at=datetime(2026, 1, 7, tzinfo=timezone.utc)))
        s.commit()
        return p.id


def test_weights_change_sql_ranking(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        conds = _summary_where(pid, None, None, None)
        by_follow = sql_top_influencers(db, conds, w_aud=1.0, w_res=0.0)
        by_inter = sql_top_influencers(db, conds, w_aud=0.0, w_res=1.0)
    assert by_follow[0]["author_handle"] == "bigfollow"
    assert by_inter[0]["author_handle"] == "engaged"


def test_pure_sql_parity_custom_weights(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        rows = _fetch_rows(db, pid, None, None, None)
        conds = _summary_where(pid, None, None, None)
        assert top_influencers(rows, w_aud=0.3, w_res=0.7) == sql_top_influencers(db, conds, w_aud=0.3, w_res=0.7)


def test_sql_summary_threads_config_weights(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)
    cfg_f = {"peak_sensitivity": 2.0, "influencer_weights": {"followers": 1.0, "interactions": 0.0}}
    cfg_i = {"peak_sensitivity": 2.0, "influencer_weights": {"followers": 0.0, "interactions": 1.0}}
    with sessionmaker(bind=db_engine)() as db:
        top_f = sql_summary(db, pid, None, None, None, cfg_f)["top_influencers"]
        top_i = sql_summary(db, pid, None, None, None, cfg_i)["top_influencers"]
    assert top_f[0]["author_handle"] == "bigfollow"
    assert top_i[0]["author_handle"] == "engaged"


def test_sql_summary_defaults_without_field(db_engine, db_org_id):
    # config senza influencer_weights → default 60/40 (retro-compat)
    pid = _seed(db_engine, db_org_id)
    with sessionmaker(bind=db_engine)() as db:
        got = sql_summary(db, pid, None, None, None, {"peak_sensitivity": 2.0})["top_influencers"]
        conds = _summary_where(pid, None, None, None)
        expected = sql_top_influencers(db, conds, top_n=25, w_aud=0.6, w_res=0.4)
    assert got == expected
```
E APPENDI a `backend/tests/test_index_config_api.py`:
```python
def test_index_config_accepts_influencer_weights(client):
    project = client.post("/projects", json={"name": "P"}).json()
    cfg = {"visibility_weights": {"reach": 0.4, "volume": 0.25, "audience": 0.2, "amplification": 0.15},
           "use_engagement_fallback": True, "authority_weighting": True,
           "influencer_weights": {"followers": 0.7, "interactions": 0.3}}
    r = client.put(f"/projects/{project['id']}/index-config", json={"config": cfg})
    assert r.status_code == 200
    assert r.json()["config"]["influencer_weights"]["followers"] == 0.7


def test_index_config_rejects_bad_influencer_weights(client):
    project = client.post("/projects", json={"name": "P"}).json()
    cfg = {"visibility_weights": {"reach": 0.4, "volume": 0.25, "audience": 0.2, "amplification": 0.15},
           "use_engagement_fallback": True, "authority_weighting": True,
           "influencer_weights": {"followers": 0.7, "interactions": 0.7}}  # somma 1.4
    r = client.put(f"/projects/{project['id']}/index-config", json={"config": cfg})
    assert r.status_code == 422
```

- [ ] **Step 2: esegui → falliscono**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_influencer_weights.py tests/test_index_config_api.py -q`
Expected: FAIL — `test_weights_change_sql_ranking` passa già (funzione parametrizzata), ma `test_sql_summary_threads_config_weights` FALLISCE (oggi `sql_summary` non passa i pesi → sempre 60/40), e `test_index_config_rejects_bad_influencer_weights` FALLISCE (oggi nessuna validazione → 200 invece di 422).

- [ ] **Step 3: default config** — in `backend/app/metrics/indices.py`, nel dict `DEFAULT_INDEX_CONFIG`, aggiungi la riga (dopo `"weak_signal": {...},`):
```python
    "influencer_weights": {"followers": 0.6, "interactions": 0.4},
```

- [ ] **Step 4: validazione** — in `backend/app/api/analytics.py::_validate_config`, prima della fine della funzione (dopo il blocco `weak_signal`), aggiungi:
```python
    iw = config.get("influencer_weights")
    if iw is not None:
        if not isinstance(iw, dict):
            raise HTTPException(status_code=422, detail="influencer_weights deve essere un oggetto")
        for k in ("followers", "interactions"):
            v = iw.get(k)
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                raise HTTPException(status_code=422, detail=f"influencer_weights.{k} deve essere numerico")
        tot = float(iw["followers"]) + float(iw["interactions"])
        if abs(tot - 1.0) > 0.01:
            raise HTTPException(status_code=422, detail=f"i pesi influencer devono sommare a 1.0 (ora {tot:.2f})")
```

- [ ] **Step 5: threading in `sql_summary`** — in `backend/app/metrics/sql_summary.py::sql_summary`, dopo `taxonomy, name_by_id = _load_taxonomy(db, project_id)` (riga ~465) aggiungi:
```python
    iw = config.get("influencer_weights") or {}
    w_aud_i = float(iw.get("followers", 0.6))
    w_res_i = float(iw.get("interactions", 0.4))
```
e cambia la riga `top_influencers` nel dict `out`:
```python
        "top_influencers": sql_top_influencers(db, conds, top_n=25),
```
in:
```python
        "top_influencers": sql_top_influencers(db, conds, top_n=25, w_aud=w_aud_i, w_res=w_res_i),
```

- [ ] **Step 6: esegui i test → passano**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest tests/test_influencer_weights.py tests/test_index_config_api.py -q`
Expected: PASS (4 nuovi + i test index-config esistenti).

- [ ] **Step 7: suite backend intera → verde**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/backend && .venv/bin/python -m pytest -q`
Expected: PASS. In particolare `test_sql_summary.py::test_sql_summary_full_parity` resta verde (usa `cfg={"peak_sensitivity":2.0}` senza `influencer_weights` → default 60/40 su entrambi i lati).

- [ ] **Step 8: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add backend/app/metrics/indices.py backend/app/api/analytics.py backend/app/metrics/sql_summary.py backend/tests/test_influencer_weights.py backend/tests/test_index_config_api.py
git commit -m "$(printf 'feat(influencer): pesi impatto configurabili (influencer_weights in index-config)\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

### Task 2: frontend — tipo + slider in IndexSettings

**Files:**
- Modify: `frontend/src/api.ts` (`IndexConfigData`)
- Modify: `frontend/src/components/dashboard/IndexSettings.tsx`

**Interfaces:**
- Consumes: config key `influencer_weights` (Task 1); endpoint `GET/PUT /index-config` (invariato).

- [ ] **Step 1: tipo** — in `frontend/src/api.ts`, nell'interfaccia `IndexConfigData`, dopo `peak_sensitivity?: number;` aggiungi:
```ts
  influencer_weights?: { followers: number; interactions: number };
```

- [ ] **Step 2: slider** — in `frontend/src/components/dashboard/IndexSettings.tsx`, subito DOPO il paragrafo che spiega i pesi di visibilità (il `<p>` che finisce con "…Più alto il peso, più quel fattore pesa.</p>"), inserisci il blocco:
```tsx
        <div className="space-y-1">
          <label className="flex items-center justify-between gap-2 text-sm">
            <span className="text-muted-foreground">Impatto influencer</span>
            <span className="text-xs text-muted-foreground">
              Follower {Math.round((config.influencer_weights?.followers ?? 0.6) * 100)}% · Interazioni {Math.round((config.influencer_weights?.interactions ?? 0.4) * 100)}%
            </span>
          </label>
          <input type="range" min={0} max={100} step={5} className="w-full"
            value={Math.round((config.influencer_weights?.followers ?? 0.6) * 100)}
            onChange={(e) => {
              const f = Number(e.target.value) / 100;
              setConfig((c) => c && ({ ...c, influencer_weights: { followers: f, interactions: Math.round((1 - f) * 100) / 100 } }));
            }} />
          <p className="text-xs text-muted-foreground">Sposta verso destra per dare più peso ai <b>follower</b> (reach potenziale), verso sinistra per premiare le <b>interazioni</b> (coinvolgimento reale).</p>
        </div>
```

- [ ] **Step 3: vitest + build**

Run: `cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight/frontend && npx vitest run && npm run build`
Expected: test esistenti verdi + build OK (tsc: nuovo campo opzionale `influencer_weights`, slider tipato). (Nessun component-test: no jsdom.)

- [ ] **Step 4: Commit**
```bash
cd /Users/vincenzoalbertomarrari/AppAI/Research.Insight
git add frontend/src/api.ts frontend/src/components/dashboard/IndexSettings.tsx
git commit -m "$(printf 'feat(influencer): slider pesi impatto in Impostazioni indici\n\nCo-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>')"
```

---

## Self-Review (compilata)
**Spec coverage:** default config → Task 1 Step 3; validazione → Step 4; threading `sql_summary` → Step 5; tipo frontend → Task 2 Step 1; slider → Step 2. Retro-compat (default 60/40) coperta da `test_sql_summary_defaults_without_field` e dal `?? 0.6/0.4` dell'UI. Parità con pesi custom → `test_pure_sql_parity_custom_weights`. Fuori scope (PPTX/altri coefficienti) non toccati.

**Placeholder scan:** ogni step ha codice completo e comandi con output atteso. Nessun TBD.

**Type consistency:** `influencer_weights={followers,interactions}` coerente tra default (indices.py), validazione (analytics.py), threading (sql_summary.py `iw.get("followers"/"interactions")`), tipo frontend e slider. `w_aud`=followers, `w_res`=interactions (mappatura coerente con `top_influencers`/`sql_top_influencers` esistenti: `w_aud·norm(followers)+w_res·norm(interactions)`).

**Rischi:** (a) parità: `test_sql_summary_full_parity` esistente resta verde (config senza influencer_weights → default su entrambi); il nuovo `_oracle`-style è coperto da confronto pura==SQL diretto con pesi custom. (b) threading test non tautologico: seed con follower-rank ≠ interaction-rank → pesi 1/0 vs 0/1 invertono il primo. (c) UI: lo slider invia sempre `{followers:f, interactions:round((1-f)*100)/100}` con f multiplo di 0.05 → somma esattamente 1.0 → validazione passa; `?? 0.6/0.4` gestisce config legacy senza il campo. (d) `sql_top_influencers` GROUP BY invariato (cambiano solo i coefficienti Python) → Postgres-safe. (e) nessuna migrazione (config JSON).
