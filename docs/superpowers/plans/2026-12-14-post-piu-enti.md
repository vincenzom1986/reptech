# Contenuto che nomina più enti (I4 + I16): piano di realizzazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Obiettivo:** la coppia contenuto + ente diventa l'unità di valutazione. Ogni ente nominato in un contenuto di un utente ha giudizio, score, argomenti, tono e interlocuzione propri.

**Architettura:** i campi di valutazione si aggiungono a `mention_entity`. `mention_enrichment` ne conserva una copia per l'ente principale. Le interlocuzioni diventano per (contenuto, ente). La lettura (`analytics.fetch_rows`) restituisce una riga per coppia. Le regole di conteggio sono quelle del progetto (D1–D16).

**Progetto:** `docs/superpowers/specs/2026-12-14-post-piu-enti-design.md`. Le decisioni D1–D16 sono vincolanti e il piano le cita per numero.

**Tecnologie:** Python 3.12, FastAPI, SQLAlchemy, Alembic, pytest; React + TypeScript, vitest.

**Nota sul piano:** il cambio attraversa codice esistente lungo e già coperto da prove. Per questo ogni task fissa il contratto (comportamento, firme, prove con i loro valori attesi) e non il testo completo del codice: chi realizza il task legge i file indicati prima di cambiarli.

## Regole per chi esegue

