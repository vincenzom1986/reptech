# Research.Insight

**Trasforma gli export di web & social listening in analisi pronte all'uso.**

Carichi i file che scarichi da Brandwatch, Sprinklr o Apify — così come sono, senza pulirli a mano — e ottieni una dashboard interrogabile, indici di sintesi, temi, insight AI e report esportabili in PowerPoint/Excel.

---

## Il problema che risolve

Chi fa listening vive con lo stesso attrito: gli strumenti di raccolta (Brandwatch, Sprinklr, scraper) producono **fogli enormi con colonne diverse a ogni export**, preamboli, file `.csv` che in realtà sono `.xlsx`, campi mezzi vuoti. Il lavoro vero — capire *cosa* sta succedendo e *perché* — inizia solo dopo ore di normalizzazione manuale, e va rifatto a ogni ondata di dati.

Research.Insight si prende quella parte. Il motore di ingest riconosce la struttura dei file, propone la mappatura delle colonne sullo schema canonico, deduplica, e da lì in poi ogni analisi è a portata di click.

**Cosa NON è:** non è uno strumento di raccolta dati. Non fa scraping dei social e non si collega alle API delle piattaforme — parte dagli export che hai già.

---

## Cosa sa fare

### 1. Ingest che si adatta ai tuoi file

