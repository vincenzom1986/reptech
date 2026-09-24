# RepTech MVP — Ondata 1 (fondamenta + Home/Social/Enti) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** un progetto di tipo `reptech` in cui, caricati un Dizionario Enti e degli export, si
vedono enti vigilati, menzioni esplicite/implicite, sentiment a 5 classi, topic del Dizionario
Tematico e **interlocuzioni con tempi di prima risposta e reiterazioni**, nelle sezioni Home,
Social ed Enti (con scheda ente e lettura dei post), filtrabili come chiede il capitolato.

**Architecture:** modulo nello stesso repo. Codice puro condiviso in `backend/app/reptech/core/`
(spostato da `ml/reptech_ml`, che lo re-esporta). Nuove tabelle materializzate + job di
arricchimento sul pattern di `app/api/sentiment.py`. Aggregati SQL con post-processing in Python
(lezione del ledger: GROUP BY su colonna piana, smoke su Postgres). Frontend in
`components/reptech/` con i primitivi esistenti.

**Tech Stack:** FastAPI, SQLAlchemy 2.0, Alembic, Postgres/SQLite, LiteLLM; React + TS + Recharts + shadcn/ui; pytest, vitest.

Spec: `docs/superpowers/specs/2026-09-24-reptech-mvp-design.md`

## Global Constraints

