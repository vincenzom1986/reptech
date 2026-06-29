# Impatto pesato sull'engagement (reputazionale) — Implementation Plan (fase 2 #4)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Aggiungere un fattore engagement al peso per-post dell'indice reputazionale (flag `engagement_weighting`, default ON) così i post a 0 interazioni contribuiscono ~0 all'impatto.

**Architecture:** Helper puro `engagement_factor` simmetrico ad `authority`; il peso reputazionale per-post diventa `base(reach) × authority × engagement_factor`. Mirror SQL identico in `sql_indices.reputational`. Default ON via `DEFAULT_INDEX_CONFIG`; toggle frontend.

**Tech Stack:** FastAPI + SQLAlchemy 2.0 (backend), React + TS + Vite (frontend), pytest + vitest.

## Global Constraints
- Numeri SEMPRE dal backend, MAI dall'LLM. PARITÀ pure==SQL testata (oracolo pura su righe filtrate, non tautologico) **+ SMOKE su Postgres reale** (`localhost:5432`; SQLite lassista su GROUP BY/ln(0)/booleani — 3 bug Postgres-only già visti).
- `engagement_factor` = `log1p(max(0,interactions)) / max_log_interactions` ∈ [0,1]; `1.0` (neutro) se flag OFF o `max_log_interactions <= 0`. `interactions` = `interactions(row)` (ibrido) pura / `_INTERACTIONS` SQL. Argomento `ln` SEMPRE ≥ 1 (`1 + max(0,·)`); divisione solo se `max_log > 0` → Postgres-safe.
- `weight = base × authority × engagement_factor`. Solo indice REPUTAZIONALE.
- `DEFAULT_INDEX_CONFIG["engagement_weighting"] = True`. **Default ON cambia i VALORI reputazionali**: i test di parità (pura vs SQL, stesso config) restano verdi; eventuali test che asseriscono valori reputazionali FISSI vanno aggiornati (o passare `engagement_weighting=False`).
- Backend `cd backend && .venv/bin/python -m pytest` (parte da 299 verde); frontend `cd frontend && npx vitest run` + `npm run build` (50).
- Trailer ESATTO: `Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>`.

## File Structure
- `backend/app/metrics/indices.py` — `engagement_factor` + integrazione in `reputational_impact_index`; `DEFAULT_INDEX_CONFIG`.
- `backend/app/metrics/sql_indices.py` — fattore engagement nel `reputational`.
- `backend/app/api/analytics.py` — `_validate_config` accetta `engagement_weighting` bool.
- `backend/tests/test_sql_indices.py` / `test_indices.py` — parità ON/OFF + edge.
- `frontend/src/api.ts` (`IndexConfigData`), `frontend/src/components/dashboard/IndexSettings.tsx` (toggle).

---

### Task 1: Backend — fattore engagement nel reputazionale (pura + SQL + config + parità)

**Files:**
- Modify: `backend/app/metrics/indices.py` (`DEFAULT_INDEX_CONFIG`, `engagement_factor`, `reputational_impact_index`)
- Modify: `backend/app/metrics/sql_indices.py` (`reputational`)
- Modify: `backend/app/api/analytics.py` (`_validate_config`)
- Test: `backend/tests/test_sql_indices.py` (parità ON/OFF + edge)

**Interfaces:**
- Consumes: `interactions(row)` (`app/metrics/aggregate.py`), `_INTERACTIONS` (`sql_summary.py`), `log1p`/`func.ln`.
- Produces: `engagement_factor(inter, max_log_inter, enabled) -> float`; `reputational_impact_index`/`reputational` con peso `base*authority*engagement_factor`; `DEFAULT_INDEX_CONFIG["engagement_weighting"]=True`.

- [ ] **Step 1: Test parità ON/OFF + edge** — in `backend/tests/test_sql_indices.py` aggiungi:
```python
def test_reputational_engagement_parity_on_off(db_engine, db_org_id):
    pid = _seed(db_engine, db_org_id)  # riusa il seed esistente (autori/reach/sentiment vari)
    db = _session(db_engine)
    from app.metrics.sql_indices import reputational
    conds = _summary_where(pid, None, None, None)
    for flag in (True, False):
        cfg = {"use_engagement_fallback": True, "authority_weighting": True, "engagement_weighting": flag}
        assert reputational(db, conds, cfg) == _rep_oracle(db, pid, None, None, None, cfg)
    db.close()

def test_reputational_engagement_no_interactions_falls_back_neutral(db_engine, db_org_id):
    # se nessuna mention ha interazioni, engagement_weighting ON == OFF (fattore neutro 1.0)
    from sqlalchemy.orm import sessionmaker
    from app.models import Mention, Project
    S = sessionmaker(bind=db_engine)
    with S() as s:
        p = Project(name="NOINT", org_id=db_org_id); s.add(p); s.flush()
        s.add_all([
            Mention(project_id=p.id, sentiment=1.0, reach=100, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
            Mention(project_id=p.id, sentiment=-1.0, reach=50, published_at=datetime(2026,5,1,tzinfo=timezone.utc)),
        ]); s.commit(); pid=p.id
    from app.metrics.sql_indices import reputational
    db = _session(db_engine); conds = _summary_where(pid, None, None, None)
    on = reputational(db, conds, {"engagement_weighting": True})
    off = reputational(db, conds, {"engagement_weighting": False})
    assert on["value"] == off["value"]        # nessun dato engagement → fattore neutro
    assert on == _rep_oracle(db, pid, None, None, None, {"engagement_weighting": True})  # parità
    db.close()
```
> NB: `_rep_oracle` esistente chiama la pura `reputational_impact_index(_fetch_rows(...), config)`. Se la sua firma non passa `config`, è già così (lo passa). Verifica.

