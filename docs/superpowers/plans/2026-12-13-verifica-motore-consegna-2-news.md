# Verifica del motore — consegna 2 (news) — piano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** dimostrare con scenari che il motore rispetta RF-NEWS-OBB-002…006 e applicare le quattro decisioni della consegna (rubriche, titolo assente, corpo solo titolo, giudizio di tutela nel file).

**Architecture:** prove di conformità in `backend/tests/conformita/` con marcatore `requisito`; correzioni in `core/sources.py`, `exclusions.py`, `indicators.py`; secondo calcolo indipendente delle news in `tests/conformita/ricalcolo.py` confrontato con dashboard e file sui dati dimostrativi.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest; React + TS (solo etichette).

Progetto di riferimento: `docs/superpowers/specs/2026-12-12-verifica-motore-design.md`.
Ramo: `feat/verifica-motore` (solo locale). Nessun push, nessuna unione su `main`.

Comandi (da `backend/`):
- prove: `../.venv/bin/python -m pytest -o addopts="" -q -p no:warnings <percorsi>`
- tracciabilità: `../.venv/bin/python -m tests.conformita.tracciabilita`

Fuori da questa consegna: articolo che nomina più enti (decisione I16 → progetto I4, ramo a parte);
macro-settori e fonti con testo integrale (sotto-progetto fonti); anomalie (RF-NEWS-QUAN-002).

## Decisioni da applicare

| Codice | Regola |
|---|---|
| I17 | Rubriche: espressioni di mercato (`borsa:` a inizio titolo, `ftse mib`, `piazza affari`, `quotazioni`, `chiusura dei mercati`) solo nel **titolo**. Segni di rassegna (`rassegna stampa`, `rassegna:`, `le notizie del giorno`) nel titolo **o** nei primi 300 caratteri del corpo. La soglia «più di 4 enti» resta ma **non esclude** se l'articolo contiene almeno un ambito del Dizionario Tematico (regole a parole chiave della versione valida alla data dell'articolo, sul testo titolo+corpo di `content_of`). |
| I18 | Titolo assente o vuoto (dopo `strip`) → escluso, motivo `no_title` «titolo assente». Avviso nel riepilogo del caricamento quando un file ha righe news senza titolo. |
| I19 | Corpo uguale al titolo dopo normalizzazione (`exclusions._norm`: minuscole, senza link e punteggiatura) → escluso, motivo `title_only` «corpo assente (solo titolo)». |
| I20 | File news: cinque colonne `articoli_tutela_<classe>` (classe con `_` al posto dello spazio) con la ripartizione per classe dei soli articoli di tutela, uguale a `analytics.news(...)["totals"]["sentiment_tutela"]`. |

Ordine dei controlli in `exclusion_reason` per le news: `empty_body` → `no_title` → `short_title` →
`title_only` → `roundup` → `multi_entity`.

---

### Task 1: NEWS-002 — esclusioni (I17, I18, I19)

**Files:**
- Modify: `backend/app/reptech/core/sources.py` (`ROUNDUP_RE` diviso in `MARKET_RE` e `ROUNDUP_RE`, nuovi motivi, parametro `has_topic`)
- Modify: `backend/app/reptech/exclusions.py` (calcolo di `has_topic` con le regole del Dizionario Tematico; `_norm` usato per `title_only`)
- Modify: `frontend/src/lib/reptechFormat.ts` (`EXCLUSION_LABEL`: `no_title` «articoli senza titolo», `title_only` «articoli con il solo titolo»)
- Modify: `backend/tests/test_reptech_exclusions.py` (le asserzioni sul comportamento vecchio vanno aggiornate, motivandolo nel commit)
- Create: `backend/tests/conformita/test_rf_news_002.py`
- Avviso di caricamento: nel punto in cui il riepilogo dell'importazione raccoglie `warnings` (`backend/app/api/ingest.py` o la fase di normalizzazione), con prova.

Firma: `exclusion_reason(source_type, title, text, n_entities, has_topic=False)`. `title_only` richiede
il confronto normalizzato: la funzione di normalizzazione va spostata in `core/sources.py` (o importata)
senza cicli di import; `exclusions.news_dup_key` continua a usarla.

`has_topic` in `run_exclusions`: per ogni articolo con `n_entities > MAX_ENTITIES_NEWS`, regole del
Dizionario Tematico valide alla data (`classifier._TopicVersions` o equivalente senza import circolari),
`rules.all_topics(content_of(title, text, "news"))` non vuoto. Calcolarlo solo per quegli articoli.