- **Multi-formato**: CSV, Excel, ZIP (anche multi-file), JSON/NDJSON (export Apify TikTok/LinkedIn).
- **Robusto sui file reali**: riconosce gli `.xlsx` travestiti da `.csv`, salta i preamboli di Brandwatch (7-9 righe prima dell'header), gestisce lo schema drift tra scarichi dello stesso attore.
- **Mappatura automatica a cascata**: template salvato → euristica (alias + fuzzy match) → LLM (invocato **solo** se il template manca e restano campi chiave scoperti — niente costi inutili).
- **Wizard di conferma**: per ogni colonna vedi valori d'esempio, confidence e copertura dei campi chiave, con avvisi mirati quando qualcosa va rivisto. Correggi a mano quello che serve.
- **Template riusabili**: il mapping confermato viene salvato per fingerprint dell'header e riusato al prossimo file dello stesso formato.
- **Pulizia automatica**: deduplica le righe identiche, marca i cluster promozionali (stesso autore + stesso testo ≥5 volte), riconosce lo spam. Entrambi filtrabili con un toggle.
- **Veloce**: un batch di 10 file da 22MB si processa in ~19 secondi (anteprima parallela + insert bulk).
- **Pull dalle API Brandwatch**: token personale cifrato, scarico per query e periodo direttamente nel progetto, con reach stimata, follower per piattaforma e interazioni (like, commenti, condivisioni, viste) letti dai campi specifici di ogni social.

### 2. Dashboard analitica

Tutto calcolato al volo sui filtri correnti (periodo, canale, brand, spam/duplicati), senza LLM:

- **Volume nel tempo** con **rilevamento picchi** (settimane sopra soglia, sensibilità configurabile, canale trainante).
- **Sentiment nel tempo** ad aree impilate, con evidenza della settimana più critica.
- **Interazioni nel tempo** e **spaccato like/commenti/condivisioni**.
- **Canali** con barra sentiment impilata, **tipi di conversazione**, **top autori** (split positivi/negativi/neutri).
- **Influencer per impatto reale**: punteggio composito 0-100 su follower + interazioni, con pesi regolabili da UI (l'`influencer_score` dei tool commerciali è quasi sempre vuoto).
- **Domini citati**, **tipo di media** (foto/video/carosello/misto/link), **word cloud** colorata per sentiment, **entità** (#hashtag e @menzioni ricorrenti).
- **Geografia e demografia** con gate di copertura: sotto il 15% di dati valorizzati il pannello si nasconde invece di mentire.
- **Fasce d'età degli autori**: stima di cluster inferita (euristica per-canale + voto keyword, costo zero) con affinamento LLM opzionale sui top autori per interazioni.
- **Momentum "Cosa sta cambiando"**: KPI e temi in crescita/calo confrontando la finestra corrente con la precedente.
- **Picchi spiegati**: ogni picco (volume, interazioni, sentiment estremo) mostra il post rappresentativo con link esterno, tema/sottotema, formato e concentrazione ("1 di 2.225 post").

### 3. Indici proprietari

Due numeri di sintesi, calcolati sulle righe filtrate e **completamente configurabili**:

- **Visibilità (0-100)** — media pesata di reach, volume, audience e amplificazione, normalizzate log+min-max per smorzare gli outlier. Se la reach è presente in meno del 15% dei post, il suo peso viene ridistribuito sulle altre componenti e la card lo dichiara.
- **Impatto Reputazionale (−100…+100)** — media del sentiment pesata per risonanza: reach × autorevolezza dell'autore × engagement.

Entrambi mostrano il **delta rispetto al periodo precedente** e un grafico di trend. Dal pannello impostazioni regoli pesi, fallback e sensibilità dei picchi, poi ricalcoli.

### 4. Intelligenza tematica

- **Tassonomia generata dall'LLM** sul campione delle conversazioni, poi applicata in modo deterministico a tutto il dataset.
- **Breakdown per tema** con volume, sentiment, reach, delta rispetto al periodo precedente, e segnalazione dei temi a bassa diversità (ricorrenza/promo).
- **Drill-down**: dal tema alle mention che lo compongono.
- **Bolle** (volume × sentiment × reach) e **grafo di rete dei temi**: nodi = temi, archi = co-occorrenza, con sottotemi keyword attivabili, zoom/pan e tooltip su formati e tipi di post. Rivela quanto le conversazioni sono trasversali (es. 33% cross-tema) e quali temi fanno da hub.

### 5. Brand tracciati

Configuri i brand del progetto (nome + keyword) e ottieni:

- un **filtro globale** che riscopre dashboard, temi, "chiedi ai dati" ed export dal punto di vista di un brand;
- un **confronto deterministico** tra brand (share of voice, sentiment, volume) senza passare da un LLM.

### 6. Il layer AI

Provider-agnostico via **LiteLLM** — Anthropic, OpenAI, Gemini, OpenRouter — con chiavi **per organizzazione** e modello selezionabile per funzione. Il default si risolve automaticamente dal provider che l'organizzazione ha configurato.

- **AI insight**: report narrativo (temi, anomalie, raccomandazioni) ancorato ai numeri e a citazioni reali. È lo stesso testo che la Dashboard mostra come "Sintesi per il management" e che finisce nel PowerPoint: una sola chiamata LLM.
- **Ask your data**: domande in linguaggio naturale sul dataset filtrato.
- **"Cosa si dice nel picco"**: sintesi on-demand di una settimana anomala, con focus sulla polarità (*perché* è negativa, non solo di cosa parla).
- **Sentiment mancante**: calcola via LLM il sentiment delle mention che ne sono prive, con job in background e barra di avanzamento.
- **Affinamento età**: stima la fascia d'età degli autori più rilevanti leggendone testi e canale.

Sentiment e stima dell'età si lanciano dal pannello **"Arricchisci i dati"** della sezione Dati; l'affinamento con AI sta sotto "Opzioni avanzate". Ogni dataset mostra la **sorgente riconosciuta** dalle intestazioni (Brandwatch, Sprinklr, Apify, RSS, GDELT); il valore finisce anche nell'export CSV (`source_tool`).

Tutte le funzioni AI sono **lazy** (partono su richiesta), cacheate e degradano con errori chiari se manca la chiave.

### 7. Output

- **Export CSV / Excel** (Mentions + Summary) sui filtri correnti.
- **Deck PowerPoint** generato con i grafici: sentiment nel tempo, interazioni, canali, domini, tipo media, top influencer, geo/demografia (incluse solo se la copertura è sufficiente). Deterministico, senza LLM.

### 8. Piattaforma

- **Multi-organizzazione** a livello applicativo: ogni progetto appartiene a un'org, con isolamento verificato su ogni endpoint.
- **Autenticazione** email/password con sessioni server-side, verifica, reset password, inviti, ruoli (owner/admin/member).
- **Chiavi LLM per organizzazione**, cifrate, con precedenza sulle variabili d'ambiente.
- **Performance come requisito**: cache LRU su tutti i pannelli, tabelle materializzate (assegnazioni tema, match brand, aggregati giornalieri), indici covering, warmer in background dopo l'import. Su un dataset da 77k mention la riapertura della dashboard costa ~0,07s (da 16,6s) e la sezione Dati ~0,02s.
- **Ops**: fail-fast in produzione se manca configurazione critica, logging JSON strutturato con request-id, endpoint `/health` e `/ready`, CI su GitHub Actions che gira l'intera suite su Postgres reale + migrazioni su DB vergine.

---

## Architettura

**Backend** — FastAPI + SQLAlchemy 2.0 + Postgres, Polars per la normalizzazione.

```
backend/app/
├── api/         # route HTTP (progetti, ingest, analytics, temi, ask, auth, org, export…)
├── ingest/      # extract · classify · fingerprint · mapping · normalize · dedup · jsonsrc
├── metrics/     # indici, aggregazioni pure + mirror SQL, temi, brand, cache, warmer
├── ai/          # insight · ask · temi · peak summary · sentiment · età
├── exports/     # csv · excel · pptx
├── security/    # password, token, chiavi cifrate
└── models/      # schema canonico (Mention, Project, Org, …)
```

Principio guida: **le metriche sono funzioni pure** su righe, con un **mirror SQL** verificato byte-identico per i dataset grandi. Il path puro resta l'oracolo, il SQL è l'ottimizzazione.

**Frontend** — React + TypeScript + Vite + Tailwind + shadcn/ui, grafici Recharts, grafo con d3-force. Sezioni: **Dati** (upload, wizard, tabella), **Dashboard**, **Temi**, **Ask**, **Report**, **Impostazioni**.

---

## Avvio

Tutto containerizzato: database, backend e frontend.

```bash
cp .env.example .env      # poi inserisci le chiavi LLM che vuoi usare
docker compose up -d --build
```

- **App** → http://localhost:5200
- **API** → http://localhost:8000 (`/docs` per la reference interattiva, `/health`, `/ready`)

Le migrazioni si applicano da sole all'avvio del backend. Al primo boot serve `ADMIN_EMAIL` e `ADMIN_PASSWORD` in env per creare l'organizzazione iniziale e il suo owner.

> **Porte occupate?** Crea un `docker-compose.override.yml` che rimappa le porte e passalo con `-f docker-compose.yml -f docker-compose.override.yml`.

Dopo modifiche al frontend serve il rebuild del container:
```bash
docker compose up -d --build frontend
```

---

## Configurazione

| Variabile | Cosa fa |
|---|---|
| `DATABASE_URL` | Connessione Postgres |
| `APP_ENV` | `dev` (default) o `prod`. In `prod` l'avvio fallisce se manca configurazione critica |
| `LLM_MODEL` | Modello di default (es. `anthropic/claude-sonnet-4-6`) |
| `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / … | Chiavi provider (fallback: le chiavi per-org configurate da UI hanno precedenza) |
| `APP_ENCRYPTION_KEY` | Cifratura delle chiavi per-org (obbligatoria in prod) |
| `SMTP_HOST` | Invio email reale (in dev: console) |
| `LOG_LEVEL` | Verbosità log |

Le chiavi LLM si gestiscono meglio da **Impostazioni → Chiavi LLM**: valgono per l'organizzazione, sono cifrate a riposo e hanno precedenza sull'ambiente.

---

## API principali

Tutte le route di progetto sono isolate per organizzazione (un progetto di un'altra org risponde 404, non 403).

| Area | Endpoint |
|---|---|
| Ingest | `POST /projects/{id}/ingest/preview` → `/confirm` |
| Dati | `GET /projects/{id}/mentions` (paginato, `X-Total-Count`) |
| Dashboard | `GET /projects/{id}/analytics/overview` · `summary` · `indices` · `audience` |
| Pannelli lazy | `wordcloud` · `entities` · `momentum` · `theme-network` |
| Picchi | `interaction-peak` · `sentiment-peak` · `peak-summary` |
| Temi | `POST /themes/generate` · `GET /themes` · `GET /themes/{id}/mentions` (filtro `?brand=` anche qui) |
| Brand | `GET /analytics/brand-comparison` (+ filtro `?brand=` sui pannelli) |
| AI | `GET/POST /projects/{id}/insight` (ultimo insight salvato / genera) · `POST /projects/{id}/ask` |
| Brandwatch API | `PUT/GET/DELETE /me/brandwatch-token` · `POST /projects/{id}/sources/brandwatch/pull` |
| Arricchimento | `POST /sentiment/enrich` · `POST /age/estimate` · `POST /age/refine` (+ `/status`) |
| Export | `GET /projects/{id}/export.csv` · `.xlsx` · `.pptx` |
| Config | `GET/PUT /projects/{id}/index-config` |

---

## Test

```bash
cd backend && pip install -r requirements-dev.txt   # dipendenze di test (l'immagine prod usa solo requirements.txt)
cd backend && pytest -o addopts=""   # ~900 test, SQLite in-memory (nessuna chiamata LLM reale)
cd frontend && npx vitest run

# stessa suite su un Postgres usa-e-getta (mai il DB reale)
docker run -d --rm --name ri-citest-db -e POSTGRES_PASSWORD=pg -e POSTGRES_DB=citest -p 5544:5432 postgres:16
TEST_DATABASE_URL=postgresql+psycopg://postgres:pg@127.0.0.1:5544/citest pytest -o addopts=""
```

La CI gira l'intera suite **su Postgres** più le migrazioni su un DB vergine: SQLite è permissivo dove Postgres non lo è (GROUP BY, letterali booleani, timezone), quindi lo smoke su Postgres è parte del processo, non un extra.

---

## Note oneste sui dati reali

Osservazioni ricorrenti sugli export veri, che spiegano diverse scelte di design:

- **`reach`, `engagement` e `views` arrivano quasi sempre a zero** dagli export Sprinklr/Brandwatch. Per questo l'impatto si costruisce su **interazioni** (like+commenti+condivisioni) e **follower**, che sono valorizzati molto più spesso; sotto il 15% di copertura l'indice di Visibilità ridistribuisce da solo il peso della reach. Dalle **API Brandwatch**, invece, reach stimata, follower e interazioni arrivano (su un progetto di prova: ~49%, ~81%, ~18% dei post).
- **Geo, genere e lingua hanno copertura parziale** → i pannelli mostrano la "% con dato" e si nascondono sotto il 15%, invece di presentare un campione non rappresentativo come verità.
- **L'età è una stima di cluster**, non un dato anagrafico: il tool lo dichiara nell'interfaccia e distingue visivamente le stime euristiche da quelle affinate con AI.
- I dataset sono **eterogenei**: un export news ha testi da 4-5KB, uno social da 300 caratteri. Le scelte di performance tengono conto di entrambi.

---

## Stato

Interno, in preparazione per l'uso esterno. Il grosso delle funzionalità di analisi è completo (ingest, dashboard, indici, temi, brand, AI, export, multi-tenancy, ops hardening, performance). Sul tavolo restano billing, connettori di raccolta dati conformi e affinamenti continui. La documentazione di prodotto (PRD, SRS, requisiti, audit, percorso di realizzazione) è in `docs/prodotto/`.