- [ ] **Step 2: Run, expect FAIL** — `cd backend && .venv/bin/python -m pytest tests/test_sql_indices.py -k engagement -v` (KeyError/AttributeError: engagement_factor mancante o flag ignorato).

- [ ] **Step 3: Pura** — in `indices.py`:
  - `DEFAULT_INDEX_CONFIG`: aggiungi `"engagement_weighting": True,`.
  - Import: `from app.metrics.aggregate import interactions` (in cima; aggregate NON importa indices → nessun ciclo, verifica con `.venv/bin/python -c "import app.metrics.indices"`).
  - Helper (dopo `authority`):
```python
def engagement_factor(inter: float, max_log_inter: float, enabled: bool) -> float:
    if not enabled or max_log_inter <= 0:
        return 1.0
    return log1p(max(0.0, inter)) / max_log_inter
```
  - In `reputational_impact_index`: dopo `authority_on = ...` aggiungi `engagement_on = config.get("engagement_weighting", True)`. Dopo il calcolo di `max_log_followers`, aggiungi:
```python
    max_log_interactions = max((log1p(max(0.0, interactions(m))) for m in with_sentiment), default=0.0)
```
  - Nel loop, cambia il calcolo del peso in:
```python
        weight = base * authority(m.get("author_followers"), max_log_followers, authority_on) \
                 * engagement_factor(interactions(m), max_log_interactions, engagement_on)
```
  - Aggiungi a `fallbacks` (vicino a quello di authority): `if engagement_on and max_log_interactions <= 0: fallbacks.append("engagement neutro: nessun dato interazioni")`.