- [ ] **Step 1: scenari che falliscono** — `test_rf_news_002.py`, marcatore `requisito("RF-NEWS-OBB-002")`, una frase per prova. Casi minimi su `exclusion_reason` (CORPO = testo lungo neutro):
  - corpo `None`, `""`, `"  ab "` → `empty_body`; corpo `"abc"` con titolo valido → `None`;
  - titolo `None` e `"   "` → `no_title`; `"XY"` → `short_title`; `"XYZ"` → `None`;
  - titolo `"Banca XYZ, nuove commissioni"` e corpo `"Banca XYZ: nuove commissioni!"` → `title_only`; corpo che comincia col titolo e continua → `None`;
  - titolo `"Borsa: Milano chiude in rialzo"` → `roundup`; titolo `"Piazza Affari, giornata nera"` → `roundup`;
  - titolo `"Banca XYZ sotto indagine per truffe"` con corpo che contiene `"quotata a Piazza Affari"` nei primi 300 caratteri → `None`;
  - corpo che inizia con `"Rassegna stampa del 4 maggio"` → `roundup`; titolo `"Le notizie del giorno"` → `roundup`;
  - 5 enti, `has_topic=False` → `multi_entity`; 5 enti, `has_topic=True` → `None`; 4 enti → `None`;
  - post social: invariato (`sponsor` o `None`, titolo assente non conta).
  - Su database (helper `tests/reptech_helpers`: `make_project`, `upload`, `add` con `channel="News"`, `title=`): articolo con 5 enti e parola chiave di tutela («truffa») resta; stesso articolo senza parola chiave è escluso `multi_entity`; due articoli identici (titolo+corpo normalizzati) di testate diverse → resta il più vecchio, l'altro `duplicate`; articolo con solo titolo come corpo → `title_only`; righe escluse fuori da `fetch_rows`.
  - Accesso all'articolo: l'API delle menzioni (vedi `tests/test_reptech_news_api.py` per come si chiama) restituisce per un articolo titolo, testo completo e `url`.
- [ ] **Step 2:** eseguire, verificare che falliscano i casi nuovi (I17–I19) e passino quelli già conformi.
- [ ] **Step 3:** implementare in `core/sources.py` e `exclusions.py`; etichette backend in `EXCLUSION_LABELS` (`no_title`: «titolo assente», `title_only`: «corpo assente (solo titolo)»), etichette frontend.
- [ ] **Step 4:** avviso di caricamento con prova: un file con righe di canale news senza titolo produce nel riepilogo «N articoli senza titolo: saranno esclusi dagli indicatori (RF-NEWS-OBB-002)». Se il riepilogo non distingue le news al momento del caricamento, scegliere il punto più vicino dove il canale è noto e riportarlo.
- [ ] **Step 5:** prove: `tests/conformita tests/test_reptech_exclusions.py tests/test_reptech_news_api.py` e le prove frontend di `reptechFormat` se esistono; tutte verdi.
- [ ] **Step 6:** commit `feat: esclusioni news secondo le decisioni I17-I19 (rubriche, titolo assente, solo titolo)`.

### Task 2: NEWS-003…006 — scenari sugli indicatori e colonne di tutela (I20)

**Files:**
- Modify: `backend/tests/conformita/scenari.py` (costruttore `articolo(...)`: riga di `fetch_rows` con `source_type="news"`, `author_role="utente"`, `channel="News"`, `author_handle` = testata, `topic_primary`, `topic_evidence`, `topic_general`, giudizio e score)
- Create: `backend/tests/conformita/test_rf_news_003.py`, `test_rf_news_004.py`, `test_rf_news_005.py`, `test_rf_news_006.py`
- Modify: `backend/app/reptech/indicators.py` (`NEWS_COLUMNS`, `news_row`)
- Modify: guida delle colonne se le descrizioni sono documentate altrove (`docs/reptech/`), cercare `articoli_tutela_pct`.

Scenari (risultati attesi scritti a mano):
- **003** su `analytics.news`: 6 articoli di un ente — 3 «truffe», 2 «conti», 1 senza ambito; `ambiti` ordinati per frequenza (truffe 3, conti 2, nessuno 1) con percentuali su 6; parole chiave per ambito da `topic_evidence`; `general` dai cluster non supervisionati (`topic_general`) con `unassigned_general` corretto; riga di sistema e righe per ente nel file (`indicators.news_row`) coerenti; vale anche con due enti (sistema = somma).
- **004** su `core/labels`: per `source_type="news"` lo score ha al più una cifra decimale ed è nell'intervallo della classe (usare la funzione di arrotondamento di `core/labels`, vedi `DECIMALS`); le cinque classi sono esattamente quelle del requisito.
- **005**: ogni articolo restituito da `fetch_rows` porta ente (`target_entity`), giudizio e score, ambito, testata (`author_handle`) e canale; prova su database con un articolo arricchito e classificato (`FakeReptechClassifier`).
- **006** su `indicators.news_row`: ente con 5 articoli, 3 di tutela (score −0,8, −0,4, 0,5 → giudizi fortemente negativo, negativo, positivo; 0,6 sarebbe «fortemente positivo» per `CLASS_BOUNDS`) e 2 senza ambito (0,0 e 0,5): `articoli`=5, `articoli_tutela`=3, `articoli_tutela_pct`=60.0, `score_medio_tutela`=−0.23 (arrotondamento di `_avg` di −0,7/3), `giudizio_medio_tutela`=«negativo» dalla soglia di `score_to_class`, colonne `n_<classe>` su tutti e 5, nuove `articoli_tutela_<classe>`: fortemente_negativo 1, negativo 1, neutro 0, positivo 1, fortemente_positivo 0; `topic_principali` con conteggi. Prova che i valori del file coincidono con `analytics.news(...)` per la stessa riga.

