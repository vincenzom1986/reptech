# Stima età autori — Fase 1 (euristica per-autore, zero costo) — Design

**Data:** 2026-07-13
**Branch:** `age-estimation` (off `main` @ `e149f34`)
**Milestone:** enrichment demografico (nuova dimensione: fascia d'età stimata)

## Obiettivo

Stimare una **fascia d'età dell'autore** (`estimated_age_band`) a partire dai dati già
importati (Excel/JSON), presentata come **stima statistica di cluster** (mai dato certo del
singolo). Nessun campo età esiste nel `raw` → l'età va **inferita**.

**Decomposizione (scelta utente "euristica prima, LLM poi"):**
- **Fase 1 (QUESTA ondata):** motore **euristico deterministico** (canale + segnali linguistici),
  **per-autore**, **zero costo** (no LLM, no chiavi, no dipendenze nuove). Persistita in colonna.
- **Fase 2 (ondata separata, fuori scope qui):** funnel LLM che affina i casi a bassa confidenza
  (LLM solo su un sottoinsieme rilevante: alto engagement / keyword brand / campione). Si aggancia
  sopra la colonna già persistita, sovrascrivendo con confidenza più alta.

**Granularità (scelta utente):** **per-autore distinto**, non per-post. Tutti i post di un autore
ereditano la stessa banda (coerenza garantita, molto più economico — gli autori sono molti meno
dei post).

## Realtà dei dati (misurata live)

- proj 50: 73.756 WEB (testate/RSS, **non persone**) + minoranza social (Twitter 2.111,
  Instagram 425, Facebook 259, Reddit 93, TikTok 50, YouTube 36, Bluesky 46, VK 39).
- proj 85/87: puro social Apify (LinkedIn 125 + TikTok 50).
- **Nessun campo età nel `raw`.**

Conseguenza di design: i **canali news** (WEB/PRINT/WORDPRESS/BLOG/RSS) → banda `None` (non
persone). Il job processa quindi **solo il sottoinsieme social** → text-fetch piccolo → veloce
anche su proj 50. Il **coverage gate** (known/total < 15%) nasconde l'età sui dataset news-heavy
(proj 50 ≈ 4,5% → nascosto) e la mostra sui social puri (proj 85/87 → mostrato). Onesto per
costruzione.

## §1 — Modello dati

Due colonne additive su `Mention` (denormalizzate: tutti i post dell'autore = stessa stima):

```python
# app/models/mention.py — accanto a gender
# Stima di cluster della fascia d'età dell'autore (euristica Fase 1, LLM in Fase 2).
# Derivata, NON in FIELD_TYPES, mai mappabile, mai un dato certo del singolo.
estimated_age_band: Mapped[str | None] = mapped_column(Text, default=None)
age_confidence: Mapped[float | None] = mapped_column(Float, default=None)
```

- `estimated_age_band` ∈ {`"18-24"`, `"25-34"`, `"35-44"`, `"45-54"`, `"55+"`, `None`}.
- `age_confidence` ∈ [0,1], `None` se banda `None`.
- Migrazione additiva con **`down_revision = "m3c4d5e6f7a8"`** (alembic head corrente confermato;
  delete-fix e rifiniture non hanno aggiunto migrazioni). Backfill **idempotente**: ricalcolo
  deterministico dell'euristica
  su tutte le righe esistenti (riusa lo stesso motore puro; come `backfill_is_duplicate`). NON
  ricalcola nulla di LLM (Fase 1 è pura).
- Non in `FIELD_TYPES`; non in `MentionOut`/export/analytics fetch salvo il pannello dedicato.

## §2 — Motore euristico (puro, per-autore)

Modulo nuovo `app/metrics/age.py`, funzioni **pure** (nessun DB, nessun LLM):

```python
def estimate_age(channel: str | None, text: str) -> tuple[str | None, float]:
    """Stima (banda, confidenza) da UN canale + testo aggregato dell'autore.
    None se canale news o segnale insufficiente."""
```

Logica (deterministica, spiegabile):

1. **Prior di canale** (baseline, no testo). Tabella `_CHANNEL_PRIOR` (match case-insensitive su
   `channel` normalizzato):
   | canale | banda | conf base |
   |---|---|---|
   | tiktok | 18-24 | 0.55 |
   | instagram | 25-34 | 0.45 |
   | reddit | 25-34 | 0.40 |
   | twitter / x | 25-34 | 0.35 |
   | bluesky | 25-34 | 0.35 |
   | youtube | 25-34 | 0.30 |
   | vk | 25-34 | 0.30 |
   | linkedin | 35-44 | 0.45 |
   | facebook | 45-54 | 0.45 |
   | (news: web/print/wordpress/blog/rss/…) | **None** | — |
   | (canale ignoto/assente) | None | — |

2. **Segnali linguistici** (dal testo aggregato dell'autore, lowercase, word-boundary IT). Insiemi
   di keyword ad alto segnale che **votano** una banda con un peso; il prior di canale è esso stesso
   un voto. Esempi (le liste esatte nel piano):
   - **giovane/studente** ("maturità","liceo","erasmus","esame universitario","matricola" + slang
     "cringe","based","raga","zio","pov") → 18-24.
   - **giovane-adulto** ("mutuo","primo lavoro","coinquilin","laurea","tesi") → 25-34.
   - **genitoriale/mid** ("figli","asilo","nido","pediatra","scuola dei bambini") → 35-44.
   - **senior** ("pensione","nipoti","previdenza","mutua","badante") → 55+.
   Le keyword sono IT (i dati sono italiani); ogni match è un voto pesato per la sua banda.

3. **Combinazione (voto pesato, no falsa precisione):** somma i pesi per banda (prior canale +
   keyword). Se il totale voti è 0 → `(None, 0.0)`. Altrimenti banda = argmax; **confidenza** =
   `winner_weight / total_weight`, clampata in [0.2, 0.9] e attenuata se l'unico segnale è il prior
   canale debole (conf base < 0.4 e nessuna keyword → conf = conf base). Trasparente: ogni stima è
   ricostruibile dai voti.

**Per-autore:** l'euristica si applica al **canale dominante** dell'autore (il più frequente tra
i suoi post) + al **testo aggregato** (concatenazione, cap ragionevole es. 5.000 char per non
gonfiare la memoria). Helper `estimate_age_for_author(rows) -> (band, conf)` che deriva
canale-dominante + testo-aggregato e chiama `estimate_age`.

## §3 — Job & trigger (riuso scheletro sentiment, worker deterministico)

Modulo nuovo `app/api/age.py` che riusa il pattern di `app/api/sentiment.py`:

- **`_target_filter(q, project_id)`**: righe candidate = `project_id` match, `author_handle`
  non-null, `estimated_age_band IS NULL`, `channel` ∈ social (NON news), `spam/is_duplicate` non
  True. → limita al **sottoinsieme social** (piccolo, veloce).
- **`_run_job(project_id)`** (worker **deterministico**, NIENTE LLM, NIENTE pre-flight 409):
  1. fetch delle righe target (`id, author_handle, channel, text`);
  2. **group by `author_handle`**; per autore `estimate_age_for_author` → (band, conf);
  3. `UPDATE` `estimated_age_band`+`age_confidence` su tutte le sue mention (a chunk);
  4. a fine job: clear cache pannelli + `rebuild_metrics_daily(force=True)` (come il sentiment,
     perché l'UPDATE è count-invariante).
  Progress `_JOBS[project_id] = {status,total,done}` (total = n. autori distinti target).
- **`POST /projects/{id}/age/estimate`** (202 `{total}`): `_require_project`, registra il job,
  `_spawn` thread, guardia "già in corso" (409), guardia `_spawn` fallito (500→status error).
  **NESSUN `resolve_default_model`** (non serve LLM).
- **`GET /projects/{id}/age/status`** (`{status,total,done}`).
- Seam testabili come sentiment: `_session_factory`, `_spawn` (inline nei test), `_JOBS`.

NB: singolo-pass sul sottoinsieme social (bounded). Se in futuro il social diventasse enorme, si
pagina per autore (fuori scope ora).

## §4 — Dashboard: pannello + etica

- **Backend:** `age_breakdown(rows)` puro in `insights.py` (mirror di `gender_breakdown`) +
  mirror SQL in `sql_summary.py` (GROUP BY su `estimated_age_band`; parità byte-identica):
  `{"items": [{"label": band, "volume": n}], "known": n_con_banda, "total": len(rows),
  "avg_confidence": media di age_confidence sui known}`. News/None esclusi dalle barre (come
  `(sconosciuto)` in gender).
- **Esposizione:** aggiunto a `sql_summary`/`sql_audience` (dove vivono gender/country breakdown).
- **Frontend:** nuovo pannello `dashboard/AgeBands.tsx` (barre per banda, ordinate) dietro
  `CoveragePanel` (gate 15% con `known/total`), con **copy etico esplicito**: *"Stima statistica
  del cluster in base a canale e linguaggio — non un dato certo della singola persona"* + confidenza
  media mostrata + InfoHint "?". Vicino a Geo/Demografia.
- **Trigger:** card `AgeEstimateCard.tsx` in sezione **Dati** (mirror di `SentimentEnrichCard`):
  bottone "Stima età autori (N)" + progress polling 2s + stati done/error. `fetchAgeStatus`/
  `startAgeEstimate` in `api.ts`.

## §5 — Testing

- **Unit motore** `test_age.py`: prior canale (tiktok→18-24, linkedin→35-44, web→None); segnali
  linguistici (pensione→55+, maturità→18-24, override del prior); combinazione voto (argmax +
  confidenza = winner/total); testo vuoto + canale news → None; canale ignoto → None;
  `estimate_age_for_author` (canale dominante + testo aggregato).
- **Parità breakdown** `age_breakdown` pura == SQL (smoke Postgres: GROUP BY su colonna piana).
- **Job** `test_age_api.py`: worker deterministico via `_spawn` inline; per-autore (2 post stesso
  autore → stessa banda); social-only (righe WEB non toccate → banda resta None); status endpoint;
  clear cache a fine job. NESSUN mock LLM (deterministico).
- **Backfill** idempotente (SQLite + smoke Postgres).
- Frontend: `startAgeEstimate`/`fetchAgeStatus` in `api.test.ts` (no component-test, no jsdom).

## §6 — Fuori scope (Fase 2 / futuro)

- **Funnel LLM** (affina i casi a bassa confidenza; LLM su alto-engagement/keyword-brand/campione).
- Tabella autore-level dedicata (ora denormalizzato su Mention, come gender).
- Uso di `interactions` come filtro di rilevanza (serve alla Fase 2).
- Inferenza cross-lingua (le keyword sono IT; canali funzionano cross-lingua).

## §7 — Costi & garanzie

- **Costo: zero** (nessun LLM/chiave/dipendenza). Deterministico e **spiegabile** (ogni stima
  ricostruibile dai voti). **Etica:** presentazione come cluster, mai singolo; coverage gate
  nasconde i dataset non rappresentativi; confidenza sempre visibile.
- Nessuna regressione ai consumer esistenti (colonne additive; breakdown nuovo, additivo agli
  output summary/audience). Parità pura==SQL testata; smoke Postgres.

## File toccati (indicativo)

- `app/models/mention.py` — 2 colonne.
- `app/metrics/age.py` — motore euristico puro (nuovo).
- `app/metrics/insights.py` — `age_breakdown` pura.
- `app/metrics/sql_summary.py` — mirror SQL + wiring in summary/audience.
- `app/api/age.py` — job + endpoint (nuovo).
- `app/migrations_support.py` — `backfill_estimated_age`.
- `alembic/versions/<rev>_estimated_age.py` — migrazione + backfill.
- `frontend/src/api.ts` — tipi + `startAgeEstimate`/`fetchAgeStatus` + campo breakdown.
- `frontend/src/components/data/AgeEstimateCard.tsx` — trigger (nuovo).
- `frontend/src/components/dashboard/AgeBands.tsx` — pannello (nuovo).
- test backend + frontend come da §5.