- [ ] **Step 4: SQL** — in `sql_indices.py reputational`, dopo `authority_on = ...` aggiungi `engagement_on = config.get("engagement_weighting", True)`; dopo il blocco `authority`:
```python
    inter_nn = case((_INTERACTIONS < 0, 0), else_=_INTERACTIONS)  # greatest0, Postgres-safe (ln su >=1)
    max_logi = db.execute(select(func.max(func.ln(1 + inter_nn))).where(*sent_conds)).scalar() or 0.0
    if engagement_on and max_logi > 0:
        eng = func.ln(1 + inter_nn) / max_logi
    else:
        eng = 1.0
    weight = base * authority * eng
```
(sostituisci la riga `weight = base * authority`). Importa `_INTERACTIONS` da `app.metrics.sql_summary` in `sql_indices.py` (verifica l'import). Il fattore è identico alla pura (`log1p(x)=ln(1+x)`, `inter_nn`=`max(0,·)`).

- [ ] **Step 5: Config validation** — in `analytics.py _validate_config`, aggiungi:
```python
    ew = config.get("engagement_weighting")
    if ew is not None and not isinstance(ew, bool):
        raise HTTPException(status_code=422, detail="engagement_weighting deve essere booleano")
```

- [ ] **Step 6: Run, expect PASS** — `cd backend && .venv/bin/python -m pytest tests/test_sql_indices.py -k engagement -v`, poi FULL suite `.venv/bin/python -m pytest`. **Se test esistenti del reputazionale falliscono perché asseriscono VALORI fissi** (non parità) cambiati dal default ON: aggiorna l'atteso al nuovo valore se il test verifica il comportamento reale, OPPURE passa `engagement_weighting=False` nel config del test se quel test vuole esplicitamente il vecchio modello. NON indebolire i test di parità. Riporta quali hai toccato e perché.

- [ ] **Step 7: Smoke Postgres** (obbligatorio):
```bash
cd backend && DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/research_insight" .venv/bin/python -c "
from sqlalchemy import create_engine; from sqlalchemy.orm import Session
from app.metrics.sql_indices import sql_indices; from app.metrics.indices import DEFAULT_INDEX_CONFIG
e=create_engine('postgresql+psycopg://postgres:postgres@localhost:5432/research_insight')
with Session(e) as db:
    on=sql_indices(db,44,None,None,None,{**DEFAULT_INDEX_CONFIG,'engagement_weighting':True})['reputational_impact']['value']
    off=sql_indices(db,44,None,None,None,{**DEFAULT_INDEX_CONFIG,'engagement_weighting':False})['reputational_impact']['value']
    print('OK reputational ON=',on,'OFF=',off,'differiscono:',on!=off)
"
```
Atteso: stampa OK, nessun ProgrammingError; ON e OFF (di norma) differiscono. Riporta l'output.

- [ ] **Step 8: Commit**
```bash
git add backend/app/metrics/indices.py backend/app/metrics/sql_indices.py backend/app/api/analytics.py backend/tests/test_sql_indices.py
git commit -m "feat(indici): peso engagement nel reputazionale (engagement_weighting, default on)"
```

---

### Task 2: Frontend — toggle "Pesa per engagement"

**Files:**
- Modify: `frontend/src/api.ts` (`interface IndexConfigData`)
- Modify: `frontend/src/components/dashboard/IndexSettings.tsx`
- Test: `frontend/src/api.test.ts` (verifica restino verdi)

**Interfaces:**
- Consumes: `index-config` GET/PUT con `engagement_weighting` (Task 1).
- Produces: `IndexConfigData.engagement_weighting?: boolean`; toggle nel pannello.

- [ ] **Step 1: api.ts** — in `interface IndexConfigData` aggiungi `engagement_weighting?: boolean;` (accanto a `authority_weighting`/`use_engagement_fallback`).

- [ ] **Step 2: IndexSettings.tsx** — aggiungi un checkbox accanto a quello di `authority_weighting`, stesso markup:
```tsx
<label className="flex items-center gap-2 text-sm">
  <input type="checkbox" checked={config.engagement_weighting !== false}
    onChange={(e) => setConfig((c) => c && ({ ...c, engagement_weighting: e.target.checked }))} />
  Pesa per engagement
</label>
```
con una didascalia breve (`text-xs text-muted-foreground`): "i post senza interazioni pesano meno nell'impatto". `checked={config.engagement_weighting !== false}` riflette il default ON quando il campo è assente.

- [ ] **Step 3: Run** — `cd frontend && npx vitest run` (verde; era 50) e `npm run build` (pulita, 0 errori TS). Se un test referenzia `IndexConfigData` in modo esaustivo, aggiornalo; altrimenti nessun nuovo test.

- [ ] **Step 4: Commit**
```bash
git add frontend/src/
git commit -m "feat(ui): toggle Pesa per engagement nelle impostazioni indici"
```

---

## Self-Review (compilata)
**Spec coverage:** §1 pura → Task 1 step 3; §2 SQL → step 4; §3 config (default+validation) → step 3/5; §4 frontend → Task 2; §5 testing (parità ON/OFF + edge neutro + smoke Postgres) → Task 1 step 1/6/7 + Task 2 step 3. Rimandati (forza configurabile, engagement nella visibilità) NON in alcun task ✓.

**Placeholder scan:** codice completo per pura (helper + integrazione), SQL (blocco fattore), config validation, frontend toggle. Nessun TODO/TBD. Il "se test di valore fisso falliscono, aggiornali" (step 6) è un'istruzione operativa, non un placeholder di codice.

**Type consistency:** `engagement_factor(inter, max_log_inter, enabled)` firma coerente; `engagement_weighting` (bool, default True) coerente DEFAULT_INDEX_CONFIG ↔ pura ↔ SQL ↔ _validate_config ↔ IndexConfigData (frontend); `interactions(row)` pura == `_INTERACTIONS` SQL (ibrido già allineato dalle ondate precedenti); `inter_nn`/`max(0,·)` clamp identico ai due lati.

**Rischio #1 (parità):** fattore identico pura↔SQL (`log1p(x)=ln(1+x)`, stesso clamp `max(0,·)`, stesso `max_log` su `sent_conds`, divisione solo se `>0`); l'oracolo `_rep_oracle` (pura su `_fetch_rows`) non-tautologico lo verifica ON e OFF.
**Rischio #2 (Postgres ln/0):** `1 + inter_nn ≥ 1` (mai ln(0)); `max_logi` guard `> 0` prima della divisione; lo smoke su :5432 (step 7) lo conferma.
**Rischio #3 (default ON):** cambia i valori reputazionali → step 6 gestisce i test di valore fisso; i test di parità restano verdi (stesso config su entrambi i lati). `_INTERACTIONS` import in sql_indices.py va aggiunto se assente.
