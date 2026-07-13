# Stima età — Fase 2 (affinamento LLM, funnel top-N per interazioni) — Design

**Data:** 2026-07-13
**Branch:** `age-llm-refine` (off `main` @ `4210045`)
**Milestone:** enrichment demografico — Fase 2 (LLM) sopra la Fase 1 euristica

## Obiettivo

La Fase 1 (già in produzione) stima la fascia d'età di TUTTI gli autori social con un'euristica
deterministica (prior canale + keyword), confidenza tipica 0,45-0,55. La **Fase 2** usa un LLM per
**affinare** la stima dei **top-N autori social per interazioni** (i più visti/influenti),
sovrascrivendo l'euristica con una stima a confidenza più alta. È **opt-in** e **bounded** (N cap
→ costo prevedibile: ~1 chiamata per ogni ~10 autori del top-N, non per tutti i post né tutti gli
autori). Il resto degli autori resta con la stima euristica.

**Scelte confermate col brainstorming:**
- Funnel = **top-N autori per interazioni** (like+commenti+condivisioni ibride; reach=0% nei dati).
- LLM stima **indipendente** (profilo autore = testo aggregato + canale; NON riceve il prior
  euristico → niente anchoring bias).
- Colonna `age_source` per distinguere heuristic vs llm (il funnel salta i già-`'llm'` al re-run).
- N default 200, override via `?top_n=`. Bottone separato dal bottone euristico gratuito.

Rimane **per-autore** (come Fase 1): 1 stima per autore, tutte le sue righe social ereditano
`(band, conf, source='llm')`.

## §1 — Modello dati

Colonna additiva su `Mention`:

```python
# app/models/mention.py — accanto a age_confidence
# 'heuristic' (Fase 1) | 'llm' (Fase 2, affinato dall'AI) | None. Il funnel LLM salta i 'llm'.
age_source: Mapped[str | None] = mapped_column(Text, default=None)
```

- Migrazione additiva `o5e6f7a8b9c0` (`down_revision = "n4d5e6f7a8b9"`). Backfill: le righe già
  stimate dalla Fase 1 hanno `estimated_age_band IS NOT NULL` → setta `age_source='heuristic'`
  dove è NULL e la banda non è NULL (idempotente). Le righe non stimate restano NULL.
- **Fase 1 aggiornata** (piccola modifica): il job `app/api/age.py::_run_job` e
  `migrations_support.backfill_estimated_age` settano anche `age_source='heuristic'` quando
  scrivono una banda. Così le nuove stime euristiche sono etichettate.
- **Guardia anti-sovrascrittura (a livello AUTORE):** il job euristico Fase 1 aggiorna TUTTE le
  righe social dell'autore in blocco → un guard *per-riga* non protegge le righe `'llm'`. Quindi il
  target-autori del job euristico deve **escludere gli autori che hanno QUALSIASI riga `'llm'`**
  (`author_handle NOT IN (SELECT author_handle … WHERE age_source='llm')`, project-scoped). Così un
  autore già affinato dall'AI è "di proprietà" dell'LLM e l'euristica non lo tocca mai. **Trade-off
  accettato (limite noto Fase 2):** se un autore già-`'llm'` riceve nuovi post a un import
  successivo, quei nuovi post restano `estimated_age_band=NULL` (l'euristica lo salta; il breakdown
  conta i post, quindi i nuovi post non entrano finché non si ri-affina). Raro e bounded; documentato.
  Senza questa guardia, un re-run del job euristico azzererebbe l'affinamento LLM.

## §2 — Estimator LLM (`app/ai/age_estimator.py`)

Mirror di `app/ai/sentiment.py`:

```python
_BANDS = ["18-24", "25-34", "35-44", "45-54", "55+"]

class AgeEstimator(Protocol):
    def estimate(self, profiles: list[dict], *, model=None, db=None, org_id=None) -> list[dict] | None: ...
    # profiles: [{"channel": str|None, "text": str}]; ritorna [{"band": str, "confidence": float}] o None

class LiteLLMAgeEstimator:
    @staticmethod
    def _parse(out: str, n: int) -> list[dict] | None:
        # estrae array JSON di n oggetti {band, confidence}; valida band ∈ _BANDS,
        # confidence clamp [0,1]; scarta il batch (None) se malformato/len≠n/band invalida
    def estimate(self, profiles, *, model=None, db=None, org_id=None):
        out = complete(_build_messages(profiles), model=model, db=db, org_id=org_id)
        return self._parse(out, len(profiles))

class FakeAgeEstimator:  # per i test, no LLM reale
    def __init__(self, band="25-34", confidence=0.8, fail=False): ...
    def estimate(self, profiles, *, ...): return None if fail else [{"band": self.band, "confidence": self.confidence}] * len(profiles)

def get_age_estimator() -> AgeEstimator: return LiteLLMAgeEstimator()
```

`_build_messages(profiles)`: prompt IT — analista di social listening; per OGNI profilo (canale +
testo troncato, es. 600 char) stima la fascia d'età dell'autore tra le 5 bande + una confidenza
0-1; rispondi SOLO con un array JSON di N oggetti `{"band","confidence"}` nell'ordine. Anti-
invenzione: banda ESATTAMENTE tra quelle date; è una stima di cluster.

## §3 — Funnel + job (`app/api/age_llm.py`, mirror job sentiment LLM)

- **Selezione top-N** (una query): `SELECT author_handle, SUM(_INTERACTIONS) AS inter
  FROM mentions WHERE project_id=:p AND author_handle IS NOT NULL AND lower(channel) IN
  SOCIAL_CHANNELS AND spam IS NOT TRUE AND is_duplicate IS NOT TRUE AND (age_source IS DISTINCT
  FROM 'llm') GROUP BY author_handle ORDER BY inter DESC LIMIT :n`. Riusa `_INTERACTIONS` di
  `sql_summary.py`.