- Branch `claude/relaxed-mendel-1myn3z`. Trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **research-insight invariato per i progetti `listening`**: nessun endpoint/pannello esistente
  cambia comportamento; i nuovi campi di ingest sono additivi (l'export guadagna colonne).
- Migrazioni **additive**, `down_revision` = head corrente (`o5e6f7a8b9c0`); alembic su DB vergine
  deve arrivare a head.
- **Ogni nuova tabella con FK a projects/mentions va in `delete_project_cascade`** (lezione @258645b)
  con test.
- Nessuna chiamata LLM reale nei test (Fake via DI). Nessuna nuova dipendenza backend.
- Test: `cd backend && pytest -q` (SQLite) **e** con `TEST_DATABASE_URL` su Postgres throwaway
  (mai il DB reale). Frontend: `npx vitest run` + `npm run build` (niente component-test: no jsdom).
- `ml/`: `cd ml && python -m pytest -q` deve restare verde dopo lo spostamento del core.
- Copy e commenti in italiano.

---

### Task 1: Core condiviso `app/reptech/core/` + shim in `ml/`

**Files:** Create `backend/app/reptech/__init__.py`, `backend/app/reptech/core/{__init__,labels,dictionaries,entities,topics_rules,llm_labeler}.py`; Modify `ml/reptech_ml/{labels,dictionaries,entities}.py`, `ml/reptech_ml/baselines/rules_topics.py`, `ml/reptech_ml/labeling/{prompts,distill}.py`, `ml/reptech_ml/guidelines.py`; Test `backend/tests/test_reptech_core.py`

- Spostare **senza modifiche di comportamento** `labels`, `dictionaries`, `entities`,
  `guidelines`, la logica di `RulesTopicBaseline.classify` (→ `topics_rules.classify_topic`) e
  prompt + `parse_response` del labeler (→ `llm_labeler`, con `LabelItem` indipendente da
  `CorpusRecord`: `(uid, source_type, text_masked)`).
- In `ml/` i moduli diventano shim: `from app.reptech.core.labels import *` (+ nomi privati usati
  dai test). La suite `ml/` resta **invariata e verde** = prova di equivalenza.
- `backend/tests/test_reptech_core.py`: smoke di import + 3 casi chiave (esplicita/implicita,
  coherent_score, classify_topic) per coprire il core anche dalla suite backend.
- [ ] test → spostamento → `ml` + `backend` verdi → commit `refactor(reptech): core puro condiviso in app/reptech/core, ml lo re-esporta`.

### Task 2: `projects.kind`

**Files:** Modify `backend/app/models/project.py`, `backend/app/schemas/project.py`, `backend/app/api/projects.py`; Create migrazione `p6f7a8b9c0d1_project_kind.py`; Test `backend/tests/test_reptech_projects.py`

- Colonna `kind: String(16), server_default "listening"`; `ProjectCreate.kind: Literal["listening","reptech"] = "listening"`; `ProjectOut.kind`.
- Test: default `listening`; crea `reptech`; valore non ammesso → 422; lista progetti include `kind`.
- [ ] RED → GREEN → alembic upgrade su SQLite vuoto → commit `feat(reptech): tipo di progetto listening|reptech`.

### Task 3: Nuovi campi di ingest (`parent_external_id`, `thread_id`, `title`)

**Files:** Modify `backend/app/ingest/normalize.py` (FIELD_TYPES), `backend/app/ingest/mapping.py` (FIELD_ALIASES), `backend/app/models/mention.py`; migrazione `q7…_thread_fields.py`; Test `backend/tests/test_ingest_thread_fields.py`

- Alias: `parent_external_id` ← {"parent id", "parent post id", "in reply to", "in reply to id", "reply to", "parent tweet id", "parentid"}; `thread_id` ← {"thread id", "thread", "conversation id", "conversationid", "thread entry id"}; `title` ← {"title", "titolo", "headline", "article title"}. Verificare con `_heuristic_match` che nessun alias esistente collida (guardia fuzzy <5 char già presente) — test che mappa header reali BW/Sprinklr.
- Test: mapping → normalize → confirm su CSV di fixture popola le 3 colonne; export CSV contiene le nuove colonne; progetto listening senza queste colonne invariato.
- [ ] commit `feat(ingest): campi thread (parent/thread id) e titolo per RepTech`.

### Task 4: Tabelle RepTech + cascade

**Files:** Create `backend/app/models/reptech.py` (DictionaryUpload, SupervisedEntity, EntityStats, MentionEntity, MentionEnrichment, Interlocution), migrazione `r8…_reptech_tables.py`; Modify `backend/app/models/__init__.py`, `backend/app/api/projects.py` (`delete_project_cascade`); Test `backend/tests/test_reptech_models.py`

- Schema come da spec §1. Indici: `mention_entity(project_id, entity_key)`, `mention_entity(mention_id)`, `mention_enrichment(project_id, is_interlocution)`, `interlocution(project_id, entity_key, opened_at)`. UNIQUE `(mention_id, entity_key)` su mention_entity. FK `mention_id` ON DELETE CASCADE (come mention_theme).
- `delete_project_cascade`: cancellare nell'ordine interlocution → mention_enrichment → mention_entity → entity_stats → supervised_entity → dictionary_upload **prima** di Mention.
- Test: create_all; DELETE progetto reptech popolato → 204 e zero righe residue (su Postgres le FK sono reali: smoke).
- [ ] commit `feat(reptech): tabelle dizionari, enti, arricchimento, interlocuzioni`.

### Task 5: Dizionari — validità mensile e versioni

**Files:** Create `backend/app/reptech/dictionaries_store.py`; Test `backend/tests/test_reptech_dictionaries.py`

```python
def effective_from(uploaded_at: datetime) -> date:
    """RF-WEB-INTER-OBB-004: entro il giorno 10 → 1° del mese successivo, dopo → 1° del mese seguente."""
    y, m = uploaded_at.year, uploaded_at.month
    step = 1 if uploaded_at.day <= 10 else 2
    m += step
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    return date(y, m, 1)

def can_delete(upload, now) -> bool       # solo entro il 10 del mese di caricamento e se effective_from > now.date()
def store_upload(db, project_id, kind, filename, content: bytes, note, user_id, *, apply_now=False) -> DictionaryUpload
    # valida con core.dictionaries (load_* da bytes); errori → stato "invalid" + errori, niente righe entità
    # enti validi → righe supervised_entity (+ entity_stats dall'anno di riferimento, se presenti)
    # apply_now (solo demo, Supervisor) → effective_from = 1° del mese corrente
def active_upload(db, project_id, kind, on: date) -> DictionaryUpload | None   # ultima valida con effective_from <= on
```

- Test tabellari su `effective_from` (1, 10, 11, 31 del mese; dicembre → gennaio anno dopo; 11 dicembre → febbraio), `can_delete`, JSON invalido → stato invalid con errori leggibili, `active_upload` per date diverse (due versioni in mesi diversi).
- [ ] commit `feat(reptech): dizionari versionati con regola del giorno 10`.

### Task 6: API dizionari (minimale per l'ondata 1)

**Files:** Create `backend/app/api/reptech.py` (router `/projects/{id}/reptech`), Modify `backend/app/main.py`; Test `backend/tests/test_reptech_dictionaries_api.py`

- `POST dictionaries` (multipart: kind, file, note≤200, `apply_now` bool) — **Supervisor** (`require_role("admin")`); `GET dictionaries?kind=` (log: data/ora, utente, nome file, note, stato, effective_from, can_delete); `GET dictionaries/{uid}/file` (download); `DELETE dictionaries/{uid}` (403/409 se non consentito). Progetto non reptech → 409. Cross-org → 404 (`_require_project`).
- Test: ruoli (member 403 su upload, 200 su list), note >200 → 422, regola cestino, cross-org 404, trigger del job di arricchimento a upload valido (seam `_spawn` patchato).
- [ ] commit `feat(reptech): API caricamento dizionari (log, download, cestino)`.

### Task 7: Arricchimento A — enti, fonte, ruolo autore

**Files:** Create `backend/app/reptech/enrich.py`; Test `backend/tests/test_reptech_enrich_entities.py`

```python
@dataclass
class EntityResult:
    hits: list[EntityHit]; target: str | None; kind: str | None
    source_type: str          # post | news (channel in NEWS_CHANNELS)
    author_role: str          # ente | utente
    author_entity: str | None # ente autore, se author_role == "ente"
    is_private_user: bool

def classify_entities(row: dict, matcher: EntityMatcher, handle_to_entity: dict[str, str]) -> EntityResult
def run_entities(db, project_id) -> int
    # per ogni mention: versione del Dizionario Enti in vigore a published_at; scrive mention_entity
    # (tutte le hit, is_target sul target) e mention_enrichment.{source_type, author_role, is_private_user}
    # idempotente (delete+insert per mention_id), batch 1000, solo testo/handle/channel/published_at
```

- Test: post dell'ente (handle nel dizionario) → author_role ente e non conta come utente; utente con @handle → explicit; notizia → news; versione del dizionario scelta per data (un ente presente solo nella versione nuova non viene riconosciuto nei post vecchi).
- [ ] commit `feat(reptech): arricchimento enti, fonte e ruolo autore`.

### Task 8: Arricchimento B — sentiment 5 classi, topic, interlocuzione

**Files:** Create `backend/app/reptech/classifier.py`; Test `backend/tests/test_reptech_classifier.py`

```python
class ReptechClassifier(Protocol):
    version: str
    def classify(self, items: list[LabelItem], topics: list[Topic], *, db=None, org_id=None) -> list[Label | None]: ...

class LiteLLMReptechClassifier:   # core.llm_labeler: stesso prompt/parser della distillazione e delle linee guida
class FakeReptechClassifier:      # deterministico per i test
def get_reptech_classifier() -> ReptechClassifier   # DI (override nei test)

def run_classification(db, project_id, classifier, *, org_id) -> dict
    # righe con mention_entity target e mention_enrichment.sentiment_class NULL; batch 20 su text mascherato
    # (EntityMatcher.mask) → sentiment_class + coherent_score(class, CLASS_VALUES, source_type),
    # is_interlocution (solo post di utente), topic: classify_topic (regole, evidenze keyword) come
    # primario; se l'LLM propone topic del dizionario diversi si salvano come secondari
    # model_versions = {"sentiment": classifier.version, "topic_rules": "rules@<upload_id>"}
    # batch fallito → contato e saltato (ritentabile al prossimo run), come il job sentiment
```

- Pre-flight `resolve_default_model` → 409 se l'org non ha chiavi (come sentiment).
- Test: Fake → classi/score coerenti (score 2 decimali post, 1 news), interlocuzione solo per post di utenti, topic con evidenza, batch fallito ritentato, testo mascherato (nessun nome ente nei messaggi inviati).
- [ ] commit `feat(reptech): classificazione sentiment 5 classi, topic dizionario, interlocuzione`.

### Task 9: Arricchimento C — risposte e reiterazioni

**Files:** Create `backend/app/reptech/interlocutions.py`; Test `backend/tests/test_reptech_interlocutions.py`

```python
RESPONSE_WINDOW = timedelta(days=7)
REITERATION_WINDOW = timedelta(days=7)

def match_responses(interlocutions: list[dict], entity_posts: list[dict]) -> dict[int, tuple[int, str]]
    # interlocution: {id, external_id, thread_id, entity_key, author_handle, channel, published_at}
    # entity_post:   {id, parent_external_id, thread_id, entity_key, channel, published_at, mentions:set[str]}
    # 1) metadati: entity_post.entity_key == il.entity_key e (parent_external_id == il.external_id o
    #    (thread_id condiviso e published_at > il.published_at)) → il più vicino nel tempo
    # 2) euristica: stesso ente, stesso canale, "@"+autore in mentions, 0 < Δt <= 7 gg → il più vicino
    # una risposta non viene assegnata a due interlocuzioni dello stesso utente (vince la più recente precedente)
    # ritorna {interlocution_id: (response_mention_id, "metadata"|"heuristic")}

def find_reiterations(interlocutions: list[dict]) -> dict[int, int]
    # stesso author (pseudonimo/handle normalizzato) + stesso entity_key + stesso topic primario,
    # riapertura entro 7 gg dalla precedente → {id: id_precedente} (catena: ognuna punta alla precedente)

def run_interlocutions(db, project_id) -> int   # ricostruisce la tabella interlocution del progetto (idempotente)
```

- Test puri tabellari: metadati > euristica; fuori finestra → nessuna risposta; risposta prima del post → ignorata; canale diverso → ignorata; due utenti con la stessa risposta ambigua; reiterazione a 6 giorni sì / 8 giorni no / topic diverso no; catena di 3 reiterazioni.
- [ ] commit `feat(reptech): abbinamento risposte dell'ente e reiterazioni`.

### Task 10: Job di arricchimento

**Files:** Modify `backend/app/api/reptech.py`, `backend/app/api/ingest.py`; Test `backend/tests/test_reptech_job.py`

- `POST reptech/enrich` (202 {total}) + `GET reptech/enrich/status` ({status, stage, total, done, failed}) sul pattern `sentiment.py` (`_JOBS`, `_spawn`, `_SESSION_FACTORY`), stadi: entities → classification → interlocutions; clear cache pannelli a fine job.
- Trigger automatico: confirm di ingest su progetto `reptech` e upload di dizionario valido.
- Test: job inline end-to-end su fixture (dizionario + 30 post sintetici con thread) → tabelle popolate; 409 senza chiavi LLM; progetto listening → 409 e nessun trigger all'ingest.
- [ ] commit `feat(reptech): job di arricchimento a stadi con trigger su ingest e dizionari`.

### Task 11: Filtri e aggregati Home/Social/Enti

**Files:** Create `backend/app/reptech/analytics.py`; Test `backend/tests/test_reptech_analytics.py`

```python
@dataclass(frozen=True)
class ReptechFilters:
    period: str | None        # "2026-05" (mese) | "2026" (anno) | None
    entities: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    sentiments: tuple[str, ...] = ()
    score_min: float | None = None
    score_max: float | None = None
    channels: tuple[str, ...] = ()
    langs: tuple[str, ...] = ()

def base_query(db, project_id, f: ReptechFilters)   # join mention ⋈ enrichment ⋈ mention_entity(target); spam/dup esclusi
def home(db, pid, f) -> dict      # HOME-001..005: totali post utenti / interlocuzioni / articoli; top enti per volume e per % negativi;
                                  # esplicite vs senza risposta vs reclami (entity_stats) vs % negative; top topic di tutela
def social(db, pid, f) -> dict    # SOC-001..009: serie mensile esplicite/implicite; % implicite; ripartizione topic×sentiment;
                                  # repost(shares)/like: totale, media per post, media mensile; post degli enti (verso utenti, %),
                                  # interlocuzioni (serie, esplicite/implicite, reiterazioni ass./%), % con risposta, tempo medio
def entities(db, pid, f) -> list  # lista enti: post, interlocuzioni, % negativi, articoli; ordinabile
```

- Aggregazioni: somme per quantità, **medie per score** (GEN-OBB-002); GROUP BY su colonne piane + ordinamento/arrotondamento in Python (lezione Postgres).
- Test su fixture deterministica con valori calcolati a mano per ogni blocco; filtri combinati; mese vs anno; smoke Postgres obbligatorio.
- [ ] commit `feat(reptech): aggregati Home, Social ed Enti con filtri del capitolato`.

### Task 12: Endpoint lettura

**Files:** Modify `backend/app/api/reptech.py`; Test `backend/tests/test_reptech_api.py`

- `GET reptech/home|social|entities|entities/{key}|filters-meta|mentions` (query string → `ReptechFilters`, validazione 422); `entities/{key}` = home+social filtrati sull'ente + anagrafica/statistiche; `mentions` paginato con `X-Total-Count`, testo completo, link, ente/tipo menzione, sentiment, topic ed evidenze, risposta abbinata; cache pannelli (`_panel_cache_key` con endpoint "reptech-*").
- Test: cross-org 404, progetto listening 409, cache hit invariata, paginazione.
- [ ] commit `feat(reptech): endpoint Home, Social, Enti, scheda ente e lettura post`.

### Task 13: Frontend RepTech (Home, Social, Enti, scheda, lettura)

**Files:** Modify `frontend/src/components/layout/{Sidebar,ProjectSwitcher}.tsx`, `frontend/src/App.tsx`, `frontend/src/lib/api.ts`; Create `frontend/src/components/reptech/{ReptechFilters,Home,Social,Entities,EntityCard,MentionReader,DictionaryUploadCard}.tsx`, `frontend/src/lib/reptechFormat.ts` (+ test)

- Creazione progetto con scelta tipo; Sidebar per `kind=reptech`: Home, Social, Enti, Dati (+ upload Dizionario Enti per Supervisor, card minimale) e Impostazioni.
- Filtri: periodo mese/anno, enti/categorie (multi), topic, sentiment (classi + range score), fonte, lingua; click sui grafici imposta il filtro corrispondente.
- Grafici con tooltip valori; KPI; tabelle enti con link alla scheda; lettore post/interlocuzioni (testo completo, fonte/link, risposta dell'ente e tempo).
- Test vitest solo su funzioni pure (`reptechFormat`: durata risposta "3 h 20 min", percentuali, etichette classi) + `api.ts` (query string dei filtri); `npm run build`.
- [ ] commit `feat(reptech-ui): sezioni Home, Social, Enti con filtri e lettura post`.

### Task 14: Smoke e chiusura ondata

- [ ] Dataset dimostrativo: `ml/reptech_ml/synthetic.py` esteso con thread (risposte dell'ente con parent id ed euristiche) → progetto reptech locale; poi **dataset reale** di banche appena disponibile (N4).
- [ ] Suite backend SQLite + Postgres throwaway; alembic su DB vergine → head; `ml` verde; vitest + build.
- [ ] Verifica che un progetto `listening` esistente risponda byte-identico su summary/overview (confronto prima/dopo).
- [ ] Misura tempi Home/Social su dataset grande (target 5 s / 10 s).
- [ ] Review finale whole-branch; aggiornare `CLAUDE.md`.

## Dipendenze

```
T1 ─┬─ T5 ─ T6 ─┐
T2 ─┤           ├─ T10 ─ T11 ─ T12 ─ T13 ─ T14
T3 ─┤  T7 ─ T8 ─┤
T4 ─┘       T9 ─┘
```