- Worktree `/Users/emilianonarducci/.config/superpowers/worktrees/reptech/post-piu-enti`, ramo `feat/post-piu-enti`. Non fare push né merge e non toccare altri worktree.
- Prove (da `backend/`): `../.venv/bin/python -m pytest -o addopts="" -q -p no:warnings <percorsi>`. Il venv è un collegamento: non installare pacchetti.
- Frontend (da `frontend/`): `npx vitest run <file>`, `npx tsc --noEmit -p .`.
- Prima la prova che fallisce, poi il codice (TDD). A fine task: prove del task, prove dei moduli toccati e commit con la riga finale `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Una prova esistente che cambia valore atteso solo per effetto voluto di D1–D16 si aggiorna, scrivendo nel commit quale decisione lo causa. Qualunque altro cambio di numero è un difetto.
- Nessuna chiamata a modelli esterni: le prove usano il classificatore lessicale o classificatori di prova.

## Struttura dei file

| File | Ruolo |
|---|---|
| `backend/app/reptech/pairs.py` (nuovo) | `EVAL_FIELDS`, `copy_eval`, `row_key`, `distinct_contents` |
| `backend/app/models/reptech.py` | colonne di valutazione su `MentionEntity`; vincolo unico di `Interlocution` |
| `backend/alembic/versions/f8a9b0c1d2e3_mention_entity_evaluation.py` (nuovo) | migrazione |
| `backend/app/reptech/enrich.py` | upsert delle coppie, copia al cambio dell'ente principale |
| `backend/app/reptech/classifier.py` | classificazione per coppia, regole degli argomenti e tono per coppia |
| `backend/app/reptech/registry.py` | `activate` (D14) |
| `backend/app/reptech/interlocutions.py` | interlocuzioni per coppia |
| `backend/app/reptech/params.py` | motivo `valutazioni` |
| `backend/app/reptech/analytics.py` | `fetch_rows` per coppia e consumatori |
| `backend/app/reptech/indicators.py`, `annual.py`, `reports.py`, `backend/app/api/reptech.py` | consumatori |
| `backend/tests/conformita/scenari.py`, `ricalcolo.py`, prove `test_rf_*` | conformità |
| `frontend/src/api.ts`, `frontend/src/…/MentionReader.tsx` | lettore |
| `docs/reptech/servizio.md`, `backend/app/service/manuals/user.md`, `backend/app/help/defaults.py` | guide |

---

### Task 1: Modulo `pairs`, schema e migrazione

**File:** creare `backend/app/reptech/pairs.py` e `backend/alembic/versions/f8a9b0c1d2e3_mention_entity_evaluation.py`; modificare `backend/app/models/reptech.py`; prove in `backend/tests/test_reptech_pairs.py` (nuovo) e `backend/tests/test_migration.py`.

- [ ] **Passo 1: prove che falliscono.**
  - `test_reptech_pairs.py`:
    - `EVAL_FIELDS` è la tupla del progetto (15 nomi, nell'ordine del progetto);
    - `copy_eval(src, dst)` copia tutti i campi (anche i `None`) e non altri;
    - `row_key(r)` vale `(r.id, r.target_entity)`;
    - `distinct_contents([coppia non principale id 1, coppia principale id 1, riga id 2])` dà 2 righe, e per l'id 1 quella con `is_primary` vero; l'ordine segue la prima comparsa dell'id.
  - `test_migration.py`, `test_mention_entity_evaluation_migration`, sul modello di `test_language_origin_migration_marks_existing_languages_as_source`:
    - tabelle minime `mention_enrichment` (`mention_id`, `target_entity` e i 15 campi), `mention_entity` (`id`, `project_id`, `mention_id`, `entity_key`, `is_target`) e `interlocution` (`id`, `mention_id` UNIQUE, `entity_key`);
    - contenuto 1 con target `a`, `sentiment_class='negativo'`, `sentiment_score=-0.5`, `topics='["conti"]'`, coppie `a` (principale) e `b`;
    - dopo `upgrade()`: la coppia `a` ha i valori copiati, la coppia `b` ha tutti i campi vuoti, ed è possibile inserire due interlocuzioni con `mention_id=1` e enti `a` e `b`; un duplicato (`1`, `a`) fallisce con `IntegrityError`;
    - dopo `downgrade()`: resta solo l'interlocuzione dell'ente principale, le colonne non ci sono più e il vincolo su `mention_id` è tornato;
    - `mod.down_revision == "e7f8a9b0c1d2"`.
- [ ] **Passo 2:** verificare che le prove falliscano.
- [ ] **Passo 3: realizzazione.**
  - `pairs.py` con le quattro funzioni e una docstring che cita D1, D2 e D8.
  - Colonne su `MentionEntity`, con gli stessi tipi di `MentionEnrichment`, e l'indice `ix_mention_entity_project_classified`.
  - `Interlocution.mention_id` perde `unique=True`; in `__table_args__` entra `UniqueConstraint("mention_id", "entity_key", name="uq_interlocution_mention_entity")`.
  - La migrazione segue il progetto, sezione «Modello dei dati». Con `batch_alter_table("interlocution", recreate="auto")` toglie il vincolo su `mention_id`: su Postgres il nome è `interlocution_mention_id_key`, su SQLite serve `naming_convention` o `reflect_args` per ricrearlo. Mette il vincolo nuovo. Copia con `UPDATE mention_entity SET campo = (SELECT e.campo FROM mention_enrichment e WHERE e.mention_id = mention_entity.mention_id AND e.target_entity = mention_entity.entity_key) WHERE is_target`.
- [ ] **Passo 4:** far passare le prove nuove e poi `tests/test_migration.py tests/test_reptech_models.py`. Se `test_reptech_models` controllava l'unicità su `mention_id`, va aggiornato per D3.
- [ ] **Passo 5:** commit `feat(reptech): valutazione per coppia contenuto-ente nello schema (I4, D1-D4)`.

### Task 2: Stadio degli enti con upsert delle coppie

**File:** `backend/app/reptech/enrich.py` (`run_entities`, `_RESET_ON_TARGET_CHANGE`); prove in `backend/tests/test_reptech_enrich_entities.py`.

- [ ] **Passo 1: prove che falliscono.**
  - **Ricalcolo che conserva la valutazione.** Un contenuto di un utente nomina `@a` e `@b`. Dopo `run_entities` si scrivono a mano valori sulla coppia `b` (`sentiment_class='negativo'`, `classified_at`). Dopo un secondo `run_entities` la coppia `b` ha ancora quei valori e lo stesso `id`.
  - **Ente non più nominato.** Si cambia il testo così che non nomini più `b`, si ripete `run_entities` e la coppia `b` sparisce.
  - **D13.** La versione 1 del Dizionario Enti contiene solo `a` (principale `a`). La versione 2, valida da una data precedente al contenuto, contiene `b` con account citato prima di `a`, quindi il nuovo principale è `b`. Prima del secondo `run_entities` la coppia `b` ha una valutazione. Dopo, `mention_enrichment` ha `target_entity='b'` e i campi di valutazione della coppia `b`. Se la coppia `b` non ha valutazione, il contenuto ha i campi vuoti, come oggi.
  - **Post di un ente.** Le coppie degli enti nominati si creano come oggi. Nessun cambio voluto: è una prova di regressione per D6.
- [ ] **Passo 2:** verificare che falliscano.
- [ ] **Passo 3: realizzazione.**
  - In `flush`, al posto del `delete`: si leggono le coppie esistenti dei contenuti del blocco come `{(mention_id, entity_key): riga}`, si aggiornano o si creano quelle dei `res.hits`, si cancellano le restanti.
  - Al cambio di `target_entity`, `copy_eval(coppia del nuovo principale, enr)`, oppure tutti i campi a `None` se manca. Va fatto dopo aver aggiornato le coppie.
  - `_RESET_ON_TARGET_CHANGE` si toglie se non serve più: vanno verificati gli altri usi con grep.
- [ ] **Passo 4:** far passare le prove del file, poi `tests/test_reptech_*entities* tests/test_reptech_enrich*.py tests/conformita`.
- [ ] **Passo 5:** commit `feat(reptech): stadio degli enti conserva le valutazioni per coppia (I4, D13)`.

### Task 3: Classificazione per coppia e registro

**File:** `backend/app/reptech/classifier.py` (`_eligible`, `_with_content`, `_classify_chunk`, `run_classification`, `apply_topic_rules`, `apply_tone`, `_assign_topics`); `backend/app/reptech/registry.py` (`activate`); prove in `backend/tests/test_reptech_classifier.py`, `test_reptech_tone.py` e `test_reptech_registry.py`.

- [ ] **Passo 1: prove che falliscono.**
  - **Valutazione per ente.** Il classificatore di prova restituisce `negativo` se il testo mascherato contiene il segnaposto subito prima di «non funziona», altrimenti `positivo`. Va letto in `classifier.py` come `mask` rappresenta l'ente bersaglio e gli altri enti. Testo «@a ottima, @b non funziona». Dopo `run_classification`: coppia `a` `positivo`, coppia `b` `negativo`, contenuto (principale `a`) `positivo`. `MentionPrediction` esiste solo per il contenuto, con `positivo`.
  - **Incrementale.** Un secondo `run_classification` non chiama il classificatore (contatore delle chiamate = 0).
  - **Dopo la migrazione.** Contenuto e coppia principale già classificati, coppia `b` vuota. `run_classification` classifica solo la coppia `b`: `stats["done"] == 1` e `job["total"] == 1`.
  - **D6.** Un post di un ente che nomina `b` non genera chiamate.
  - **Argomenti e tono per coppia.** `apply_topic_rules` e `apply_tone` aggiornano anche le coppie non principali, con il testo mascherato verso il loro ente, e copiano sul contenuto solo la coppia principale.
  - **D14 (`registry.activate`).** Attivando un secondo modello: contenuto e coppia principale prendono le predizioni del modello, la coppia `b` torna con tutti i campi vuoti (`classified_at` vuoto).
- [ ] **Passo 2:** verificare che falliscano.
- [ ] **Passo 3: realizzazione.**
  - I candidati diventano `(MentionEntity, MentionEnrichment, testo, data, titolo)`, con il filtro di oggi più `MentionEntity.classified_at.is_(None)`, ordinati per `MentionEntity.id`.
  - `LabelItem` ha come uid l'id della coppia.
  - L'esito si scrive sulla coppia. Se la coppia è principale (`is_target` vero ed `entity_key == enr.target_entity`): `copy_eval(coppia, enr)` e predizione.
  - `_upsert_predictions` riceve solo le coppie principali.
  - `classify_into_predictions` non cambia.
- [ ] **Passo 4:** far passare le prove dei tre file e poi `tests/test_reptech_*.py`. Per ogni altra prova che cambia, scrivere la causa nel commit.
- [ ] **Passo 5:** commit `feat(reptech): classificazione per coppia contenuto-ente (I4, D1, D2, D14)`.

### Task 4: Interlocuzioni per coppia

**File:** `backend/app/reptech/interlocutions.py` (`run_interlocutions`, `detect_outcomes` e, se servono, `match_responses` e `find_reiterations`); prove in `backend/tests/test_reptech_interlocutions.py`.

- [ ] **Passo 1: prove che falliscono.**
  - **Due interlocuzioni.** Il post dell'utente nomina `@a` e `@b`; entrambe le coppie hanno `is_interlocution` vero. Ci sono una risposta di `b` (account di `b`, figlia del post) e nessuna di `a`. Si ottengono due righe `Interlocution` con lo stesso `mention_id`: quella di `b` ha `response_mention_id` e `match_method='metadata'`, quella di `a` nessuna risposta.
  - **D9.** Il post successivo dell'utente nomina solo `b`, sullo stesso canale e argomento, con giudizio della coppia `b` `positivo`: dà esito positivo a `b` e nessun collegamento ad `a` attraverso questa regola.
  - **D5.** Una coppia non valutata (`is_interlocution` vuoto) non genera interlocuzioni.
  - **Regressione.** Con un solo ente per testo tutte le prove esistenti del file passano senza modifiche.
- [ ] **Passo 2:** verificare che falliscano.
- [ ] **Passo 3: realizzazione.**
  - I candidati si leggono da `MentionEntity` unita a `MentionEnrichment` e `Mention`, con `MentionEntity.is_interlocution` vero e i filtri di oggi.
  - `il["id"]` diventa l'id della coppia e si aggiunge `il["mention_id"]`. Tutti i confronti con id di post (`u["id"] == il["id"]`, abbinamento delle risposte, reiterazioni, argomenti, `refs`) usano `mention_id`.
  - `ups` porta, per ogni post successivo, `{ente: (giudizio, argomento)}` dalle sue coppie, più il giudizio del contenuto.
  - Si scrive una riga per coppia, e `reiteration_of` punta alla riga della coppia precedente.
- [ ] **Passo 4:** far passare `tests/test_reptech_interlocutions.py` e poi `tests/conformita`.
- [ ] **Passo 5:** commit `feat(reptech): interlocuzioni per coppia contenuto-ente (I4, D3, D9)`.

### Task 5: Motivo di ricalcolo «valutazioni»

**File:** `backend/app/reptech/params.py` (`PENDING_REASONS`, `pending_reasons`, `pending_out`, `pending_text`); prove in `backend/tests/test_reptech_params.py`.

- [ ] **Passo 1: prove che falliscono.**
  - Progetto con contenuto classificato e coppia `b` vuota: `pending_reasons` contiene `valutazioni` e `pending_out` ha l'etichetta «1 valutazioni per ente da fare». Con 1 si scrive «1 valutazione per ente da fare», con N > 1 «N valutazioni per ente da fare».
  - Contenuto mai classificato: nessun motivo `valutazioni`.
  - Dopo `run_classification`: il motivo sparisce.
- [ ] **Passo 2:** verificare che falliscano.
- [ ] **Passo 3: realizzazione.** Nuova funzione `pending_evaluations(db, project_id) -> int`, con il conteggio del progetto (sezione «Motore»). La chiave `valutazioni` va in coda all'ordine. L'etichetta con il numero si compone in `pending_out` e `pending_text`.
- [ ] **Passo 4:** `tests/test_reptech_params.py tests/test_reptech_api.py`.
- [ ] **Passo 5:** commit `feat(reptech): stato del progetto con le valutazioni per ente da fare (I23, D5)`.

### Task 6: Lettura per coppia in `analytics`

**File:** `backend/app/reptech/analytics.py`; prove in `backend/tests/test_reptech_analytics.py`, `test_reptech_social_indicators.py` e `test_reptech_news.py`.

- [ ] **Passo 1: prove che falliscono, su un progetto «due enti» costruito nel test.**
  - **Contenuto.** Utente `u1` scrive «@a ottima, @b non funziona»: coppia `a` positivo +0.6, coppia `b` negativo −0.6, `b` interlocuzione con risposta di `b`. Utente `u2` scrive un post solo su `a`, neutro. `a` pubblica un post che nomina `b`.
  - **`fetch_rows`.** 4 righe: (1, a, principale), (1, b), (2, a), post di `a`. Il post di `a` non compare con `target_entity='b'` (D6).
  - **Vista dell'ente `b`** (`social` con filtro `b`): 1 post, giudizio negativo 1, 1 interlocuzione con risposta.
  - **Riga di sistema / `home` senza filtri.** Post degli utenti contati come contenuti = 2, utenti distinti = 2, valutazioni = 3, score medio sulle 3 valutazioni.
  - **D5.** Se la coppia `b` non è valutata, `fetch_rows` restituisce 3 righe e i numeri sono quelli di un solo ente.
  - **D12.** «Utenti verso più enti» conta `u1`.
  - **Con `f.model` impostato.** Una riga per contenuto, solo l'ente principale.
  - **News (I16).** Un articolo che nomina `a` e `b` conta per entrambi gli enti e una volta sola negli articoli del sistema.
- [ ] **Passo 2:** verificare che falliscano.
- [ ] **Passo 3: realizzazione.**
  - `fetch_rows`: con `f.model` la query resta quella di oggi, con `is_primary` vero (letterale). Senza `f.model`, unione di due query con le stesse colonne:
    - (a) coppie: `MentionEntity` ⋈ `MentionEnrichment` ⋈ `Mention`, con `author_role='utente'` e `(is_target AND entity_key = target_entity) OR classified_at IS NOT NULL`; `target_entity` = `MentionEntity.entity_key`, `mention_kind` = `MentionEntity.kind`, valutazione dalla coppia, `is_primary` dall'espressione;
    - (b) post degli enti come oggi (`author_role='ente'`).
  - Filtri come oggi, applicati alle colonne della riga.
  - Poi tutti i consumatori del file passano a `row_key` e `distinct_contents` secondo D8: `social`, `home`, `entities_table`, `comparison`, `topic_detail`, `filters_meta`, `_authors`, `fetch_interlocutions` (chiave (mention_id, entity_key)), `entity_replies_to_private`, `positive_after_reiteration` (restituisce chiavi (mention_id, entity_key)). Le serie mensili: volumi per contenuto, giudizi e interlocuzioni per valutazione.
- [ ] **Passo 4:** far passare le tre prove e poi l'intera `tests/`. Prove di altri moduli che falliscono perché usano ancora `r.id` come chiave si sistemano nel Task 7. Elencarle nel rapporto.
- [ ] **Passo 5:** commit `feat(reptech): indicatori per coppia contenuto-ente (I4, I16, D5-D8, D12)`.

### Task 7: Altri consumatori — file degli indicatori, vista annuale, report, API

**File:** `backend/app/reptech/indicators.py`, `annual.py`, `reports.py`, `backend/app/api/reptech.py` (`_load`, `reptech_mentions`); prove in `backend/tests/test_reptech_indicators*.py`, `test_reptech_annual.py`, `test_reptech_reports.py`, `test_reptech_api.py`, `test_reptech_news_api.py` e `test_reptech_job.py`.

- [ ] **Passo 1: prove che falliscono, sullo stesso progetto «due enti» del Task 6** (portarlo in una fixture condivisa in `backend/tests/conftest.py` o in un modulo d'appoggio).
  - **File degli indicatori.** Riga di `b` con 1 post e giudizio negativo. Riga di sistema con post = contenuti (2) e interlocuzioni = 1.
  - **Vista annuale.** Totali dell'anno per contenuto, ottili e mediane per ente sulle coppie.
  - **Report.** Stessi numeri del file.
  - **`GET …/mentions`.** Senza filtro: 2 voci (contenuti degli utenti) più il post dell'ente, come oggi. `X-Total-Count` conta i contenuti. La voce 1 ha `evaluations` con `a` per prima (principale) e `b`. Con filtro `entity=b`: 1 voce, `b` per prima. Con `sentiment=negativo`: la voce 1 c'è (D11).
- [ ] **Passo 2:** verificare che falliscano.
- [ ] **Passo 3: realizzazione** secondo D8 e D11. In `reptech_mentions` la paginazione è sui contenuti distinti: prima si ricavano gli id ordinati e paginati, poi si caricano le valutazioni di quegli id.
- [ ] **Passo 4:** far passare l'intera `tests/`.
- [ ] **Passo 5:** commit `feat(reptech): file, vista annuale, report e lettore per coppia contenuto-ente (I4, D8, D11)`.

### Task 8: Conformità e secondo calcolo indipendente

**File:** `backend/tests/conformita/scenari.py` (`progetto_due_enti`), `ricalcolo.py` (per coppia), nuove `backend/tests/conformita/test_ricalcolo_due_enti.py` e `test_rf_social_011_due_enti.py`, aggiornamenti di `test_rf_social_011.py`, `test_rf_social_012.py`, `test_rf_news_002.py`, `test_rf_news_006.py` e `tracciabilita.py`.

- [ ] **Passo 1.** `progetto_due_enti(db, org_id)` costruisce, con le funzioni pubbliche del motore (caricamento del Dizionario Enti, mention, `run_pipeline` con classificatore di prova), lo scenario del progetto (sezione «Prove»), con un articolo a due enti.
- [ ] **Passo 2.** `ricalcolo.py` ricalcola, usando solo `app.models` e la libreria standard, le valutazioni per coppia, le regole di D5, D6, D8 e D9 e le stesse grandezze che confronta oggi. `test_ricalcolo_due_enti.py` confronta motore e ricalcolo sullo scenario. Le prove `test_ricalcolo_*` esistenti devono restare verdi.
- [ ] **Passo 3.** Prove di conformità per RF-SOCIAL-OBB-011/012 (dimensione ente per ogni ente nominato) e RF-NEWS-OBB-002/006 (articolo a due enti), con la docstring che cita I4, I16 e D-numero. Le prove che descrivevano il comportamento a un ente («nella consegna 2 le prove descrivono il comportamento attuale») vanno aggiornate.
- [ ] **Passo 4.** `python -m tests.conformita.tracciabilita`: tutto «ok».
- [ ] **Passo 5:** commit `test: conformità e secondo calcolo per i contenuti che nominano più enti (I4, I16)`.

### Task 9: Frontend

**File:** `frontend/src/api.ts` (`ReptechMention.evaluations`, motivo di ricalcolo); il componente del lettore (`MentionReader.tsx`, da cercare con grep); l'avviso dei dati da ricalcolare (cercare `pending_reasons`); prove vitest accanto ai componenti.

- [ ] **Passo 1: prove che falliscono.**
  - Il lettore con una voce a due valutazioni mostra due schede: nome dell'ente, giudizio, score, argomento e tono, con «ente principale» sulla prima.
  - Con una valutazione sola, l'aspetto è quello di oggi.
  - L'avviso mostra l'etichetta del motivo `valutazioni` così come arriva dall'API.
- [ ] **Passo 2:** verificare che falliscano.
- [ ] **Passo 3:** realizzazione con i componenti e gli stili esistenti.
- [ ] **Passo 4:** `npx vitest run` (tutto), `npx tsc --noEmit -p .`, `npm run build`.
- [ ] **Passo 5:** commit `feat(frontend): lettore con una scheda per ente nominato (I4, D11)`.

### Task 10: Guide e verifica finale

**File:** `docs/reptech/servizio.md` (sezione «Dopo l'aggiornamento: contenuti che nominano più enti», con migrazione, motivo «valutazioni», costo del ricalcolo e cosa cambia nei numeri), `backend/app/service/manuals/user.md` e `backend/app/help/defaults.py` (frasi su ente destinatario, riga di sistema e lettore).

- [ ] **Passo 1.** Cercare con grep le frasi che descrivono «un solo ente destinatario», «primo ente nominato» e simili, e correggerle secondo D1–D16 in parole semplici.
- [ ] **Passo 2.** Suite complete: backend `tests/`, vitest, tsc, build e tracciabilità. Salvare i log nella cartella di lavoro indicata dal coordinatore.
- [ ] **Passo 3:** commit `docs: contenuti che nominano più enti nelle guide (I4, I16)`.