- **`_run_job(project_id, estimator, org_id, top_n)`**:
  1. autori target = i top-N (sopra);
  2. per batch di `_BATCH=10` autori: costruisci il profilo (testo aggregato cap + canale
     dominante di ciascun autore, riusando l'idea di `estimate_age_for_author` per l'aggregazione),
     chiama `estimator.estimate(profiles, db, org_id)`;
  3. batch fallito (None) → contalo in `failed`, continua (paging su `offset(failed)` come sentiment);
  4. per ogni autore riuscito: `UPDATE` tutte le sue righe social → `estimated_age_band`,
     `age_confidence`, `age_source='llm'` (chunked);
  5. a fine job: clear cache pannelli (age_breakdown cachato; mutazione count-invariante).
     **NIENTE rebuild_metrics_daily** (età non aggregata lì).
- **`POST /projects/{id}/age/refine?top_n=`** (202 `{total}`): `_require_project`; **pre-flight
  `resolve_default_model(db, org_id)`→409** se org senza chiave; guardia "già in corso"→409;
  `_spawn` thread; `_spawn` fallito→500. `total` = n. autori target (min(N, disponibili)).
- **`GET /projects/{id}/age/refine/status`** (`{status,total,done,failed,remaining}`); `remaining`
  = n. autori eleggibili non ancora `'llm'` (per il bottone). Seam `_JOBS`/`_SESSION_FACTORY`/
  `_spawn` come sentiment; conftest resetta.

## §4 — Frontend

- `api.ts`: `AgeRefineStatus` + `startAgeRefine(projectId, topN?)`/`getAgeRefineStatus` (mirror
  sentiment). `age_breakdown` type invariato (già presente); opzionale `llm_count` (vedi §5).
- `AgeEstimateCard.tsx` (Dati) estesa con un **secondo bottone** "Affina età con AI (top {N})"
  quando c'è tassonomia/dati social; progress separato; copy "costo LLM, affina i più influenti".
  (Oppure una card gemella `AgeRefineCard.tsx` — decisione d'implementazione nel piano.)
- Pannello "Fascia d'età": mostra "· N validati con AI" se `llm_count>0` (vedi §5). Etica invariata.

## §5 — Conteggio "validati con AI" (incluso — confermato dall'utente)

`age_breakdown` guadagna `llm_count` = n. righe con `age_source='llm'` (pura + SQL, come `known`).
Il pannello mostra "· {llm_count} validati con AI" nell'hint. Parità pura==SQL (round non serve, è
un conteggio intero). Dà trasparenza etica su cosa è AI-validato vs euristico.

## §6 — Testing

- **Estimator** `test_age_estimator.py`: `_parse` (array valido; band fuori-insieme→None;
  len≠n→None; conf clamp; JSON sporco→None); Fake.
- **Job** `test_age_llm_api.py` (Fake via DI, no LLM reale): selezione top-N per interazioni
  (autore con più like scelto, gli altri no col cap); override→source='llm' su tutte le righe
  dell'autore; **pre-flight 409** (org senza chiave, come `test_sentiment_enrich`); per-autore
  coerente; status shape. `_spawn` inline.
- **Guardia Fase 1**: test che il re-run del job euristico NON sovrascrive le righe `'llm'`.
- **Parità** `age_breakdown.llm_count` pura==SQL (se incluso §5).
- **Backfill** `age_source='heuristic'` idempotente (SQLite + smoke Postgres).
- **Smoke Postgres**: SUM(_INTERACTIONS) + top-N + IN + `IS DISTINCT FROM`.
- Frontend: `startAgeRefine`/`getAgeRefineStatus` in `api.test.ts` + build.

## §7 — Costi, etica, garanzie

- **Costo bounded**: ≤ ceil(N/10) chiamate LLM per run (N=200 → ≤20 chiamate). Il resto resta
  euristico. Nessuna chiamata su dataset senza social. Pre-flight 409 se org senza chiave (nessun
  costo speso a vuoto).
- **Etica invariata**: stima di cluster, confidenza mostrata, gate 15%. `age_source` rende
  trasparente cosa è AI-validato.
- **Coerenza per-autore**: il job aggiorna TUTTE le righe social dell'autore (come il fix Fase 1).
- **Nessuna regressione**: colonna additiva; il job euristico Fase 1 aggiornato per non pestare
  le righe `'llm'` (guardia `IS DISTINCT FROM 'llm'`) — questa è la modifica più delicata, coperta
  da un test dedicato.

## §8 — Fuori scope (futuro)

- Funnel alternativi (campione X%, brand-keyword) — l'architettura del target lo rende un semplice
  cambio di query.
- LLM per-post; feedback loop di validazione statistica dell'euristica; N configurabile da UI
  (ora `?top_n=`).

## File toccati (indicativo)

- `app/models/mention.py` — colonna `age_source`.
- `app/ai/age_estimator.py` — estimator LLM (nuovo).
- `app/api/age_llm.py` — funnel + job + endpoint (nuovo); router in `main.py`.
- `app/api/age.py` + `app/migrations_support.py` — settano `age_source='heuristic'`; job euristico
  guardia `IS DISTINCT FROM 'llm'`.
- `app/metrics/insights.py` + `sql_summary.py` — `llm_count` in age_breakdown (§5, opzionale).
- `alembic/versions/o5e6f7a8b9c0_age_source.py` — migrazione + backfill 'heuristic'.
- `frontend/src/api.ts` + `AgeEstimateCard.tsx`/`AgeRefineCard.tsx` — trigger refine.
- test backend/frontend come §6; conftest reset del nuovo job.
