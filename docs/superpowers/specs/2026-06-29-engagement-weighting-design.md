# Impatto pesato sull'engagement (indice reputazionale) — Design (fase 2 #4)

**Data:** 2026-06-29
**Branch:** `engagement-weighting` (off `main` @ d79d3eb)

## Goal
Far contare la **risonanza** (engagement) nell'indice reputazionale: i post con 0 interazioni non devono pesare nell'impatto solo perché hanno reach/follower. Un fattore engagement nel peso per-post porta i post silenziosi a contribuire ~0 alla media pesata del sentiment.

## Contesto (modello attuale, `backend/app/metrics/indices.py` pura + `sql_indices.py` SQL)
- **Reputazionale** = media pesata del sentiment: per-post `weight = base × authority`, dove `base` = reach → (`engagement` se `use_engagement_fallback`) → 1.0; `authority` = `0.5 + log1p(follower)/max_log_follower` clamp 0.5-1.5 (se `authority_weighting`), helper `authority(...)`. NESSUN fattore engagement oggi.
- Config indici estendibile: `DEFAULT_INDEX_CONFIG` + `_validate_config` (analytics.py) + `index-config` GET/PUT + pannello `IndexSettings`.
- `interactions(row)` (ibrido like+comment+share / fallback engagement) in `aggregate.py`; mirror SQL `_INTERACTIONS` in `sql_summary.py`. `normalize_series`/`log1p` già usati.

## Decisioni (brainstorming)
1. **Scope = solo indice REPUTAZIONALE** (la visibilità resta esposizione pura).
2. **Combina** (non sostituisce): `weight = base(reach) × authority × engagement_factor`.
3. **engagement_factor** = `log1p(max(0, interactions)) / max_log_interactions` ∈ [0,1] (verso ~0 per i silenziosi), con **fallback neutro 1.0** se flag OFF o `max_log_interactions <= 0` (nessun dato engagement nel set) — specchio del comportamento di `authority`.
4. **Default ON** (flag `engagement_weighting`, toggle nel pannello indici come `authority_weighting`).

## Approccio architetturale
Helper `engagement_factor(inter, max_log_inter, enabled)` simmetrico ad `authority`; `max_log_interactions = max(log1p(interactions(m)))` sulle mention con sentiment; peso per-post moltiplicato. Mirror SQL identico nel `reputational` di `sql_indices.py`. **Parità pura==SQL testata + smoke Postgres** (la lezione ln(0)/booleani: argomento di `ln` sempre ≥ 1 via `1+max(0,interactions)`, divisione solo se `max_log_inter > 0`).

---

## Componenti

### 1. Backend — pura (`indices.py reputational_impact_index`)
- Leggi `engagement_on = config.get("engagement_weighting", True)`.
- Calcola `max_log_interactions = max((log1p(max(0.0, interactions(m))) for m in with_sentiment), default=0.0)`.
- Helper:
```python
def engagement_factor(inter: float, max_log_inter: float, enabled: bool) -> float:
    if not enabled or max_log_inter <= 0:
        return 1.0
    return log1p(max(0.0, inter)) / max_log_inter
```
- Nel loop: `weight = base * authority(...) * engagement_factor(interactions(m), max_log_interactions, engagement_on)`.
- `fallbacks`: se `engagement_on and max_log_interactions <= 0` → append `"engagement neutro: nessun dato interazioni"`.
- Import `interactions` da `aggregate` (verificare assenza ciclo: aggregate non importa indices → ok).

### 2. Backend — SQL (`sql_indices.py reputational`)
- `engagement_on = config.get("engagement_weighting", True)`.
- `max_log_inter = db.execute(select(func.max(func.ln(1 + greatest0(_INTERACTIONS)))).where(*sent_conds)).scalar() or 0.0` dove `greatest0(x)` = `case((x < 0, 0), else_=x)` (Postgres-safe, niente ln(0): `1 + (≥0)` ≥ 1).
- Fattore per-post: `eng = case((engagement_on_and_maxlog>0 ...))`: se `engagement_on and max_log_inter > 0` → `func.ln(1 + greatest0(_INTERACTIONS)) / max_log_inter`, else `1.0` (literal). Costruito a build-time secondo i flag (come fa già `base`/`authority`).
- `weight = base * authority * eng`. Resto invariato. Parità byte-identica con la pura.