- [ ] **Step 1:** costruttore e scenari 003–006; eseguire: falliscono solo i casi delle colonne I20.
- [ ] **Step 2:** colonne I20 in `NEWS_COLUMNS` subito dopo le `n_<classe>`, descrizione «Articoli su tematiche di tutela con giudizio '<classe>'»; `news_row` le valorizza da `sentiment_tutela`.
- [ ] **Step 3:** prove `tests/conformita tests/test_reptech_indicators*.py tests/test_reptech_news_api.py` verdi (aggiornare eventuali prove che contano le colonne del file, motivandolo).
- [ ] **Step 4:** commit `feat: file news con ripartizione per giudizio degli articoli di tutela (I20); scenari RF-NEWS-OBB-003…006`.

### Task 3: ricalcolo indipendente delle news e tracciabilità

**Files:**
- Modify: `backend/tests/conformita/ricalcolo.py` (sezione news)
- Modify: `backend/tests/conformita/test_ricalcolo_demo.py` (confronto news)
- Modify: `backend/tests/conformita/tracciabilita.py` (`ATTESI_NEWS = [f"RF-NEWS-OBB-{n:03d}" for n in range(2, 7)]`, `ATTESI = ATTESI_SOCIAL + ATTESI_NEWS`) e `test_tracciabilita.py` se conta i requisiti

Vincoli del progetto: nessun import da `analytics`, `indicators`, `annual`, `interlocutions`,
`exclusions`, `core/sources`; righe grezze dal database; cicli semplici.

- `motivo_esclusione(titolo, corpo, n_enti, ha_ambito)`: riscrittura autonoma delle regole I17–I19 e di quelle già conformi; `controlla_esclusioni(db, pid)` confronta con `MentionEnrichment.excluded_reason` per ogni articolo (duplicati: stesso titolo+corpo normalizzati, resta il più vecchio poi id minore) e restituisce le differenze.
- `news(db, pid, mese, ente=None)`: articoli (canale news, non esclusi, non spam, con ente), di tutela (ambito presente), quota, score medio, score medio di tutela, ripartizione per classe su tutti e sui soli articoli di tutela, ambiti con conteggi.
- Confronto in `test_ricalcolo_demo.py` con lo stesso schema della parte social: per ogni ente, riga di sistema e mese dei dati di prova, contro `indicators.build(..., "news", mese)` e contro la risposta dell'API News della dashboard; in caso di differenza riportare ente, mese, indicatore, i due valori.

- [ ] **Step 1:** ricalcolo + confronto su un piccolo progetto costruito nella prova (stessi dati dei casi del Task 1 e 2), verde.
- [ ] **Step 2:** tracciabilità con i requisiti news: tutti «ok».
- [ ] **Step 3:** commit `test: secondo calcolo indipendente delle news; tracciabilità RF-NEWS-OBB-002…006`.

### Task 4: documentazione

**Files:** `docs/reptech/servizio.md` (regole di esclusione aggiornate, avviso per i file senza titolo, effetto su GDELT: articoli solo titolo esclusi; colonne nuove del file news; dati esistenti: dopo il rilascio rieseguire l'arricchimento — le esclusioni si ricalcolano), `docs/reptech/user.md` (motivi di esclusione visibili), descrizioni delle colonne del file se documentate altrove.

- [ ] **Step 1:** testi aggiornati, nessun riferimento al testo del capitolato oltre ai codici dei requisiti.
- [ ] **Step 2:** commit `docs: esclusioni news e colonne di tutela del file news`.

### Task 5 (coordinatore): chiusura

- [ ] prove complete backend e frontend, `tsc`, build;
- [ ] confronto sui dati dimostrativi (database temporaneo, `demo_seed`), conteggio degli articoli per motivo di esclusione prima/dopo;
- [ ] controllo a schermo della pagina News e del file news;
- [ ] resoconto della consegna fuori dal repository; messaggio all'utente.
