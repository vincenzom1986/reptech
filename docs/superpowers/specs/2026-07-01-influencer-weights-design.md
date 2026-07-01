# Pesi influencer configurabili da UI — Design

**Data:** 2026-07-01
**Branch:** `influencer-weights` (off `main` @ ed59e49)

## Goal
Rendere configurabili da UI i pesi dell'**Impatto influencer** (oggi fissi 60/40: follower/interazioni). Chiude il residuo della fase 2 influencer ("pesi 60/40 configurabili da UI"). Nessuna migrazione.

## Contesto (stato attuale)
- Impatto composito 0-100 = `round(100*(w_aud·norm(followers_max) + w_res·norm(interactions_sum)),1)`, `norm=normalize_series` (log1p+min-max, indices.py).
- **La funzione pura** `top_influencers(rows, top_n=10, w_aud=0.6, w_res=0.4)` (`app/metrics/insights.py`) e il **mirror SQL** `sql_top_influencers(db, conds, top_n=10, w_aud=0.6, w_res=0.4)` (`app/metrics/sql_summary.py`) **accettano già i pesi** (parità: stesso blend Python su entrambi, placeholder filtrati prima della normalizzazione). La pura è l'oracolo dei test; l'**unico consumer live** è `sql_summary` (l'endpoint `GET /analytics/summary` usa il path SQL).
- `sql_summary(db, project_id, frm, to, channel, config, ...)` **riceve già `config`**, ma a `sql_summary.py:483` chiama `sql_top_influencers(db, conds, top_n=25)` **senza pesi** → default 60/40.
- Config indici: `IndexConfig` (JSON), `GET/PUT /projects/{id}/index-config`, validata da `_validate_config` (analytics.py). Contiene `visibility_weights` (dict che deve sommare 1.0, con validazione + UI a più campi), `peak_sensitivity`, `engagement_weighting` (bool), `weak_signal` (dict) — pattern per aggiungere un campo validato. `DEFAULT_INDEX_CONFIG` in indices.py.
- Frontend: `IndexSettings.tsx` (pannello "Impostazioni indici") con input per i pesi visibilità + indicatore "Somma pesi" + toggle; `IndexConfigData` in `api.ts`.

## Decisioni (brainstorming)
1. Config = **dict** `influencer_weights={followers, interactions}` (coerente con `visibility_weights`, estensibile), validato somma≈1.0.
2. UI = **uno slider** (peso follower 0-100%; interazioni = complemento). Il frontend invia sempre il dict `{followers: x, interactions: 1-x}` → somma 1 garantita.
3. **Retro-compat**: `influencer_weights` assente → default 60/40 (config esistenti invariate).
4. Solo il pannello Influencer è influenzato; indici, `enriched_top_authors` (PPTX) e ogni altro consumer INVARIATI.

---

## Componenti

### 1. Backend — default + validazione + threading
- `app/metrics/indices.py` — `DEFAULT_INDEX_CONFIG` aggiunge `"influencer_weights": {"followers": 0.6, "interactions": 0.4}`.
- `app/api/analytics.py::_validate_config` — se `influencer_weights` presente: dev'essere un dict con `followers` e `interactions` numerici (no bool) che sommano 1.0 (±0.01), altrimenti `HTTPException(422)`. Assente → nessun errore (retro-compat). Stile identico al blocco `visibility_weights`.
- `app/metrics/sql_summary.py::sql_summary` — prima della chiamata: `iw = config.get("influencer_weights") or {}`; poi `sql_top_influencers(db, conds, top_n=25, w_aud=float(iw.get("followers", 0.6)), w_res=float(iw.get("interactions", 0.4)))`. Nessun'altra riga cambia; `sql_top_influencers`/`top_influencers` restano invariati (già parametrizzati).

### 2. Frontend — tipo + slider
- `api.ts` — `IndexConfigData` aggiunge `influencer_weights?: { followers: number; interactions: number }`.
- `IndexSettings.tsx` — nuova sezione "Impatto influencer": **uno slider** `<input type="range" min=0 max=100 step=5>` legato a `Math.round((influencer_weights?.followers ?? 0.6) * 100)`; onChange imposta `influencer_weights = { followers: v/100, interactions: round(1 - v/100, 2) }`. Etichetta dinamica "Follower N% · Interazioni M%" + caption ("più a destra = i follower contano di più; più a sinistra = le interazioni contano di più"). Se `config.influencer_weights` è assente il controllo mostra 60/40. Al "Salva e ricalcola" (già presente) la config viene salvata e il pannello Influencer si aggiorna via summary.

## Data flow
UI slider → `updateIndexConfig` (PUT, validato) → `IndexConfig.config.influencer_weights` → al prossimo `GET /analytics/summary`, `sql_summary` legge i pesi e li passa a `sql_top_influencers` → nuovo ranking Impatto. Il valore `impact` cambia; follower/interazioni/engagement_rate/posts INVARIATI.

## Error handling / edge cases
- `influencer_weights` assente → default 60/40 (sia backend threading sia UI display).
- Somma ≠ 1.0 (solo se manipolata via API grezza; l'UI-slider la garantisce sempre) → 422 con messaggio chiaro.
- Un solo influencer o followers/interactions tutti uguali → `normalize_series` gestisce hi==lo (comportamento esistente, invariato).
- Pesi 100/0 o 0/100 → validi (somma 1); ranking per solo follower o sole interazioni.

## Testing
- **`_validate_config`** (unit): `influencer_weights` valido (0.6/0.4) passa; somma≠1.0 → 422; non-dict → 422; valore non-numerico/bool → 422; assente → passa (retro-compat). Riusa il pattern dei test esistenti su `visibility_weights`/`peak_sensitivity`.
- **Threading in `sql_summary`** (integrazione, DB): seed con ≥2 autori non-placeholder dove il ranking per follower differisce dal ranking per interazioni; `sql_summary` con `influencer_weights={followers:1.0, interactions:0.0}` → primo per follower; con `{followers:0.0, interactions:1.0}` → primo per interazioni (asserzione non tautologica sull'ordine `top_influencers`); config senza il campo → identico al default 60/40.
- **Parità pura==SQL con pesi custom**: `top_influencers(rows, w_aud, w_res)` == `sql_top_influencers(db, conds, w_aud, w_res)` per pesi non-default (estende/riusa il test di parità esistente). Blend in Python su entrambi → parità già garantita; il test lo blinda.
- Suite backend intera verde. **Smoke Postgres** consigliato (tocca `sql_summary`) ma il GROUP BY di `sql_top_influencers` è INVARIATO (cambiano solo i coefficienti Python) → non obbligatorio.
- **Frontend**: NIENTE component-test (no jsdom). Il campo `influencer_weights` viaggia nel JSON di `getIndexConfig`/`updateIndexConfig` (già testati genericamente); lo slider è verificato da `npm run build` (tsc) + smoke live.
- **Live smoke** (proj 44): spostare lo slider verso "interazioni", Salva → il ranking Impatto cambia (es. sale un autore con eng-rate alto); verso "follower" → risalgono i grandi account.

## Scope
**In:** `influencer_weights` in DEFAULT_INDEX_CONFIG + `_validate_config`; threading in `sql_summary`; tipo frontend + slider in IndexSettings; test.
**Fuori:** pesi separati per `enriched_top_authors`/PPTX (usa la sua metrica, intatta); rendere configurabili altri coefficienti (engagement/authority già toggle); preset UI; migrazione (config è JSON).

## Open questions
Nessuna (shape dict, slider singolo, default 60/40, validazione somma-1 risolti in brainstorming).