### 3. Config
- `DEFAULT_INDEX_CONFIG["engagement_weighting"] = True`.
- `_validate_config` (analytics.py): se `engagement_weighting` presente, deve essere bool (422 altrimenti). (authority_weighting/use_engagement_fallback oggi non validati esplicitamente; aggiungo una validazione bool leggera per il nuovo flag.)
- `index-config` GET ritorna il flag; PUT lo persiste (il config è un blob JSON, già round-trip).

### 4. Frontend
- `IndexConfigData` (api.ts) += `engagement_weighting?: boolean`.
- `IndexSettings`: toggle "Pesa per engagement" (stesso pattern di `authority_weighting`), con didascalia breve ("i post senza interazioni pesano meno nell'impatto"). Default mostrato come ON quando il valore è `!== false`.

### 5. Testing
- **Parità pura/SQL** (`test_sql_indices.py` / `test_indices.py`): reputazionale con `engagement_weighting` ON e OFF → `reputational(db, conds, cfg) == _rep_oracle(...)` byte-identico, su seed con interazioni miste (alcune 0, alcune alte) + un caso ON con tutte-0-interazioni (fallback neutro → uguale a OFF).
- **Edge**: nessuna divisione per zero; `ln` mai su 0; interazioni negative clampate.
- **Smoke Postgres reale** (`localhost:5432`): `sql_indices(db,44,...,config con engagement_weighting True/False)` senza ProgrammingError; il valore reputazionale ON differisce da OFF (i silenziosi escono).
- **Frontend** vitest: `IndexConfigData` round-trip con il flag; build pulita.

---

## Data flow
`index-config` (con `engagement_weighting`) → `analytics_indices` → `sql_indices`/`reputational` (peso `base×authority×engagement_factor`) → valore+serie. La pura `reputational_impact_index(rows, config)` resta l'oracolo di parità (usata anche da export/digest/pptx — vedi nota).

## Error handling / edge cases
- `engagement_weighting` OFF → `engagement_factor`=1.0 ovunque → reputazionale identico a oggi (retro-compat: i test esistenti che non passano il flag usano default... ATTENZIONE: default ON cambia i test esistenti del reputazionale → vanno aggiornati gli oracoli/aspettative, vedi sotto).
- `max_log_interactions <= 0` (nessun dato engagement) → fattore neutro 1.0 → reputazionale = come senza il fattore (no degenerazione su dataset tutti-silenziosi).
- `interactions` negative → clamp a 0 (argomento ln ≥ 1).
- Parità: fattore identico pura↔SQL; `_INTERACTIONS` == `interactions(row)` (ibrido) già allineati.
- **Default ON impatta i test esistenti**: i test di parità del reputazionale e `_full_oracle`/`_rep_oracle` confrontano pura vs SQL chiamando entrambe con lo stesso config → restano coerenti (entrambi i lati applicano il fattore). MA eventuali test che asseriscono VALORI numerici fissi del reputazionale (non parità) cambieranno → aggiornarli ai nuovi valori o passare `engagement_weighting=False` dove si vuole il comportamento vecchio.

## Scope
**In:** `engagement_factor` + integrazione nel reputazionale pura+SQL; flag `engagement_weighting` (default True) in config/validation; toggle frontend; parità+smoke.
**Rimandato:** forza/pesi del fattore configurabili da UI; engagement nella visibilità; #2 pesi influencer configurabili.

## Note
- **Doppio conteggio con `use_engagement_fallback`**: un post senza reach usa `engagement` (campo aggregato) come `base` E viene pesato dal fattore `interactions` → l'engagement conta "doppio" per quei post. Flag ortogonali (scelta utente, entrambi default ON); accettabile, documentato.

## Open questions
Nessuna (scope, formula, forza, default risolti in brainstorming).
